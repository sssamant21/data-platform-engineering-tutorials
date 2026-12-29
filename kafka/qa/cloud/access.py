"""Local authorization and concurrent consumers. Never connects to Azure."""

from contextlib import closing
from pathlib import Path
import runpy, secrets, sys, tempfile
from confluent_kafka import Consumer, Producer, KafkaError, TopicPartition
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

qa = Path(__file__).resolve().parents[1]
fixture = runpy.run_path(str(qa / "delivery/cases.py"))
check = fixture["check"]
take = runpy.run_path(str(qa / "admin/checks.py"))["take"]


def test(root, home, addr, cfg, admin, *args):
    topic = "orders"
    fixture["create"](admin, topic, [[11, 12, 10]])
    writer = Producer({**cfg, "acks": "all"})

    def publish(start):
        errors = []
        for i in range(start, start + 1000):
            writer.produce(
                topic,
                str(i),
                partition=0,
                on_delivery=lambda e, m: errors.append(e) if e else None,
            )
        check(not writer.flush(20) and not errors, "publish")

    publish(0)
    user = "dashboard"
    for kind, name in [
        (ResourceType.TOPIC, topic),
        (ResourceType.GROUP, "orders-dashboard"),
    ]:
        acl = AclBinding(
            kind,
            name,
            ResourcePatternType.LITERAL,
            "User:" + user,
            "*",
            AclOperation.READ,
            AclPermissionType.ALLOW,
        )
        admin.create_acls([acl])[acl].result(15)
    for generation in (1, 2):
        password = secrets.token_hex(24)
        update = UserScramCredentialUpsertion(
            user,
            ScramCredentialInfo(ScramMechanism.SCRAM_SHA_512, 8192),
            password.encode(),
        )
        admin.alter_user_scram_credentials([update])[user].result(20)
        client = {
            "bootstrap.servers": addr[21],
            "security.protocol": "SASL_SSL",
            "ssl.ca.location": str(root / "server.pem"),
            "sasl.mechanism": "SCRAM-SHA-512",
            "sasl.username": user,
            "sasl.password": password,
            "log_level": 0,
        }
        with closing(
            Consumer(
                {
                    **client,
                    "group.id": "orders-dashboard",
                    "auto.offset.reset": "earliest",
                    "enable.auto.commit": False,
                }
            )
        ) as live:
            live.subscribe([topic])
            check(take(live, 1)[0].value() == b"0", "read")
            fixture["send"](
                Producer({**client, "message.timeout.ms": 12000}),
                topic,
                "blocked",
                error=KafkaError.TOPIC_AUTHORIZATION_FAILED,
            )
            print(
                "105 TLS/SCRAM generation",
                generation,
                "allowed read and explicit write denial",
            )
            if generation == 2:
                with closing(
                    Consumer({**cfg, "group.id": "replay", "enable.auto.commit": False})
                ) as replay:
                    replay.assign([TopicPartition(topic, 0, 0)])

                    def verify(c, start, end):
                        check(
                            [(r.offset(), int(r.value())) for r in take(c, end - start)]
                            == [(i, i) for i in range(start, end)],
                            "sequence",
                        )

                    verify(live, 1, 1000)
                    verify(replay, 0, 250)
                    publish(1000)
                    verify(live, 1000, 2000)
                    verify(replay, 250, 2000)
                    print(
                        "107/108 replay at 250 during second batch, live and replay verified IDs 0 through 1999"
                    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        runpy.run_path(str(qa / "delivery/run.py"))["cluster"](
            Path(d), Path(sys.argv[1]).resolve(), test
        )
