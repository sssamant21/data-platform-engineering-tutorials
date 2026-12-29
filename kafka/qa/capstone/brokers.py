"""Bounded fault and replay exercise on the private delivery cluster."""

import runpy, sys, tempfile, time
from pathlib import Path
from contextlib import closing
from confluent_kafka import Producer, Consumer, TopicPartition, KafkaError

qa = Path(__file__).resolve().parents[1]
cases = runpy.run_path(str(qa / "delivery/cases.py"))
check, wait = cases["check"], cases["wait"]
take = runpy.run_path(str(qa / "admin/checks.py"))["take"]
risk = runpy.run_path(str(qa.parent / "edition-2/gcp-review.py"))["at_risk"]


def run(root, home, addr, cfg, admin, registered, start, stop, java):
    runpy.run_path(str(qa / "cloud/access.py"))["test"](root, home, addr, cfg, admin)
    observer = runpy.run_path(str(qa / "automation/check.py"))["audit_client"](
        root, addr, admin
    )
    acl = cases["AclBinding"](
        cases["ResourceType"].TOPIC,
        "orders",
        cases["ResourcePatternType"].LITERAL,
        "User:observer",
        "*",
        cases["AclOperation"].READ,
        cases["AclPermissionType"].ALLOW,
    )
    admin.create_acls([acl])[acl].result(15)
    time.sleep(1)
    with closing(
        Consumer(
            {**observer, "group.id": "orders-dashboard", "enable.auto.commit": False}
        )
    ) as c:
        c.assign([TopicPartition("orders", 0, 0)])
        check(take(c, 1)[0].value() == b"0", "direct read")
        c.unassign()
        c.subscribe(["orders"])
        msg = c.poll(20)
        check(
            msg is not None
            and msg.error()
            and msg.error().code() == KafkaError.GROUP_AUTHORIZATION_FAILED,
            "group",
        )
    print("111 direct assignment succeeded and group join failed without group READ")
    name = "orders.accepted"
    ids = [10, 11, 12]
    layout = [ids[i:] + ids[:i] for i in [0, 1, 2] * 4]
    cases["create"](admin, name, layout)

    def evaluate(down=None):
        wait(lambda: cases["healthy"](admin, name, layout, down))
        rows = admin.list_topics(timeout=6).topics[name].partitions
        zones = {
            p: frozenset("ABC"[i - 10] for i in row.isrs) for p, row in rows.items()
        }
        counts = [len(risk(zones, z)) for z in "ABC"]
        check(counts == ([12, 12, 0] if down else [0, 0, 0]), counts)
        print(
            "114 broker down",
            down,
            "partitions at risk under additional A/B/C loss",
            counts,
        )

    evaluate()
    p = Producer({**cfg, "enable.idempotence": True, "acks": "all"})
    errors = []

    def batch(begin, end):
        for i in range(begin, end):
            p.produce(
                name,
                str(i).ljust(1024),
                key=str(i),
                partition=i % 12,
                on_delivery=lambda e, m: errors.append(e) if e else None,
            )
        check(p.flush(30) == 0 and not errors, "write")

    def verify(c, n, start=0):
        seen = set()
        for m in take(c, n):
            k = int(m.key())
            seen.add(k)
            check(
                len(m.value()) == 1024
                and int(m.value()) == k == m.offset() * 12 + m.partition(),
                "payload",
            )

        check(seen == set(range(start, start + n)), "missing or duplicate IDs")

    def client(group):
        return Consumer(
            {
                **cfg,
                "group.id": group,
                "enable.auto.commit": False,
                "auto.offset.reset": "earliest",
            }
        )

    batch(0, 12000)
    stop(12)
    evaluate(12)
    batch(12000, 24000)
    start(12)
    wait(lambda: registered(5))
    evaluate()
    with closing(client("dashboard")) as c, closing(client("rebuild")) as replay:
        c.subscribe([name])
        replay.assign([TopicPartition(name, i, 0) for i in range(12)])
        verify(c, 24000)
        c.commit(asynchronous=False)
        batch(24000, 36000)
        verify(replay, 36000)
    with closing(client("dashboard")) as c:
        c.subscribe([name])
        verify(c, 12000, 24000)
        c.commit(asynchronous=False)
        check(
            [
                r.offset
                for r in c.committed(
                    [TopicPartition(name, i) for i in range(12)], timeout=10
                )
            ]
            == [3000] * 12,
            "restart",
        )
    print(
        "112/113/118/119 verified 36000 1 KiB values including 12000 outage writes, independent replay and group restart through 3000 per partition"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        runpy.run_path(str(qa / "delivery/run.py"))["cluster"](
            Path(d), Path(sys.argv[1]).resolve(), run
        )
