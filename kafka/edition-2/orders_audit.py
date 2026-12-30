"""Offline or bounded live order reconciliation. Python 3.11+."""
import json
import sqlite3
import sys
import time
from pathlib import Path

TOPIC = "orders.accepted"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def decode(data):
    return json.loads(data, object_pairs_hook=unique)


def fields(row):
    require(type(row) is dict and set(row) == {
        "event_id", "order_id", "amount_cents", "currency"}, "unexpected fields")
    e, o, a = row["event_id"], row["order_id"], row["amount_cents"]
    require(all(type(x) is str and x for x in (e, o)), "invalid ID")
    require(type(a) is int and 0 <= a < 2**63 and row["currency"] == "USD",
            "invalid amount or currency")
    return e, o, a


def reconcile(source, records, db):
    expected = {}
    orders = set()
    for row in source:
        e, o, a = fields(row)
        require(e not in expected and o not in orders, "duplicate source ID")
        expected[e] = (o, a)
        orders.add(o)
    require(expected, "empty source")
    total = sum(a for o, a in expected.values())
    require(total < 2**63, "dashboard total exceeds integer range")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS applied(event TEXT PRIMARY KEY, oid TEXT UNIQUE, cents INTEGER);
        CREATE TABLE IF NOT EXISTS dashboard(id INTEGER PRIMARY KEY, n INTEGER, cents INTEGER);
        INSERT OR IGNORE INTO dashboard VALUES(1,0,0);
    """)
    published = set()
    deliveries = repeats = 0
    positioned = None
    next_offset = [0] * 12
    for record in records:
        require(type(record) is dict and set(record) in (
            {"key", "value"}, {"key", "value", "partition", "offset"}),
            "unexpected delivery fields")
        if positioned is None:
            positioned = "partition" in record
        require(positioned == ("partition" in record), "mixed position evidence")
        if positioned:
            require(type(record["partition"]) is int and 0 <= record["partition"] < 12
                    and type(record["offset"]) is int and record["offset"] >= 0,
                    "invalid delivery position")
            p = record["partition"]
            require(record["offset"] == next_offset[p], "unexpected delivery offset")
            next_offset[p] += 1
        e, o, a = fields(record["value"])
        require(record["key"] == o, "wrong Kafka key")
        require(expected.get(e) == (o, a), "unexpected event or changed payload")
        deliveries += 1
        published.add(e)
        with db:
            old = db.execute("SELECT oid,cents FROM applied WHERE event=?", (e,)).fetchone()
            if old:
                require(old == (o, a), "ledger conflict")
                repeats += 1
            else:
                db.execute("INSERT INTO applied VALUES(?,?,?)", (e, o, a))
                db.execute("UPDATE dashboard SET n=n+1,cents=cents+? WHERE id=1", (a,))
    require(published == set(expected), "missing published event")
    actual = {e: (o, a) for e, o, a in db.execute("SELECT * FROM applied")}
    require(actual == expected, "ledger mismatch")
    require(db.execute("SELECT * FROM dashboard").fetchall() == [(1, len(expected), total)],
            "dashboard mismatch")
    return dict(deliveries=deliveries, repeats=repeats, orders=len(expected), usd_cents=total)


def capture(server):
    # Fresh topic, plain nontransactional writes, no compaction or offset gaps.
    from confluent_kafka import Consumer, TopicPartition
    c = Consumer({"bootstrap.servers": server, "group.id": "orders-117-audit",
                  "enable.auto.commit": False, "auto.offset.reset": "error",
                  "allow.auto.create.topics": False})
    try:
        def bounds():
            parts = c.list_topics(TOPIC, timeout=10).topics[TOPIC].partitions
            require(set(parts) == set(range(12)), "partition count")
            return {p: c.get_watermark_offsets(TopicPartition(TOPIC, p), timeout=10)
                    for p in parts}
        limits = bounds()
        print(json.dumps(limits), file=sys.stderr)
        require(all(lo == 0 and hi >= 0 for lo, hi in limits.values()), "invalid range")
        next_offset = {p: 0 for p in limits}
        c.assign([TopicPartition(TOPIC, p, 0) for p in limits])
        deadline = time.monotonic() + 60
        while any(next_offset[p] < hi for p, (_, hi) in limits.items()):
            require(time.monotonic() < deadline, "capture timed out")
            msg = c.poll(1)
            if msg is None:
                continue
            require(not msg.error(), str(msg.error()))
            p = msg.partition()
            require(next_offset[p] == msg.offset() < limits[p][1], "gap or moving boundary")
            require(not msg.headers(), "unexpected headers")
            print(json.dumps(dict(partition=p, offset=msg.offset(),
                                  key=msg.key().decode("utf-8"),
                                  value=decode(msg.value().decode("utf-8")))))
            next_offset[p] += 1
        require(bounds() == limits, "topic moved during capture")
    finally:
        c.close()


def read(path):
    with Path(path).open(encoding="utf-8") as stream:
        for line in stream:
            yield decode(line)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "capture":
        capture(sys.argv[2])
    else:
        source, events, ledger = sys.argv[1:]
        db = sqlite3.connect(ledger)
        try:
            print(json.dumps(reconcile(read(source), read(events), db)))
        finally:
            db.close()
