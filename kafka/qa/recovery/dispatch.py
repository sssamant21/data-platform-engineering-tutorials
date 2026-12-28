"""072. Run the dispatch grant comparison on the delivery lab's TLS cluster."""

from contextlib import closing
from pathlib import Path
import runpy, secrets, sys, tempfile, time
from confluent_kafka import Consumer, Producer, TopicPartition as TP, KafkaError
from confluent_kafka.admin import (
    UserScramCredentialUpsertion,
    ScramCredentialInfo,
    ScramMechanism,
    ResourceType,
    ResourcePatternType,
    AclBinding,
    AclBindingFilter,
    AclOperation,
    AclPermissionType,
)

delivery = Path(__file__).resolve().parent.parent / "delivery"
fixtures = runpy.run_path(str(delivery / "cases.py"))
check, wait = fixtures["check"], fixtures["wait"]


def incident(root, home, addr, cfg, admin, *unused):
    topic, group = "shipments", "dispatch-eu"
    fixtures["create"](admin, topic, [[11, 12, 10], [12, 10, 11]])
    secret = secrets.token_hex(24)
    user = UserScramCredentialUpsertion(
        "dispatch",
        ScramCredentialInfo(ScramMechanism.SCRAM_SHA_512, 8192),
        secret.encode(),
    )
    admin.alter_user_scram_credentials([user])["dispatch"].result(20)

    def grant(kind, name, cls=AclBinding):
        return cls(
            kind,
            name,
            ResourcePatternType.LITERAL,
            "User:dispatch",
            "*",
            AclOperation.READ,
            AclPermissionType.ALLOW,
        )

    rule = grant(ResourceType.GROUP, group)
    for future in admin.create_acls([rule, grant(ResourceType.TOPIC, topic)]).values():
        future.result(15)
    p = Producer({**cfg, "acks": "all"})
    for part, n in enumerate([1180, 2120]):
        for i in range(n):
            p.produce(topic, f"{part}-{i}", partition=part)
    check(not p.flush(20), "seed")
    parts = [TP(topic, 0), TP(topic, 1)]
    client = {
        "bootstrap.servers": addr[21],
        "security.protocol": "SASL_SSL",
        "ssl.ca.location": str(root / "server.pem"),
        "sasl.mechanism": "SCRAM-SHA-512",
        "sasl.username": "dispatch",
        "sasl.password": secret,
        "enable.auto.commit": False,
        "auto.offset.reset": "error",
        "group.id": group,
        "log_level": 0,
    }
    with closing(
        Consumer({**cfg, "group.id": group, "enable.auto.commit": False})
    ) as c:
        c.commit(offsets=[TP(topic, 0, 1000), TP(topic, 1, 2000)], asynchronous=False)
        check(
            [c.get_watermark_offsets(tp, timeout=10)[1] for tp in parts]
            == [1180, 2120],
            "bounds",
        )

    def probe(allowed):
        time.sleep(2)
        with closing(Consumer(client)) as c:
            c.subscribe(
                [topic],
                on_assign=lambda consumer, assigned: (
                    consumer.assign(assigned),
                    consumer.pause(assigned),
                ),
            )

            def result():
                m = c.poll(0.5)
                if m is not None:
                    check(
                        not allowed
                        and m.error()
                        and m.error().code() == KafkaError.GROUP_AUTHORIZATION_FAILED,
                        "unexpected poll",
                    )
                    return True
                return allowed and len(c.assignment()) == 2

            wait(result, 25)

    probe(True)
    removal = grant(ResourceType.GROUP, group, AclBindingFilter)
    check(len(admin.delete_acls([removal])[removal].result(15)) == 1, "removed grants")
    probe(False)
    admin.create_acls([rule])[rule].result(15)
    probe(True)
    print(
        "072 same SCRAM client over TLS, joined paused, group denial, joined paused after one literal grant restored"
    )
    with closing(Consumer(client)) as a, closing(Consumer(client)) as b:
        check(
            [t.offset for t in a.committed(parts, timeout=10)] == [1000, 2000],
            "positions",
        )
        for c in [a, b]:
            c.subscribe([topic])
        seen = set()

        def consume():
            for c in [a, b]:
                for m in c.consume(200, timeout=0.25):
                    check(
                        not m.error()
                        and m.value().decode() == f"{m.partition()}-{m.offset()}",
                        "unexpected record",
                    )
                    seen.add(m.value())
            return len(seen) == 300 and len(a.assignment()) == len(b.assignment()) == 1

        wait(consume, 45)
        check(
            seen
            == {
                f"{part}-{n}".encode()
                for part, start, end in [(0, 1000, 1180), (1, 2000, 2120)]
                for n in range(start, end)
            },
            "range",
        )
        for c in (a, b):
            c.commit(
                offsets=[
                    TP(topic, t.partition, [1180, 2120][t.partition])
                    for t in c.assignment()
                ],
                asynchronous=False,
            )
        check(
            [t.offset for t in a.committed(parts, timeout=10)] == [1180, 2120],
            "recovery",
        )
        print(
            "072 retained 1000/1180 and 2000/2120, two assigned members read all 300 distinct pending IDs"
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        runpy.run_path(str(delivery / "run.py"))["cluster"](
            Path(d), Path(sys.argv[1]).resolve(), incident
        )
