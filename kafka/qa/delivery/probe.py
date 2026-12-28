"""Fresh client process. Only runner-generated credentials are passed over stdin."""
import json
import sys
from confluent_kafka import Consumer, Producer, KafkaError, KafkaException

cfg, action, topic, group, expected = json.load(sys.stdin)
if action == "login":
    errors = []
    p = Producer({**cfg, "error_cb": lambda e: errors.append(e.code())})
    try:
        p.list_topics(timeout=4)
    except KafkaException:
        p.poll(.5)
        if KafkaError._AUTHENTICATION in errors:
            sys.exit(0)
    raise RuntimeError("missing explicit authentication rejection")
if action == "write":
    replies = []
    p = Producer({**cfg, "enable.idempotence": True, "message.timeout.ms": 10000})
    p.produce(topic, "forbidden-probe", on_delivery=lambda e, m: replies.append(e.code() if e else None))
    if p.flush(13) or replies != [KafkaError.TOPIC_AUTHORIZATION_FAILED]:
        raise RuntimeError(("writer denial", replies))
else:
    c = Consumer({**cfg, "group.id": group, "auto.offset.reset": "earliest", "enable.auto.commit": False})
    try:
        c.subscribe([topic])
        m = c.poll(18)
        if m is None:
            raise RuntimeError("empty poll")
        if action == "read":
            if m.error() or m.value().decode() != expected:
                raise RuntimeError(("reader", m.error()))
        else:
            code = KafkaError.GROUP_AUTHORIZATION_FAILED if action == "group" else KafkaError.TOPIC_AUTHORIZATION_FAILED
            if not m.error() or m.error().code() != code:
                raise RuntimeError(("reader denial", m.error()))
    finally:
        c.close()
