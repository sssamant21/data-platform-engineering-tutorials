"""Test cases for the private clusters created by run.py."""

import json, runpy, sqlite3, subprocess, time
from contextlib import closing
from pathlib import Path
from confluent_kafka import (
    Consumer,
    Producer,
    TopicPartition as TP,
    KafkaException,
    KafkaError,
)
from confluent_kafka.admin import NewTopic, ConfigResource, ResourceType

HERE = Path(__file__).resolve().parent
helpers = runpy.run_path(str(HERE.parent / "admin/checks.py"))
take, submit = helpers["take"], helpers["submit"]


def topic(lab, site, name, n=1, layout=None):
    cfg, admin, rf = lab.sites[site]
    spec = (
        NewTopic(
            name, n, replica_assignment=layout, config={"min.insync.replicas": "2"}
        )
        if layout
        else NewTopic(name, n, rf)
    )
    admin.create_topics([spec], request_timeout=20)[name].result(25)


def producer(lab, site):
    return Producer(
        {
            **lab.sites[site][0],
            "acks": "all",
            "enable.idempotence": True,
            "message.timeout.ms": 15000,
        }
    )


def reader(lab, site, group="audit"):
    return Consumer(
        {
            **lab.sites[site][0],
            "group.id": group,
            "auto.offset.reset": "error",
            "enable.auto.commit": False,
        }
    )


def put(lab, wait, name, config):
    path = "connectors/" + name
    wait(lambda: lab.rest(path + "/config", config, "PUT"))

    def running():
        s = lab.rest(path + "/status")
        if not s:
            return False
        for state in [s["connector"], *s["tasks"]]:
            if state["state"] == "FAILED":
                raise RuntimeError(state.get("trace", "")[:850])
        return (
            s["tasks"]
            and all(t["state"] == "RUNNING" for t in s["tasks"])
            and s["connector"]["state"] == "RUNNING"
        )

    wait(running)


def seed(lab, course, check, wait):
    for site, name, n in [("east", "orders", 100), ("west", "east.orders", 40)]:
        topic(lab, site, name)
        p = producer(lab, site)
        for i in range(n):
            p.produce(name, "padding", partition=0)
        check(p.flush(15) == 0, "padding")
        cut = lab.root / (site + ".json")
        cut.write_text(
            json.dumps(
                {
                    "version": 1,
                    "partitions": [{"topic": name, "partition": 0, "offset": n}],
                }
            )
        )
        subprocess.run(
            [
                "bash",
                "bin/kafka-delete-records.sh",
                "--bootstrap-server",
                lab.sites[site][0]["bootstrap.servers"],
                "--offset-json-file",
                cut,
            ],
            cwd=lab.home,
            check=True,
            timeout=60,
            stdout=subprocess.DEVNULL,
        )
        if site == "east":
            for i in range(6):
                check(submit(p, name, 0, f"e{i}", f"k{i}") == 100 + i, i)
            topic(lab, site, "ledger", 3)
        else:
            topic(lab, site, "east.ledger", 3)
    for group in ["status", "later"]:
        with closing(reader(lab, "east", group)) as c:
            c.commit(offsets=[TP("orders", 0, 104)], asynchronous=False)
    with closing(reader(lab, "west", "later")) as c:
        c.commit(offsets=[TP("east.orders", 0, 45)], asynchronous=False)
    print("075 source commits 104 and later target 45")


def mirror(lab, course, check, wait):
    common = {
        "source.cluster.alias": "east",
        "target.cluster.alias": "west",
        "source.cluster.bootstrap.servers": lab.sites["east"][0]["bootstrap.servers"],
        "target.cluster.bootstrap.servers": lab.sites["west"][0]["bootstrap.servers"],
        "topics": "orders,ledger",
        "groups": "status,later",
        "tasks.max": "1",
        "replication.factor": "3",
        "offset-syncs.topic.replication.factor": "1",
        "checkpoints.topic.replication.factor": "3",
        "heartbeats.topic.replication.factor": "3",
        "sync.topic.acls.enabled": "false",
        "sync.topic.configs.enabled": "false",
        "refresh.topics.interval.seconds": "3",
        "refresh.groups.interval.seconds": "3",
        "emit.checkpoints.interval.seconds": "2",
        "sync.group.offsets.enabled": "true",
        "sync.group.offsets.interval.seconds": "2",
        "emit.heartbeats.interval.seconds": "2",
        "offset.lag.max": "1",
    }
    for job in ["Source", "Checkpoint", "Heartbeat"]:
        put(
            lab,
            wait,
            job,
            {
                **common,
                "connector.class": f"org.apache.kafka.connect.mirror.Mirror{job}Connector",
            },
        )
        print(job, "running")


def zones(lab, course, check, wait):
    model = runpy.run_path(str(course / "zone-failure-review.py"))
    racks = model["BROKERS"]
    lab.cluster("zone", list(racks), [101, 102, 103], racks)
    cfg, admin, _ = lab.sites["zone"]
    for name in ["ORIGINAL", "REVISED"]:
        topic(lab, "zone", name, 3, [list(row) for row in model[name].replicas])
    p = producer(lab, "zone")

    def matched(down):
        m = admin.list_topics(timeout=5)
        for name in ["ORIGINAL", "REVISED"]:
            if name not in m.topics:
                return False
            for part, row in enumerate(model[name].replicas):
                info = m.topics[name].partitions[part]
                if set(info.isrs) != set(row) - down or info.leader not in info.isrs:
                    return False
        return True

    for voter, zone in enumerate("ABC", 101):
        wait(lambda: matched(set()))
        down = {i for i in racks if racks[i] == zone}
        nodes = ["zone" + str(i) for i in [voter, *sorted(down)]]
        for key in nodes:
            lab.stop(key)
        wait(lambda: matched(down))
        for part in range(3):
            check(submit(p, "REVISED", part, zone) == voter - 101, "write")
        if zone == "A":
            negative = Producer(
                {
                    **cfg,
                    "acks": "all",
                    "enable.idempotence": False,
                    "retries": 0,
                    "message.timeout.ms": 10000,
                }
            )
            errors = []
            negative.produce(
                "ORIGINAL",
                "hold",
                partition=1,
                on_delivery=lambda e, m: errors.append(e.code() if e else None),
            )
            check(
                not negative.flush(15) and errors == [KafkaError.NOT_ENOUGH_REPLICAS],
                errors,
            )
            print("073 original P1 rejected below minimum ISR")
        for key in nodes:
            lab.start(key)
        wait(lambda: matched(set()))

        def caught():
            out = subprocess.check_output(
                [
                    "bash",
                    "bin/kafka-metadata-quorum.sh",
                    "--bootstrap-server",
                    cfg["bootstrap.servers"],
                    "describe",
                    "--replication",
                ],
                cwd=lab.home,
                text=True,
                timeout=45,
            )
            return helpers["voters"](out)

        wait(caught)
        print(
            "073",
            zone,
            "one voter and two brokers stopped, all revised writes acknowledged, ISR and quorum restored",
        )
    with closing(reader(lab, "zone")) as c:
        for part in range(3):
            c.assign([TP("REVISED", part, 0)])
            check([m.value() for m in take(c, 3)] == [b"A", b"B", b"C"], "zone order")
    print("073 reconciled nine writes")


def game(lab, course, check, wait):
    lab.cluster("game", [10, 11, 12], [10, 11, 12])
    topic(lab, "game", "pause")
    decision = runpy.run_path(str(course / "consumer-game-day.py"))["decision"]
    p = producer(lab, "game")
    with closing(reader(lab, "game", "drill")) as c:

        def joined():
            check(c.poll(0.3) is None, "unexpected baseline record")
            return bool(c.assignment())

        # An explicit commit provides the starting position before subscription.
        with closing(reader(lab, "game", "drill")) as init:
            init.commit(offsets=[TP("pause", 0, 0)], asynchronous=False)
        ownership_changed = False

        def revoked(consumer, partitions):
            nonlocal ownership_changed
            if partitions:
                ownership_changed = True

        c.subscribe(["pause"], on_revoke=revoked, on_lost=revoked)
        wait(joined)
        assigned = c.assignment()
        def owns():
            return not ownership_changed and c.assignment() == assigned

        check(owns(), "unstable assignment")
        c.pause(assigned)
        paused = True
        got = []
        samples = []
        start = time.monotonic()
        try:
            for t in range(1, 61):
                time.sleep(max(0, start + t - time.monotonic()))
                for n in [2 * t - 2, 2 * t - 1]:
                    check(submit(p, "pause", 0, str(n)) == n, n)
                if t <= 30:
                    check(c.poll(0.01) is None, "pause leaked")
                count = 2 * t - len(got)
                action = decision(
                    t,
                    count,
                    True,
                    True,
                    owns(),
                    len(
                        lab.sites["game"][1]
                        .list_topics(timeout=3)
                        .topics["pause"]
                        .partitions[0]
                        .isrs
                    )
                    == 3,
                )
                check(action != "ABORT", t)
                if t == 30:
                    check(action == "RESUME", "resume")
                    c.resume(assigned)
                    paused = False
                if t > 30:
                    for _ in range(min(count, 5)):
                        m = c.poll(2)
                        check(m is not None and not m.error(), "delivery")
                        check(owns(), "assignment changed during poll")
                        got.append(int(m.value()))
                    c.commit(message=m, asynchronous=False)
                if t % 5 == 0:
                    tp = TP("pause", 0)
                    samples.append(
                        c.get_watermark_offsets(tp, timeout=5)[1]
                        - c.committed([tp], timeout=5)[0].offset
                    )
        finally:
            if paused and owns():
                c.resume(assigned)
        check(
            samples == [10, 20, 30, 40, 50, 60, 45, 30, 15, 0, 0, 0]
            and got == list(range(120)),
            samples,
        )
        print(
            "077 live 5s gap samples",
            samples,
            "120 IDs reconciled, elapsed seconds",
            round(time.monotonic() - start, 2),
        )

    case = runpy.run_path(str(course / "incident-closure.py"))
    expected = case["EXPECTED"]
    topic(lab, "game", "reports")
    for event in expected[:-1] + ["e44"] + expected:
        submit(p, "reports", 0, event)
    with closing(reader(lab, "game")) as c:
        c.assign([TP("reports", 0, 0)])
        for verdict in [(1, 1, "HOLD"), (0, 0, "REVIEW")]:
            ids = [m.value().decode() for m in take(c, 45)]
            check(
                case["review"](case["WINDOWS"], expected, ids, True, 13)[1:] == verdict,
                verdict,
            )
    print(
        "071 same count, duplicate and missing held, corrected 45 eligible for review"
    )


def translated(lab, course, check, wait):
    import struct

    name = "east.orders"
    tp = TP(name, 0)

    def commit(group):
        with closing(reader(lab, "west", group)) as c:
            return c.committed([tp], timeout=8)[0].offset

    wait(lambda: commit("status") == 44)
    with closing(reader(lab, "west")) as c:
        check(c.get_watermark_offsets(tp, timeout=6) == (40, 46), "range")
        c.assign([TP(name, 0, 40)])
        records = take(c, 6)
        check(
            [(m.offset(), m.key(), m.value()) for m in records]
            == [(40 + i, f"k{i}".encode(), f"e{i}".encode()) for i in range(6)],
            "copy",
        )
        c.assign([TP("east.checkpoints.internal", 0, 0)])
        checkpoints = {}
        for m in take(c, 2):
            k = m.key()
            size = int.from_bytes(k[:2], "big")
            check(
                k[2 + size :] == b"\x00\x0beast.orders\x00\x00\x00\x00",
                "checkpoint partition",
            )
            version, up, down = struct.unpack(">hqq", m.value()[:18])
            check(version == 0, "checkpoint version")
            checkpoints[k[2 : 2 + size].decode()] = (up, down)
        check(checkpoints == {"status": (104, 44), "later": (104, 44)}, checkpoints)
        c.assign([TP("heartbeats", 0, 0)])
        check(take(c, 1)[0].key() == b"\x00\x04east\x00\x04west", "heartbeat")
        c.assign([TP(name, 0, 41)])
        check(
            [m.value() for m in take(c, 5)] == [b"e1", b"e2", b"e3", b"e4", b"e5"],
            "bounded reader",
        )
    check(commit("later") == 45, "later overwritten")
    print(
        "075 heartbeat, retained [40,46), six keyed copies, two checkpoints 104 -> 44, idle commits 44 and 45"
    )
    print("078 bounded read from 41 returned three replay candidates and e4,e5")


def coverage(lab, course, check, wait):
    objectives = runpy.run_path(str(course / "recovery-objectives.py"))
    drill = runpy.run_path(str(course / "regional-outage.py"))
    p = producer(lab, "east")
    for stage, ages in enumerate([[30, 90, 60], [40, 105, 70]]):
        measured = {}
        with closing(reader(lab, "west")) as c:
            for part, age in enumerate(ages):
                batch = [json.dumps([stage, part, i, -age - 3 + i]) for i in range(4)]
                for item in batch:
                    submit(p, "ledger", part, item)
                c.assign([TP("east.ledger", part, 4 * stage)])
                actual = [m.value().decode() for m in take(c, 4)]
                check(actual == batch, "contiguous prefix")
                measured["p" + str(part)] = -json.loads(actual[-1])[3]
        if stage == 0:
            points = {k: -v for k, v in measured.items()}
            check(objectives["assess"](points, True, 1380) == (90, 1380), "objectives")
        else:
            check(
                measured == drill["POINTS"]
                and drill["coverage"](measured, True) == 105,
                "cutoff",
            )
            check(
                drill["coverage"]({"p0": 40, "p2": 70}, True) is None,
                "missing partition",
            )
        print("074/078 verified mirrored batches with synthetic coverage ages", ages)


def fileconfig(lab):
    return {
        "connector.class": "org.apache.kafka.connect.file.FileStreamSourceConnector",
        "file": str(lab.root / "input.txt"),
        "topic": "stream-b",
        "tasks.max": "1",
        "key.converter": "org.apache.kafka.connect.storage.StringConverter",
        "value.converter": "org.apache.kafka.connect.storage.StringConverter",
    }


def files(lab, course, check, wait):
    for name in ("Source", "Checkpoint", "Heartbeat"):
        check(lab.rest("connectors/" + name, method="DELETE"), "remove mirror")
    topic(lab, "west", "stream-b")
    (lab.root / "input.txt").write_text("B1\nB2\nB3\n")
    put(lab, wait, "orders-source", fileconfig(lab))
    print("file source ready")


def crash(lab, course, check, wait):
    base = "connectors/orders-source/"
    src = lab.root / "input.txt"

    def cursor(worker, n):
        info = lab.rest(base + "offsets", worker=worker)
        return info and info["offsets"] == [
            {"partition": {"filename": str(src)}, "offset": {"position": n}}
        ]

    wait(lambda: cursor("worker1", 9))
    with closing(reader(lab, "west")) as c:
        tp = TP("stream-b", 0)
        check(c.get_watermark_offsets(tp, timeout=6)[1] == 3, "B3")
        with src.open("a") as f:
            f.write("B4\nB5\n")
        wait(lambda: c.get_watermark_offsets(tp, timeout=5)[1] == 5, 10)
        lab.stop("worker1")
        with src.open("a") as f:
            f.write("B6\nB7\nB8\n")
        lab.worker("worker2", 3000)

        def moved():
            s = lab.rest(base + "status", worker="worker2")
            return (
                s
                and len(s["tasks"]) == 1
                and s["tasks"][0]["worker_id"] == lab.addr("worker2")
                and s["tasks"][0]["state"] == "RUNNING"
            )

        wait(moved)
        wait(lambda: cursor("worker2", 24))
        end = c.get_watermark_offsets(tp, timeout=5)[1]
        c.assign([TP("stream-b", 0, 0)])
        seq = [m.value().decode() for m in take(c, end)]
        print("079 cursor 9 -> 24, replacement published", seq)
        check(
            seq == ["B" + str(i) for i in [1, 2, 3, 4, 5, 4, 5, 6, 7, 8]],
            "crash missed replay window",
        )
    lab.worker("worker1")
    wait(lambda: lab.rest(base + "status"))
    admin = lab.sites["west"][1]
    for suffix, n in [("configs", 1), ("offsets", 3), ("status", 3)]:
        name = "orders-connect-" + suffix
        r = ConfigResource(ResourceType.TOPIC, name)
        check(
            admin.describe_configs([r])[r].result(15)["cleanup.policy"].value
            == "compact",
            name,
        )
        parts = admin.list_topics(timeout=5).topics[name].partitions
        check(
            len(parts) == n
            and all(len(m.isrs) == len(m.replicas) == 3 for m in parts.values()),
            name,
        )
    print(
        "079 REST task moved, three compacted internal topics with 1/3/3 partitions and RF3"
    )


def lifecycle(lab, course, check, wait):
    model = runpy.run_path(str(course / "connector-row-lifecycle.py"))
    name = "receipts"
    topic(lab, "west", name)
    out = lab.root / "sink.txt"
    options = {
        "connector.class": "org.apache.kafka.connect.file.FileStreamSinkConnector",
        "file": str(out),
        "topics": name,
        "tasks.max": "1",
        "key.converter": "org.apache.kafka.connect.storage.StringConverter",
        "value.converter": "org.apache.kafka.connect.json.JsonConverter",
        "value.converter.schemas.enable": "false",
        "transforms": "project",
        "transforms.project.type": "org.apache.kafka.connect.transforms.ExtractField$Value",
        "transforms.project.field": "event_id",
    }
    put(lab, wait, "orders-sink", options)
    p = producer(lab, "west")
    row = model["ROW"]
    payload = json.dumps(dict(zip(model["FIELDS"], row)))
    for i in range(2):
        check(submit(p, name, 0, payload, row[1]) == i, i)
    tp = TP(name, 0)
    with closing(reader(lab, "west", "connect-orders-sink")) as c:
        wait(lambda: c.committed([tp], timeout=8)[0].offset == 2)
    check(out.read_text().splitlines() == [row[0], row[0]], "sink projection")
    print("080 Connect sink projected two copies of evt-42-1, group committed 2")
    with closing(sqlite3.connect(lab.root / "receipts.db")) as db:
        db.execute("CREATE TABLE receipts " + model["DDL"])
        for attempt in (0, 1):
            with closing(reader(lab, "west", "sqlite")) as c:
                if not attempt:
                    c.commit(offsets=[TP(name, 0, 0)], asynchronous=False)
                check(c.committed([tp], timeout=6)[0].offset == 0, "premature commit")
                c.assign([tp])
                for m in take(c, 1 + attempt):
                    result = model["apply"](db, m.key().decode(), m.value())
                    check(result == ("insert" if not attempt else "replay"), result)
                    if attempt:
                        c.commit(message=m, asynchronous=False)
        bad = dict(zip(model["FIELDS"], row))
        bad["amount_cents"] += 1
        check(submit(p, name, 0, json.dumps(bad), row[1]) == 2, "conflict")
        with closing(reader(lab, "west", "sqlite")) as c:
            c.assign([tp])
            m = take(c, 1)[0]
            try:
                model["apply"](db, m.key().decode(), m.value())
            except ValueError as e:
                check("different content" in str(e), "wrong conflict")
            else:
                raise RuntimeError("accepted conflicting content")
            check(
                c.committed([tp], timeout=8)[0].offset == 2
                and db.execute("select * from receipts").fetchall() == [row],
                "durability",
            )
        print(
            "080 SQLite reader reopened at 0, two replays, one durable row, conflicting cents held at offset 2"
        )


def transition(db, old, epoch, new):
    # This fixed rehearsal permits exactly one cutover and one failback.
    steps = {("east", 1, "paused"): 2, ("paused", 2, "west"): 2,
             ("west", 2, "paused"): 3, ("paused", 3, "east"): 3}
    key = (old, epoch, new)
    if type(epoch) is not int or key not in steps:
        raise ValueError("Transition outside the approved rehearsal")
    with db:
        changed = db.execute(
            "UPDATE owner SET site=?,epoch=? WHERE site=? AND epoch=?",
            (new, steps[key], old, epoch),
        )
        if changed.rowcount != 1:
            raise ValueError("Stale or ambiguous owner")


def verify_copy(consumer, name, expected):
    # Dedicated, non-transactional, dense partition starting at zero.
    tp = TP(name, 0)
    def bounds():
        if consumer.get_watermark_offsets(tp, timeout=8) != (0, len(expected)):
            raise ValueError("Unexpected retained range for " + name)
    bounds()
    consumer.assign([TP(name, 0, 0)])
    actual = [(m.offset(), m.key().decode(), m.value().decode())
              for m in take(consumer, len(expected))]
    if actual != [(i, key, value) for i, (key, value) in enumerate(expected)]:
        raise ValueError("Unexpected ordered records for " + name)
    bounds()


def cutover(lab, course, check, wait):
    # A single SQLite authority models atomic admission. Kafka publication is separate.
    drill = runpy.run_path(str(course / "regional-outage.py"))
    topic(lab, "west", "accepted")
    topic(lab, "east", "recovered")
    path = lab.root / "authority.db"
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""CREATE TABLE owner(site TEXT, epoch INTEGER);
        INSERT INTO owner VALUES('east',1);
        CREATE TABLE events(id TEXT PRIMARY KEY,body TEXT,epoch INTEGER);
        CREATE TABLE effects(id TEXT PRIMARY KEY,body TEXT);""")

        def admit(site, epoch, event, body):
            if (site not in ("east", "west") or type(epoch) is not int
                    or any(type(v) is not str or not v.strip() for v in (event, body))):
                return "DENIED"
            with closing(sqlite3.connect(path)) as writer, writer:
                writer.execute("BEGIN IMMEDIATE")
                if writer.execute("SELECT * FROM owner").fetchone() != (site, epoch):
                    return "DENIED"
                existing = writer.execute(
                    "SELECT body FROM events WHERE id=?", (event,)
                ).fetchone()
                if existing:
                    return "DUPLICATE" if existing == (body,) else "CONFLICT"
                writer.execute("INSERT INTO events VALUES(?,?,?)", (event, body, epoch))
                return "ACCEPTED"

        def change(old, epoch, new):
            transition(db, old, epoch, new)

        check(admit("east", 1, "baseline", "ok") == "ACCEPTED", "initial")
        check(admit("east", 1, " ", "invalid") == admit("east", 1, "bad", "") == "DENIED",
              "missing event identity or body")
        lab.stop("east1")
        change("east", 1, "paused")
        check(
            admit("east", 1, "stale", "x")
            == admit("west", 2, "early", "x")
            == "DENIED",
            "paused",
        )
        check(
            admit("paused", 2, "invalid-owner", "x") == "DENIED"
            and not db.execute("SELECT 1 FROM events WHERE id='invalid-owner'").fetchone(),
            "pause marker must never authorize a write",
        )
        change("paused", 2, "west")
        check(admit("east", 1, "stale", "x") == "DENIED", "old epoch")
        p = producer(lab, "west")
        expected = drill["EXPECTED"]
        for i, event in enumerate(expected):
            check(admit("west", 2, event, "order-" + event) == "ACCEPTED", "owner")
            check(submit(p, "accepted", 0, "order-" + event, event) == i, "accepted")
        check(
            admit("west", 2, "e12", "order-e12") == "DUPLICATE"
            and admit("west", 2, "e12", "changed") == "CONFLICT",
            "id checks",
        )
        with closing(reader(lab, "west")) as c:
            c.assign([TP("accepted", 0, 0)])
            records = [(m.key().decode(), m.value().decode()) for m in take(c, 12)]
        check(
            records
            == db.execute(
                "SELECT id,body FROM events WHERE epoch=2 ORDER BY id"
            ).fetchall(),
            "ledger",
        )
        with db:
            db.executemany("INSERT INTO effects VALUES(?,?)", records[:-1])

        def applied():
            return tuple(r[0] for r in db.execute("SELECT id FROM effects ORDER BY id"))

        check(
            drill["reconcile"](applied() + ("e11",)) == "missing=e12 extra=e11"
            and applied() == expected[:-1],
            "audit",
        )
        with db:
            for _ in range(2):
                db.execute("INSERT OR IGNORE INTO effects VALUES(?,?)", records[-1])
        check(
            applied() == expected
            and db.execute("SELECT * FROM effects ORDER BY id").fetchall() == records,
            "repair",
        )
        print(
            "078 east stopped, 12 west events, report duplicated e11, e12 repaired twice with one durable effect"
        )
        change("west", 2, "paused")
        check(admit("west", 2, "stale", "x") == "DENIED", "west pause")
        with closing(reader(lab, "west")) as c:
            verify_copy(c, "accepted", records)
        lab.start("east1")

        def ready():
            try:
                return "recovered" in lab.sites["east"][1].list_topics(timeout=3).topics
            except KafkaException:
                return False

        wait(ready)
        p = producer(lab, "east")
        for event, body in records:
            submit(p, "recovered", 0, body, event)
        with closing(reader(lab, "east")) as c:
            verify_copy(c, "recovered", records)
        with closing(reader(lab, "west")) as c:
            verify_copy(c, "accepted", records)
        print("076 frozen west and restored east verified ordered offsets, keys, values and [0,12) bounds")
        change("paused", 3, "east")
        check(
            admit("east", 1, "stale", "x")
            == admit("west", 2, "stale", "x")
            == "DENIED",
            "stale writer",
        )
        check(admit("east", 3, "final", "ok") == "ACCEPTED", "reactivation")
        print(
            "076 east 1 -> pause -> west 2 -> pause -> east 3, denied stale epochs, checked 12 replayed records"
        )


def replication(lab, course, check, wait):
    lab.cluster("east", [1], [1])
    lab.cluster("west", [10, 11, 12], [10, 11, 12])
    lab.worker("worker1", 15000)
    for phase in (seed, mirror, translated, coverage, files, crash, lifecycle, cutover):
        phase(lab, course, check, wait)
