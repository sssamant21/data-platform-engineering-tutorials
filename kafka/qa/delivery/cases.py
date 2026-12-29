"""Chapter acceptance checks against an isolated, runner-owned cluster."""
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import socket
import ssl
import subprocess
import time

from confluent_kafka import Consumer, Producer, KafkaError, KafkaException, TopicPartition as TP
from confluent_kafka.admin import (AdminClient, NewTopic, UserScramCredentialUpsertion,
    UserScramCredentialDeletion, ScramCredentialInfo, ScramMechanism, ResourceType,
    ResourcePatternType, AclBinding, AclBindingFilter, AclOperation, AclPermissionType)


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def wait(fn, seconds=65):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if fn():
            return
        time.sleep(.5)
    raise TimeoutError(fn)


def create(admin, name, layout):
    spec = NewTopic(name, len(layout), replica_assignment=layout, config={"min.insync.replicas": "2"})
    admin.create_topics([spec], request_timeout=20)[name].result(25)
    wait(lambda: healthy(admin, name, layout))


def healthy(admin, name, layout, down=None):
    topic = admin.list_topics(timeout=5).topics.get(name)
    if not topic or len(topic.partitions) != len(layout):
        return False
    for i, row in enumerate(layout):
        p = topic.partitions[i]
        if p.replicas != row or set(p.isrs) != set(row)-{down} or p.leader not in p.isrs:
            return False
    return True


def send(p, topic, value, partition=0, headers=None, error=None):
    acks = []
    p.produce(topic, value=value, partition=partition, headers=headers,
              on_delivery=lambda e, m: acks.append((e.code() if e else None, m.offset())))
    check(p.flush(20) == 0 and len(acks) == 1 and acks[0][0] == error, (topic, acks, error))
    return acks[0][1]


def move(root, home, addr, cfg, admin, registered, start, stop, java, course):
    layout = [[10, 11, 12] if i in (0, 3, 5) else [10, 13, 14] for i in range(6)]
    create(admin, "moves", layout)
    writer = Producer({**cfg, "acks": "all", "enable.idempotence": True})
    for i, size in enumerate([120, 100, 80, 60, 40, 20]):
        check(send(writer, "moves", bytes(size*1024), i) == 0, i)
    start(15)
    wait(lambda: registered(6))
    check(healthy(admin, "moves", layout), "addition changed assignment")
    plan = {"version": 1, "partitions": []}
    for i in (0, 2):
        layout[i][0] = 15
        plan["partitions"].append({"topic": "moves", "partition": i, "replicas": layout[i]})
    path = root / "plan.json"
    path.write_text(json.dumps(plan))
    for action in ("--execute", "--verify"):
        subprocess.run(["bin/kafka-reassign-partitions.sh", "--bootstrap-server", addr[11],
                        "--command-config", root / "reviewer.properties", "--reassignment-json-file", path, action], cwd=home, check=True,
                       timeout=80, stdout=subprocess.DEVNULL, env=cli_env())
        wait(lambda: healthy(admin, "moves", layout))
    print("041 unassigned broker 15 added, P0 and P2 moved, six assignments and full ISR verified")
    maintenance = [[10, 11, 12], [10, 11, 12]]
    create(admin, "window", maintenance)
    for i in range(2):
        check(send(writer, "window", "before", i) == 0, i)
    stop(10)
    wait(lambda: healthy(admin, "window", maintenance, 10))
    for i in range(2):
        check(send(writer, "window", "during", i) == 1, i)
    start(10)
    wait(lambda: healthy(admin, "window", maintenance) and healthy(admin, "moves", layout))
    from contextlib import closing
    with closing(Consumer({**cfg, "group.id": "verify", "enable.auto.commit": False})) as c:
        for name, parts in [("moves", 6), ("window", 2)]:
            for i in range(parts):
                c.assign([TP(name, i, 0)])
                expected = [bytes([120,100,80,60,40,20][i]*1024)] if name == "moves" else [b"before", b"during"]
                for value in expected:
                    m = c.poll(10)
                    check(m is not None and not m.error() and m.value() == value, "record mismatch")
    print("042 broker 10 stopped, ISR 3 to 2 to 3, both writes acknowledged, ten records reconciled")


def cli_env():
    return {"PATH": os.environ["PATH"], "KAFKA_HEAP_OPTS": "-Xms32m -Xmx192m",
            "KAFKA_OPTS": "-XX:ActiveProcessorCount=2"}


def access(root, home, addr, cfg, admin, registered, start, stop, java, course):
    import csv
    from contextlib import closing
    ca = str(root / "server.pem")
    context = ssl.create_default_context(cafile=ca)
    endpoint = ("127.0.0.1", int(addr[21].split(":")[1]))
    for host in ("127.0.0.1", "wrong.invalid"):
        with socket.create_connection(endpoint, timeout=5) as sock:
            try:
                with context.wrap_socket(sock, server_hostname=host) as tls:
                    check(host == "127.0.0.1" and tls.version() in ("TLSv1.2", "TLSv1.3"), host)
            except ssl.SSLCertVerificationError as e:
                check(host == "wrong.invalid" and e.verify_code == 62, e.verify_code)
    print("044 listener certificate accepted for loopback IP, mismatched hostname rejected")
    mech = ScramMechanism.SCRAM_SHA_512
    secrets_by_user = {}

    def provision(users):
        for name in users:
            password = secrets.token_hex(24)
            secrets_by_user[name] = password
            change = UserScramCredentialUpsertion(name, ScramCredentialInfo(mech, 8192), password.encode())
            admin.alter_user_scram_credentials([change])[name].result(15)

    def client(name, broker=11):
        return {"bootstrap.servers": addr[broker+10], "security.protocol": "SASL_SSL",
                "ssl.ca.location": ca, "ssl.endpoint.identification.algorithm": "https",
                "sasl.mechanism": "SCRAM-SHA-512", "sasl.username": name,
                "sasl.password": secrets_by_user[name], "log_level": 0}

    def probe(name, action, topic="", group="", expected="", broker=11):
        import sys
        data = [client(name, broker), action, topic, group, expected]
        subprocess.run([sys.executable, str(Path(__file__).with_name("probe.py"))],
                       input=json.dumps(data), text=True, check=True, timeout=30)

    def rule(user, resource, name, op, cls=AclBinding):
        return cls(resource, name, ResourcePatternType.LITERAL, "User:"+user, "*", op,
                   AclPermissionType.ALLOW)

    rules = []
    for t in ("red", "blue"):
        create(admin, t+".orders", [[11, 12, 10]])
        provision([t+"-reader", t+"-writer"])
        rules.extend([rule(t+"-writer", ResourceType.TOPIC, t+".orders", AclOperation.WRITE),
                      rule(t+"-reader", ResourceType.TOPIC, t+".orders", AclOperation.READ),
                      rule(t+"-reader", ResourceType.GROUP, t+".audit", AclOperation.READ)])
    for future in admin.create_acls(rules).values():
        future.result(20)
    props = root / "reviewer.properties"
    listing, = [s for s in re.findall(r"```bash\n(.*?)```", next(course.glob("046-*md")).read_text(), re.S)
                if "kafka-acls.sh" in s]
    output = subprocess.check_output(["bash", "-c", listing], cwd=home, timeout=60, text=True,
                                     env={**cli_env(), "LAB_BOOTSTRAP": addr[11], "REVIEWER_CONFIG": str(props)})
    check(all("User:"+name in output for name in ("blue-writer", "blue-reader", "red-reader")), "ACL list")
    for t, other in (("red", "blue"), ("blue", "red")):
        writer = Producer({**client(t+"-writer"), "enable.idempotence": True, "message.timeout.ms": 12000})
        check(send(writer, t+".orders", t+"-control") == 0, t)
        probe(t+"-writer", "write", other+".orders")
        probe(t+"-reader", "read", t+".orders", t+".audit", t+"-control")
        probe(t+"-reader", "topic", other+".orders", t+".audit")
        probe(t+"-reader", "group", t+".orders", other+".audit")
    print("045 SCRAM-SHA-512 over TLS, four application principals")
    print("046 two ACL listings, six exact grants, four positive checks and six explicit denials")

    old, new = "red-writer-v1", "red-writer-v2"
    provision([old, new])
    writes = [rule(n, ResourceType.TOPIC, "red.orders", AclOperation.WRITE) for n in (old, new)]
    for future in admin.create_acls(writes).values():
        future.result(20)
    time.sleep(1)
    first, second = [Producer({**client(n), "enable.idempotence": True, "message.timeout.ms": 10000})
                     for n in (old, new)]
    check(send(second, "red.orders", "canary") == 1, "canary")
    probe(new, "write", "blue.orders")
    with (course / "rotation-events.csv").open() as f:
        events = list(csv.DictReader(f))
    check([e["writer"] for e in events] == ["v1"]*2 + ["v2"]*10, "schedule")
    for offset, e in enumerate(events, 2):
        p = first if e["writer"] == "v1" else second
        check(send(p, "red.orders", e["event_id"]) == offset, "handoff")
    with closing(Consumer({**client("red-reader"), "group.id": "red.audit",
                           "enable.auto.commit": False, "auto.offset.reset": "earliest"})) as c:
        c.subscribe(["red.orders"])
        for item in ["red-control", "canary"] + [f"E{i:02}" for i in range(1, 13)]:
            m = c.poll(15)
            check(m is not None and not m.error() and m.value() == item.encode(), "receipt")
    removal = rule(old, ResourceType.TOPIC, "red.orders", AclOperation.WRITE, AclBindingFilter)
    deleted = admin.delete_acls([removal])[removal].result(15)
    check(len(deleted) == 1, "one ACL")
    time.sleep(1)
    send(first, "red.orders", "retired", error=KafkaError.TOPIC_AUTHORIZATION_FAILED)
    del first
    admin.alter_user_scram_credentials([UserScramCredentialDeletion(old, mech)])[old].result(15)
    time.sleep(1)
    for i in (11, 12):
        probe(old, "login", broker=i)
    del secrets_by_user[old]
    replacement = Producer({**client(new), "enable.idempotence": True, "message.timeout.ms": 10000})
    offset = send(replacement, "red.orders", "after")
    check(offset == 14, "unexpected post-retirement offset")
    with closing(Consumer({**client("red-reader"), "group.id": "red.audit",
                           "enable.auto.commit": False, "auto.offset.reset": "error"})) as reader:
        reader.assign([TP("red.orders", 0, offset)])
        receipt = reader.poll(15)
        check(receipt is not None and not receipt.error()
              and (receipt.topic(), receipt.partition(), receipt.offset(), receipt.value())
              == ("red.orders", 0, offset, b"after"), "post-retirement receipt mismatch")
        check(reader.get_watermark_offsets(TP("red.orders", 0), timeout=5) == (0, offset + 1),
              "unexpected Red log bounds")
    probe(new, "write", "blue.orders")
    print("048 E01-E12 reconciled, former client denied, fresh v1 rejected twice")
    print("048 fresh v2 Red acknowledged and received at P0 offset 14, end 15, Blue denied")


def privacy(root, home, addr, cfg, admin, registered, start, stop, java, course):
    from contextlib import closing
    for name in ("orders", "orders-dlq"):
        create(admin, name, [[11, 12, 10]])
    writer = Producer({**cfg, "acks": "all"})
    headers = [("debug_email", b"example@example.invalid"), ("trace_id", b"trace-82"),
               ("debug_email", b"redacted")]
    send(writer, "orders", "synthetic", headers=headers)
    with closing(Consumer({**cfg, "group.id": "review", "enable.auto.commit": False})) as c:
        def read(name):
            c.assign([TP(name, 0, 0)])
            m = c.poll(10)
            check(m is not None and not m.error() and m.headers() == headers, "ordered headers")
            return m
        original = read("orders")
        send(writer, "orders-dlq", original.value(), headers=original.headers())
        tp = TP("orders", 0, 1)
        check(admin.delete_records([tp])[tp].result(20).low_watermark == 1, "source boundary")
        check(c.get_watermark_offsets(tp, timeout=5) == (1, 1), "source range")
        check(read("orders-dlq").value() == b"synthetic", "copy lost")
    print("047 source start=end=1, separate DLQ copy retained both repeated headers")


def benchmark(root, home, addr, cfg, admin, registered, start, stop, java, course):
    import hashlib
    import struct
    corpus = runpy.run_path(str(course / "batch-compression.py"))["corpus"]
    for name in ("random", "orders"):
        parts = corpus(name == "orders")
        data = b"".join(struct.pack(">I", len(v)) + v for row in zip(*parts) for v in row)
        (root / name).write_bytes(data)
        print(name, "input SHA256", hashlib.sha256(data).hexdigest())
    a, b = re.findall(r"```properties\n(.*?)```", next(course.glob("050-*md")).read_text(), re.S)
    (root / "A").write_text(a)
    (root / "B").write_text(b)
    for name in ("profile", "calibration", "baseline", "compressed", "rollback"):
        layout = [[10+i%6, 10+(i+1)%6, 10+(i+2)%6] for i in range(12)]
        create(admin, name, layout)
    # Keep compilation outside the measured JVM and retain application stack traces.
    classes = root / "benchmark-classes"
    classes.mkdir()
    cp = os.pathsep.join(str(jar) for jar in sorted((home / "libs").glob("*.jar")))
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-cp", cp,
                    "-d", str(classes), str(Path(__file__).resolve().with_name("Benchmark.java"))],
                   cwd=root, check=True, timeout=60)
    runtime = java.copy()
    runtime[runtime.index("-cp") + 1] = str(classes) + os.pathsep + cp
    subprocess.run(runtime + ["Benchmark", addr[11]], cwd=root, check=True, timeout=220)
