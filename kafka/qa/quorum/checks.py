"""Client checks called by run.py with only runner-created endpoint addresses."""
import json
import os
import re
import shutil
import subprocess
import time

from confluent_kafka import Producer, KafkaException, KafkaError
from confluent_kafka.admin import AdminClient, NewTopic


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def eventually(fn, seconds=70):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        value = fn()
        if value:
            return value
        time.sleep(1)
    raise TimeoutError(fn)


def exercise(root, home, addr, cid, start, stop, course):
    config = root / "client.properties"
    config.write_text("default.api.timeout.ms=12000\nrequest.timeout.ms=6000\n")
    env = {"PATH": os.environ["PATH"], "BOOTSTRAP": addr[201], "CLIENT_CONFIG": str(config),
           "KAFKA_HEAP_OPTS": "-Xms32m -Xmx192m", "KAFKA_OPTS": "-XX:ActiveProcessorCount=2"}
    settings = {"bootstrap.servers": addr[201], "log_level": 0}
    admin = AdminClient(settings)

    def ready():
        try:
            cluster = admin.list_topics(timeout=2)
            return cluster.cluster_id == cid and set(cluster.brokers) == {201, 202, 203}
        except KafkaException:
            return False
    eventually(ready)

    def cli(args, stdin=""):
        result = subprocess.run(args, input=stdin, capture_output=True, text=True,
                                cwd=home, timeout=90, env=env)
        check(result.returncode == 0, (args, result.stderr[-900:], result.stdout[-300:]))
        if stdin:
            check(not [line for line in result.stderr.splitlines() if "ERROR" in line and
                       "Ignoring control record with type" not in line], result.stderr[-900:])
        return result.stdout

    def lesson(n, stdin=""):
        body = next(course.glob(f"{n:03}-*.md")).read_text()
        block, = [s for s in re.findall(r"```bash\n(.*?)```", body, re.S) if "bin/kafka-" in s]
        return cli(["bash", "-c", block], stdin)

    def quorum(*args):
        return cli(["bin/kafka-metadata-quorum.sh", "--bootstrap-server", addr[201], *args])

    def directory(i):
        return re.search(r"(?m)^directory.id=(\S+)", (root / f"data-{i}/meta.properties").read_text())[1]

    def status(output, ids):
        fields = dict(re.findall(r"(?m)^(\w+):\s+(.+)$", output))
        check(fields["ClusterId"] == cid, "cluster")
        voters = {v["id"]: v["directoryId"] for v in json.loads(fields["CurrentVoters"])}
        check(voters == {i: directory(i) for i in ids}, voters)
        leader = int(fields["LeaderId"])
        check(leader in ids, leader)
        return leader, int(fields["LeaderEpoch"]), int(fields["HighWatermark"])

    def caught(ids, observer=False, output=None):
        raw = output or quorum("describe", "--replication")
        rows = {int(r[0]): r for line in raw.splitlines() if len(r := line.split()) == 7 and r[0].isdigit()}
        for i in ids:
            row = rows.get(i)
            if not row or row[1] != directory(i) or row[3] != "0" or int(row[5]) < 1:
                return False
            if row[6] not in (["Observer"] if observer and i == 104 else ["Leader", "Follower"]):
                return False
        return True

    voters = {101, 102, 103}
    report = lesson(31)
    leader, epoch, hw = status(report, voters)
    check(re.search(r"kraft.version.*FinalizedVersionLevel:\s*1\b", report), report[-600:])
    eventually(lambda: caught(voters | {104}, True))
    print("031 kraft.version 1, three voters and caught-up observer 104")

    def create(name, seconds=15):
        spec = NewTopic(name, 3, 3, config={"min.insync.replicas": "2"})
        admin.create_topics([spec], operation_timeout=seconds-1, request_timeout=seconds)[name].result(seconds+5)

    create("orders")
    writer = Producer({**settings, "acks": "all", "message.timeout.ms": 12000})

    def send(name):
        results = []
        writer.produce(name, value=b"synthetic", partition=1,
                       on_delivery=lambda e, m: results.append((e, m.offset())))
        check(writer.flush(15) == 0 and len(results) == 1 and results[0][0] is None, results)
        return results[0][1]
    check(send("orders") == 0, "baseline")

    def snapshot():
        files = sorted((root / f"data-{leader}/__cluster_metadata-0").glob("0*-*.checkpoint"))
        return files[-1] if files and b"orders" in files[-1].read_bytes() else None
    copy = shutil.copy(eventually(snapshot), root)
    env["SNAPSHOT"] = str(copy)
    decoded = lesson(32, "ls /image/topics/byName\nexit\n")
    check(any('"type":"TOPIC_RECORD"' in line and '"name":"orders"' in line for line in decoded.splitlines()) and "orders" in decoded.split("[ Kafka Metadata Shell ]")[-1]
          and "[ Kafka Metadata Shell ]" in decoded, decoded[-500:])
    print("032 copied populated snapshot, decoded records and listed orders in shell")

    stop(leader)
    time.sleep(6)
    new, current, mark = status(quorum("describe", "--status"), voters)
    check(new != leader and current > epoch and mark > hw, "election")
    other, = voters - {leader, new}
    stop(other)
    time.sleep(7)
    try:
        create("receipts-v2", 6)
    except KafkaException as e:
        check(e.args[0].code() in (KafkaError._TIMED_OUT, KafkaError.REQUEST_TIMED_OUT,
                                   KafkaError.NOT_CONTROLLER), e)
        print("033 new leader and higher epoch, one voter left, create returned", e.args[0].name())
    else:
        raise RuntimeError("metadata change succeeded without a majority")
    check(send("orders") == 1, "existing partition")
    start(leader)
    start(other)
    eventually(lambda: caught(voters | {104}, True))
    report = lesson(34)
    live, term, before = status(report, voters)
    check(term >= current and before > mark, "recovery")
    eventually(lambda: caught(voters, output=lesson(34)))
    print("034 orders write acknowledged during loss, recovered majority and zero voter lag")

    # Check the outcome after recovery before deciding whether a create is needed.
    existing = admin.list_topics(timeout=10).topics
    if "receipts-v2" not in existing:
        create("receipts-v2")
        print("036 absent after recovery, new create acknowledged")
    else:
        print("036 present after recovery, skipped duplicate create")
    check(send("receipts-v2") == 0, "receipts")
    observed = lesson(36)
    active, term2, after = status(observed, voters)
    check(active == live and term2 == term and after > before, "progress")
    check("PartitionCount: 3" in observed and "ReplicationFactor: 3" in observed
          and "min.insync.replicas=2" in observed, observed[-600:])
    identity = re.search(r"TopicId:\s*(\S+)", observed)[1]
    check(len(re.findall(r"Isr:\s*\d+,\d+,\d+", observed)) == 3, observed[-600:])
    print("036 three partitions, RF3, minimum ISR 2, all replicas in sync, partition 1 acknowledged")

    retiring = max(voters - {active})
    stop(retiring)
    create("during-maintenance")
    start(retiring)
    eventually(lambda: caught(voters | {104}, True))
    check(status(quorum("describe", "--status"), voters)[:2] == (active, term), "restart")
    quorum("--command-config", str(root / "104.properties"), "add-controller")
    four = voters | {104}
    check(status(quorum("describe", "--status"), four)[:2] == (active, term), "addition")
    eventually(lambda: caught(four))
    old_id = directory(retiring)
    stop(retiring)
    final = four - {retiring}
    eventually(lambda: caught(final))
    check(status(quorum("describe", "--status"), four)[0] == active, "leader changed")
    quorum("remove-controller", "--controller-id", str(retiring), "--controller-directory-id", old_id)
    create("after-replacement")
    report = lesson(36)
    check(status(report, final)[2] > after and identity in report, "post change")
    eventually(lambda: caught(final))
    print("035 follower restarted with original identity, voter count 3 to 4 to 3, topic ID stable")
