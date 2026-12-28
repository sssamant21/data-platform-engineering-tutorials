"""Two in-memory SQLite databases and a simulated one-partition Kafka log."""
import argparse
import json
import sqlite3
from contextlib import closing

FIELDS = ("event_id", "order_id", "revision", "amount_cents")
ROW = ("evt-42-1", "ord-42", 1, 2599)
DDL = """(event_id TEXT PRIMARY KEY NOT NULL, order_id TEXT NOT NULL,
          revision INTEGER NOT NULL, amount_cents INTEGER NOT NULL)"""


def decode(key, payload):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("Duplicate JSON field")
        return obj

    if type(payload) is not bytes:
        raise ValueError("Expected UTF-8 bytes")
    value = json.loads(payload.decode("utf-8"), object_pairs_hook=unique)
    if type(value) is not dict or set(value) != set(FIELDS):
        raise ValueError("Unexpected fields")
    event, order, rev, cents = (value[f] for f in FIELDS)
    if any(type(x) is not str or not x.strip() for x in (event, order)) or order != key:
        raise ValueError("Check identity and order key")
    if any(type(x) is not int or not 0 <= x < 2**63 for x in (rev, cents)) or rev == 0:
        raise ValueError("Check revision and amount")
    return event, order, rev, cents


def apply(db, key, payload):
    row = decode(key, payload)
    with db:
        old = db.execute("SELECT * FROM receipts WHERE event_id=?", (row[0],)).fetchone()
        if old is None:
            db.execute("INSERT INTO receipts VALUES (?,?,?,?)", row)
            return "insert"
        if old != row:
            raise ValueError("Same event ID with different content")
        return "replay"


def run(case):
    if case not in ("normal", "source", "sink", "both"):
        raise ValueError("Unknown case")
    with closing(sqlite3.connect(":memory:")) as source, closing(sqlite3.connect(":memory:")) as sink:
        source.execute("CREATE TABLE orders " + DDL)
        sink.execute("CREATE TABLE receipts " + DDL)
        with source:
            source.execute("INSERT INTO orders VALUES (?,?,?,?)", ROW)
        log = []
        cursor = 0
        while cursor < 1:
            seq, *row = source.execute(
                "SELECT rowid, * FROM orders WHERE rowid > ? ORDER BY rowid LIMIT 1",
                (cursor,)
            ).fetchone()
            payload = json.dumps(dict(zip(FIELDS, row))).encode("utf-8")
            log.append((row[1], payload))
            if case in ("source", "both") and len(log) == 1:
                continue  # restart after publication, before saving cursor
            cursor = seq
        position = 0
        attempts = []
        while position < len(log):
            result = apply(sink, *log[position])
            attempts.append((position, result))
            if case in ("sink", "both") and len(attempts) == 1:
                continue  # restart after database commit, before group commit
            position += 1
        rows = sink.execute("SELECT * FROM receipts").fetchall()
        if rows != [ROW]:
            raise RuntimeError("Destination differs from source")
        return cursor, len(log), attempts, position, rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=["normal", "source", "sink", "both"], default="normal")
    cursor, size, attempts, position, rows = run(parser.parse_args().case)
    print(f"source cursor={cursor} records={size}")
    for offset, result in attempts:
        print(f"offset={offset} {result}")
    print(f"next offset={position} rows={len(rows)} amount_cents={rows[0][3]}")
