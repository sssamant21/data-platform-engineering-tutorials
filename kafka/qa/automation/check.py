"""Isolated TLS lab. Only accepts the checked Kafka binary archive."""

from contextlib import closing
from pathlib import Path
import csv, json, runpy, sched, shutil, subprocess, sys, tempfile, time
from confluent_kafka import Consumer, Producer, TopicPartition as TP, KafkaError
from confluent_kafka.admin import NewTopic

HERE = Path(__file__).resolve().parent
COURSE = HERE.parents[1] / "edition-2"
cases = runpy.run_path(str(HERE.parent / "delivery/cases.py"))
check, wait, create, healthy, send = [
    cases[k] for k in ("check", "wait", "create", "healthy", "send")
]
take = runpy.run_path(str(HERE.parent / "admin/checks.py"))["take"]


def client(cfg, group="orders-dashboard"):
    return Consumer(
        {
            **cfg,
            "group.id": group,
            "enable.auto.commit": False,
            "auto.offset.reset": "error",
        }
    )


def fill(cfg, topic, parts, count):
    p = Producer({**cfg, "enable.idempotence": True})
    errors = []
    for i in range(parts):
        for n in range(count):
            p.produce(
                topic,
                f"{i}-{n}",
                partition=i,
                on_delivery=lambda e, m: errors.append(e) if e else None,
            )
    check(not p.flush(30) and not errors, "publication")


def audit_client(root, addr, admin):
    import secrets
    from confluent_kafka.admin import (
        AclBinding,
        ResourceType,
        ResourcePatternType,
        AclOperation,
        AclPermissionType,
        UserScramCredentialUpsertion,
        ScramCredentialInfo,
        ScramMechanism,
    )

    secret = secrets.token_hex(24)
    credential = UserScramCredentialUpsertion(
        "observer",
        ScramCredentialInfo(ScramMechanism.SCRAM_SHA_512, 8192),
        secret.encode(),
    )
    admin.alter_user_scram_credentials([credential])["observer"].result(15)
    grants = [
        AclBinding(
            kind,
            name,
            ResourcePatternType.LITERAL,
            "User:observer",
            "*",
            AclOperation.DESCRIBE,
            AclPermissionType.ALLOW,
        )
        for kind, name in [
            (ResourceType.TOPIC, "orders"),
            (ResourceType.GROUP, "orders-dashboard"),
        ]
    ]
    for f in admin.create_acls(grants).values():
        f.result(15)
    time.sleep(1)
    return {
        "bootstrap.servers": addr[21],
        "security.protocol": "SASL_SSL",
        "ssl.ca.location": str(root / "server.pem"),
        "sasl.mechanism": "SCRAM-SHA-512",
        "sasl.username": "observer",
        "sasl.password": secret,
        "log_level": 0,
    }


def negatives(root, home, addr, watch):
    from confluent_kafka import KafkaException
    import socket

    desc = subprocess.check_output(
        [
            "bash",
            "bin/kafka-consumer-groups.sh",
            "--bootstrap-server",
            addr[11],
            "--command-config",
            root / "reviewer.properties",
            "--describe",
            "--group",
            "orders-dashboard",
        ],
        cwd=home,
        timeout=45,
        text=True,
    )
    measured = [
        list(map(int, row[2:6]))
        for line in desc.splitlines()
        if (row := line.split())[:2] == ["orders-dashboard", "orders"]
    ]
    check(sorted(measured) == [[0, 901, 1000, 99], [1, 999, 1000, 1]], measured)
    with closing(client(watch, "ungranted")) as c:
        c.subscribe(["orders"])
        m = c.poll(18)
        check(
            m is not None
            and m.error()
            and m.error().code() == KafkaError.GROUP_AUTHORIZATION_FAILED,
            ("group denial", None if m is None else m.error()),
        )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        with closing(
            client({**watch, "bootstrap.servers": f"127.0.0.1:{sock.getsockname()[1]}"})
        ) as c:
            try:
                c.list_topics(timeout=2)
            except KafkaException as e:
                check(
                    e.args[0].code() in (KafkaError._TRANSPORT, KafkaError._TIMED_OUT),
                    "unexpected connection error",
                )
            else:
                raise RuntimeError("unexpected connectivity")
    print(
        "092 DESCRIBE-only readings matched CLI, ungranted group and unavailable endpoint rejected"
    )


def lag(root, home, addr, cfg, admin, *rest):
    create(admin, "orders", [[11, 12, 10], [12, 10, 11]])
    fill(cfg, "orders", 2, 1000)
    for name in ["lag-health.py", "lag-health.sh"]:
        shutil.copy(COURSE / name, root)
    cluster = admin.list_topics(timeout=5).cluster_id
    check(bool(cluster), "identity")
    parts = [TP("orders", p) for p in range(2)]
    watch = audit_client(root, addr, admin)
    scheduler = sched.scheduler()
    header = runpy.run_path(str(COURSE / "lag-health.py"))["HEADER"].split(",")

    def sample(positions, expected):
        # This fixture writer is separate from the read-only sample.
        with closing(client(cfg)) as setup:
            setup.commit(
                offsets=[TP("orders", p, n) for p, n in enumerate(positions)],
                asynchronous=False,
            )
        start = time.monotonic()
        with closing(client(watch)) as c:
            metadata = c.list_topics(timeout=4)
            check(
                metadata.cluster_id == cluster
                and set(metadata.topics["orders"].partitions) == {0, 1},
                "wrong resource",
            )
            saved = [t.offset for t in c.committed(parts, timeout=4)]
            bounds = [c.get_watermark_offsets(t, timeout=4) for t in parts]
            elapsed = int(time.monotonic() - start)
            check(
                saved == positions and bounds == [(0, 1000)] * 2 and elapsed < 5,
                "range or time",
            )
            path = root / "lag-review-cases.csv"
            with path.open("w", newline="") as out:
                w = csv.writer(out)
                w.writerow(header)
                for i in range(2):
                    w.writerow(
                        [
                            "live",
                            "lab-7",
                            0,
                            elapsed,
                            "report",
                            i,
                            saved[i],
                            bounds[i][1],
                            "orders-dashboard",
                            "orders",
                        ]
                    )
            r = subprocess.run(
                ["bash", root / "lag-health.sh", "live"],
                cwd=root,
                text=True,
                capture_output=True,
                timeout=8,
            )
            check(
                (r.returncode, r.stdout.strip()) == expected, (r.returncode, r.stdout)
            )
            check(
                [t.offset for t in c.committed(parts, timeout=4)] == positions,
                "read modified offsets",
            )
            print("091/092", r.returncode, r.stdout.strip(), "unchanged commits")

    for i, (positions, expected) in enumerate(
        [
            ([980, 995], (0, "OK p0=20 p1=5 max=20")),
            ([810, 990], (1, "REVIEW p0=190 p1=10 max=190")),
            ([900, 999], (1, "REVIEW p0=100 p1=1 max=100")),
            ([901, 999], (0, "OK p0=99 p1=1 max=99")),
        ]
    ):
        scheduler.enter(i * 2, 1, sample, (positions, expected))
    scheduler.run()
    negatives(root, home, addr, watch)


def history(root, home, addr, cfg, admin, *rest):
    name = "history"
    create(admin, name, [[11, 12, 10]] * 12)
    fill(cfg, name, 12, 1500)

    def trim(pairs):
        file = root / "cut.json"
        file.write_text(
            json.dumps(
                {
                    "version": 1,
                    "partitions": [
                        dict(topic=name, partition=p, offset=n) for p, n in pairs
                    ],
                }
            )
        )
        subprocess.run(
            [
                "bash",
                "bin/kafka-delete-records.sh",
                "--bootstrap-server",
                addr[11],
                "--command-config",
                root / "reviewer.properties",
                "--offset-json-file",
                file,
            ],
            cwd=home,
            timeout=60,
            check=True,
            stdout=subprocess.DEVNULL,
        )

    trim([(p, 900) for p in range(12)])
    case = runpy.run_path(str(COURSE / "release-recovery.py"))
    rev = case["rehearse"]()
    with closing(client(cfg, "replay")) as c:

        def decision():
            bounds = [
                c.get_watermark_offsets(TP(name, p), timeout=6) for p in range(12)
            ]
            # Only the replay boundaries come from this cluster.
            return case["decision"](
                rev,
                dict(
                    target=case["TARGET"],  # Synthetic release identity, like the GitOps evidence below.
                    revision=rev,
                    sync="Synced",
                    live_ms=172800000,
                    generation=11,
                    observed=11,
                    ready="True",
                    effective_ms=172800000,
                    probes=[True] * 3,
                    earliest={p: v[0] for p, v in enumerate(bounds)},
                    ends={p: v[1] for p, v in enumerate(bounds)},
                    sink=["order-1", "order-2", "order-3"],
                ),
            )

        check(decision() == "PASS sampled recovery", "initial bounds")
        c.assign([TP(name, p, 1000) for p in range(12)])
        seen = [(m.partition(), m.offset(), m.value()) for m in take(c, 6000)]
        check(
            set(seen)
            == {
                (p, n, f"{p}-{n}".encode())
                for p in range(12)
                for n in range(1000, 1500)
            },
            "replay",
        )
        trim([(4, 1250)])
        result = decision()
        check(result == "ESCALATE p4 [1000,1250)", result)
        print(
            "096 replayed 6000 IDs on 12 partitions, after controlled truncation",
            result,
        )


def failover(root, home, addr, cfg, admin, registered, start, stop, java):
    layout = [[10, 11, 12]] * 5
    create(admin, "spread", layout)
    strict = NewTopic(
        "strict", 5, replica_assignment=layout, config={"min.insync.replicas": "3"}
    )
    admin.create_topics([strict])["strict"].result(20)
    wait(lambda: healthy(admin, "strict", layout))
    cfg = {**cfg, "bootstrap.servers": addr[12]}
    p = Producer({**cfg, "enable.idempotence": True, "message.timeout.ms": 18000})

    def part():
        return admin.list_topics(timeout=6).topics["spread"].partitions[4]

    check(part().leader == 10, "original leader")
    check(send(p, "spread", "before", partition=4) == 0, "baseline")
    stop(10)
    wait(
        lambda: healthy(admin, "spread", layout, 10)
        and healthy(admin, "strict", layout, 10)
    )
    after = part().leader
    check(after in (11, 12), "election")
    check(send(p, "spread", "during", partition=4) == 1, "surviving writes")
    denied = Producer(
        {
            **cfg,
            "acks": "all",
            "enable.idempotence": False,
            "retries": 0,
            "message.timeout.ms": 10000,
        }
    )
    send(
        denied, "strict", "negative", partition=4, error=KafkaError.NOT_ENOUGH_REPLICAS
    )
    with closing(client(cfg, "recovered-reader")) as c:
        c.subscribe(
            ["spread"],
            on_assign=lambda consumer, partitions: consumer.assign(
                [TP(t.topic, t.partition, 0) for t in partitions]
            ),
        )

        check([m.value() for m in take(c, 2)] == [b"before", b"during"], "delivery")
        c.commit(offsets=[TP("spread", 4, 2)], asynchronous=False)
        check(c.committed([TP("spread", 4)], timeout=8)[0].offset == 2, "coordinator")
    import socket, ssl

    context = ssl.create_default_context(cafile=cfg["ssl.ca.location"])
    context.load_cert_chain(cfg["ssl.certificate.location"], cfg["ssl.key.location"])
    for host in ("127.0.0.1", "wrong.invalid"):
        with socket.create_connection(
            ("127.0.0.1", int(addr[after].split(":")[1])), timeout=6
        ) as sock:
            try:
                with context.wrap_socket(sock, server_hostname=host) as tls:
                    check(
                        host == "127.0.0.1" and tls.version() in ("TLSv1.2", "TLSv1.3"),
                        host,
                    )
            except ssl.SSLCertVerificationError as e:
                check(host == "wrong.invalid" and e.verify_code == 62, e.verify_code)
    print(
        "098 fresh group joined and new leader certificate matched loopback, incorrect name rejected"
    )
    start(10)
    wait(
        lambda: registered(5)
        and healthy(admin, "spread", layout)
        and healthy(admin, "strict", layout),
        seconds=150,  # Allow a cold broker restart and replica catch-up on slow lab hosts.
    )
    print(
        "097/098 TLS seed 12, p4 leader 10 ->",
        after,
        "min ISR 2 write passed, 3 rejected, read two IDs, commit 2, full ISR restored",
    )


def exercise(*args):
    lag(*args)
    history(*args)
    failover(*args)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        runpy.run_path(str(HERE.parent / "delivery/run.py"))["cluster"](
            Path(d), Path(sys.argv[1]).resolve(), exercise
        )
