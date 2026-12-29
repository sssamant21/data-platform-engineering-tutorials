"""Linux lab for Edition 2 Chapters 021–030. Creates its own disposable cluster."""
import hashlib
import signal
import os
from pathlib import Path
import re
import runpy
import socket
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time
from contextlib import closing

from confluent_kafka import Consumer, Producer, TopicPartition as TP, KafkaException, KafkaError
from confluent_kafka.admin import AdminClient, NewTopic

QA = Path(__file__).resolve().parents[1]
COURSE = QA.parent / "edition-2"
PLUGIN = "c0173663d7b3e8543aa3b9feaf7539a3ecee39b0b5b9b36096a95c9e20f1d833"


def check(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def wait_for(test, seconds=45):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = test()
        if result:
            return result
        time.sleep(.25)
    raise TimeoutError(test)


def cluster(root, archive, plugin):
    for path, algo, digest in [(archive, "sha512", runpy.run_path(str(QA / "foundations/run.py"))["SHA512"]),
                               (plugin, "sha256", PLUGIN)]:
        with path.open("rb") as f:
            check(hashlib.file_digest(f, algo).hexdigest() == digest, path.name)
    with tarfile.open(archive) as tar:
        tar.extractall(root, filter="data")
    home = root / "kafka_2.13-4.1.2"
    java = ["java", "-XX:ActiveProcessorCount=2", "-Xmx512m", "-cp", f"{home}/libs/*:{plugin}"]
    tool = java + ["kafka.tools.StorageTool"]
    cid = subprocess.check_output(tool + ["random-uuid"], cwd=root, text=True, timeout=30).strip().splitlines()[-1]
    conf = root / "server.properties"
    with socket.socket() as a, socket.socket() as b:
        for s in (a, b):
            s.bind(("127.0.0.1", 0))
        addr, ctl = [f"127.0.0.1:{s.getsockname()[1]}" for s in (a, b)]
    conf.write_text(f"""node.id=1
process.roles=controller,broker
controller.quorum.voters=1@{ctl}
controller.listener.names=CONTROLLER
inter.broker.listener.name=PLAINTEXT
listener.security.protocol.map=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT
listeners=PLAINTEXT://{addr},CONTROLLER://{ctl}
log.dirs={root}/data
auto.create.topics.enable=false
offsets.topic.num.partitions=1
offsets.topic.replication.factor=1
transaction.state.log.num.partitions=1
transaction.state.log.replication.factor=1
transaction.state.log.min.isr=1
group.initial.rebalance.delay.ms=0
log.retention.check.interval.ms=500
log.cleaner.backoff.ms=300
remote.log.storage.system.enable=true
remote.log.storage.manager.class.name=org.apache.kafka.server.log.remote.storage.LocalTieredStorage
remote.log.metadata.manager.listener.name=PLAINTEXT
rlmm.config.remote.log.metadata.topic.replication.factor=1
rlmm.config.remote.log.metadata.topic.num.partitions=1
rsm.config.dir={root}/tier
remote.log.manager.task.interval.ms=500
remote.log.manager.task.retry.backoff.ms=500
""")
    with (root / "broker.log").open("w") as log:
        subprocess.run(tool + ["format", "-t", cid, "-c", conf], cwd=root, check=True,
                       stdout=log, stderr=log, timeout=45)
        broker = subprocess.Popen(java + ["kafka.Kafka", conf], cwd=root, stdout=log, stderr=log)
        try:
            cfg = {"bootstrap.servers": addr, "log_level": 0}
            admin = AdminClient(cfg)

            def ready():
                check(broker.poll() is None, "broker stopped")
                try:
                    return admin.list_topics(timeout=1).cluster_id == cid
                except KafkaException:
                    return False
            wait_for(ready)
            exercise(root, home, cfg, admin, broker)
        except Exception:
            print((root / "broker.log").read_text()[-1800:], file=sys.stderr)
            raise
        finally:
            broker.terminate()
            try:
                broker.wait(20)
            except subprocess.TimeoutExpired:
                broker.kill()
                broker.wait()


def exercise(root, home, cfg, admin, broker):
    def topic(name, **settings):
        spec = NewTopic(name, 1, 1, config={k.replace("_", "."): str(v) for k, v in settings.items()})
        admin.create_topics([spec], request_timeout=15)[name].result(20)

    def reader(group="probe", isolation="read_committed"):
        return Consumer({**cfg, "group.id": group, "enable.auto.commit": False,
                         "auto.offset.reset": "error", "isolation.level": isolation,
                         "session.timeout.ms": 7000, "heartbeat.interval.ms": 1500})

    def take(c, timeout=12):
        m = c.poll(timeout)
        check(m is not None and not m.error(), m.error() if m is not None else "poll timeout")
        return m

    def send(name, value, key=None, producer=None):
        p = producer or writer
        result = []
        p.produce(name, value=value, key=key, on_delivery=lambda e, m: result.append((e, m.offset())))
        check(p.flush(10) == 0 and len(result) == 1 and not result[0][0], result)
        return result[0][1]

    writer = Producer({**cfg, "enable.idempotence": True, "linger.ms": 0})
    topic("history", retention_bytes=1500000, segment_bytes=1048576, file_delete_delay_ms=150)
    topic("cold", remote_storage_enable="true", segment_bytes=1048576, retention_bytes=30000000,
          local_retention_bytes=1500000, file_delete_delay_ms=150)
    topic("state", cleanup_policy="compact", segment_ms=1000, min_cleanable_dirty_ratio="0.01",
          delete_retention_ms=3600000)
    events = [("c1", "basic"), ("c2", "basic"), ("c3", "gold"), ("c1", "plus"),
              ("c2", None), ("c3", "plus"), ("c4", "basic"), ("c1", "gold")]
    for i, (key, value) in enumerate(events):
        check(send("state", value, key) == i, i)
    payload = [str(i).encode() + b"x" * 480000 for i in range(12)]
    for name in ("history", "cold"):
        for i, value in enumerate(payload):
            check(send(name, value) == i, i)
    time.sleep(1.2)
    check(send("state", "roll", "marker") == 8, "roll")

    def seed(name, count, group):
        topic(name)
        for i in range(count):
            writer.produce(name, str(i))
        check(writer.flush(10) == 0, name)
        with closing(reader(group)) as client:
            check(client.get_watermark_offsets(TP(name, 0), timeout=5) == (0, count), name)
            commit(client, name, 40)

    def commit(client, name, offset):
        result = client.commit(offsets=[TP(name, 0, offset)], asynchronous=False)
        check(len(result) == 1 and not result[0].error, result)
        check(client.committed([TP(name, 0)], timeout=10)[0].offset == offset, offset)

    seed("requests", 41, "checks")
    topic("burst")
    topic("results")
    seed("receipts-test", 43, "receipt-loop")
    source = Path(__file__).with_name("Delivery.java").read_text()
    for number in ("027", "029"):
        lesson = next(COURSE.glob(number + "-*.md")).read_text()
        fragment, = re.findall(r"```java\n(.*?)```", lesson, re.S)
        source = source.replace("// CHAPTER_" + number, fragment)
    (root / "Delivery.java").write_text(source)
    with subprocess.Popen(["java", "-XX:ActiveProcessorCount=2", "-Xmx256m", "-cp", f"{home}/libs/*",
                           "Delivery.java", cfg["bootstrap.servers"]], cwd=root) as proc:
        try:
            wait_for(lambda: proc.poll() is not None or (root / "ready").exists())
            check(proc.poll() is None, "Java setup failed")
            broker.send_signal(signal.SIGSTOP)
            try:
                (root / "paused").touch()
                time.sleep(3)
            finally:
                broker.send_signal(signal.SIGCONT)
            check(proc.wait(65) == 0, "Java checks failed")
        finally:
            if proc.poll() is None:
                proc.kill()

    def values(name, isolation="read_committed"):
        with closing(reader(isolation=isolation)) as client:
            client.assign([TP(name, 0, 0)])
            end = client.get_watermark_offsets(TP(name, 0), timeout=5)[1]
            items = []
            deadline = time.monotonic() + 15
            while client.position([TP(name, 0)])[0].offset != end:
                check(time.monotonic() < deadline, (items, end))
                m = client.poll(.5)
                if m is not None:
                    check(not m.error(), m.error())
                    items.append(m.value().decode())
            return items

    check(values("burst") == ["warm"] + [f"k{i}" for i in range(6)] + ["A", "B", "A"], "order")
    check(values("results", "read_uncommitted") == ["aborted", "accepted-40"], "all")
    check(values("results") == ["accepted-40"], "committed")
    print("026 A,B,A in order including resubmission. 029 both isolation views matched")

    with closing(reader()) as c:
        def bounds(name):
            return c.get_watermark_offsets(TP(name, 0), timeout=5)
        wait_for(lambda: bounds("history")[0] > 0)
        low, high = bounds("history")
        check(0 < low < high == 12, (low, high))
        c.assign([TP("history", 0, 0)])
        error = c.poll(8)
        check(error is not None and error.error() and error.error().code() == KafkaError._AUTO_OFFSET_RESET, error)
        c.assign([TP("history", 0, 11)])
        check(take(c).value() == payload[-1], "tail")
        print("021 history", low, high, "reset refused, tail matched")

        def compacted():
            c.assign([TP("state", 0, 0)])
            seen = {}
            while 8 not in seen:
                m = take(c)
                seen[m.offset()] = (m.key().decode(), m.value().decode() if m.value() is not None else None)
            return seen if len(seen) == 5 else None
        seen = wait_for(compacted)
        check(seen == {**dict(enumerate(events[4:], 4)), 8: ("marker", "roll")}, seen)
        print("022 compacted offsets", list(seen)[:-1], "c2 tombstone retained")
        first = "0" * 20
        wait_for(lambda: not list((root / "data/cold-0").glob(first + ".log*")))
        remote, = (root / "tier").rglob(first + "-*.log")
        check(bounds("cold") == (0, 12), "global offsets")
        check((root / "data/cold-0" / f"{10:020}.log").exists(), "hot segment missing")
        hidden = remote.with_suffix(".held")
        remote.rename(hidden)
        try:
            c.assign([TP("cold", 0, 11)])
            check(take(c).value() == payload[-1], "hot path")
            c.assign([TP("cold", 0, 0)])
            m = c.poll(3)
            check(m is None or m.error(), "unexpected cold read")
            wait_for(lambda: f"NoSuchFileException: {remote}" in (root / "broker.log").read_text(), 8)
        finally:
            hidden.rename(remote)
        c.assign([TP("cold", 0, 0)])
        m = take(c)
        check(m.offset() == 0 and m.value() == payload[0], "cold read")
        print("023 local base 0 evicted, hot read OK, cold unavailable while hidden, restored offset 0 matched")


    name = "payments.v1"
    seed(name, 43, "receipts")
    part = TP(name, 0)
    with closing(reader("audit")) as audit:
        commit(audit, name, 43)
        audit.assign([TP(name, 0, 42)])
        check(take(audit).value() == b"42" and audit.committed([part], timeout=5)[0].offset == 43,
              "independent read")
        print("024 zero lag at 43, record 42 still readable without resetting group")

    def member():
        client = Consumer({**cfg, "group.id": "receipts", "group.protocol": "consumer",
                           "auto.offset.reset": "error", "enable.auto.commit": False})
        client.subscribe([name])
        return client

    with closing(member()) as a:
        check([take(a, 20).offset() for _ in range(3)] == [40, 41, 42], "positions")
        check(a.position([part])[0].offset == 43 and a.committed([part], timeout=5)[0].offset == 40,
              "premature commit")
        commit(a, name, 42)
        print("027 group 40, position 43, committed next 42")
        client = root / "client.properties"
        client.write_text("security.protocol=PLAINTEXT\n")
        cli, = [block for block in re.findall(r"```bash\n(.*?)```", next(COURSE.glob("028-*.md")).read_text(),
                                              re.S) if "kafka-consumer-groups.sh" in block]
        result = subprocess.check_output(["bash", "-c", cli], text=True, cwd=home, timeout=60,
                                         env={"PATH": os.environ["PATH"], "BOOTSTRAP": cfg["bootstrap.servers"],
                                              "CLIENT_CONFIG": str(client), "KAFKA_HEAP_OPTS": "-Xmx192m -Xms64m"})
        check("Stable" in result and "ASSIGNMENT" in result and
              re.search(r"receipts\s+payments\.v1\s+0\s+42\s+43\s+1\s", result), result)
    with closing(member()) as b:
        check(take(b, 25).offset() == 42, "handoff")
        commit(b, name, 43)
        print("028 CLI stable, membership listed, lag 1, successor resumed 42 and saved 43")

    lab = runpy.run_path(str(COURSE / "payment-replay.py"))
    for conflict in [False, True]:
        name = "conflict" if conflict else "replay"
        seed(name, 40, name)
        for i, key, cents in lab["INPUTS"]:
            check(send(name, str(1500 if conflict and i == 42 else cents), key) == i, i)
        path = root / (name + ".db")
        attempts = []
        for initial in (True, False):
            with closing(sqlite3.connect(path)) as db, closing(reader(name)) as c:
                if initial:
                    db.execute("CREATE TABLE ledger(id TEXT PRIMARY KEY, cents INTEGER NOT NULL)")
                c.subscribe([name])
                for expected in ([40, 41] if initial else [41, 42, 43]):
                    m = take(c)
                    check(m.offset() == expected, "restart")
                    attempts.append(expected)
                    try:
                        lab["post"](db, m.key().decode(), int(m.value()))
                    except ValueError:
                        check(conflict and expected == 42, "unexpected hold")
                        break
                    if initial and expected == 41:
                        break
                    commit(c, name, expected + 1)
                saved = c.committed([TP(name, 0)], timeout=10)[0].offset
                ledger = dict(db.execute("SELECT id, cents FROM ledger"))
                check(saved == (41 if initial else 42 if conflict else 44), saved)
                check(ledger == ({"pay-A": 1200, "pay-B": 2500} if initial or conflict else lab["EXPECTED"]),
                      ledger)
        print("030", name, attempts, "next", saved, "cents", sum(ledger.values()))


if __name__ == "__main__":
    check(len(sys.argv) == 3, "expected Kafka archive and test storage JAR")
    subprocess.run([sys.executable, "-I", str(COURSE / "check-storage-delivery.py")], check=True, timeout=60)
    with tempfile.TemporaryDirectory() as d:
        cluster(Path(d), *(Path(p).resolve() for p in sys.argv[1:]))
