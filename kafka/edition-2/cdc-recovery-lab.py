"""Disposable SQLite CDC rehearsal. No Kafka, network or persistent files."""
import argparse
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

CASES = ("stalled", "recover", "replay", "gap", "miss-delete", "rollback")
SEED = [(41, "NEW"), (42, "NEW")]
SETUP = """
CREATE TABLE orders(id INTEGER PRIMARY KEY, state TEXT NOT NULL);
CREATE TABLE journal(seq INTEGER PRIMARY KEY, op TEXT, id INTEGER, state TEXT);
CREATE TRIGGER ins AFTER INSERT ON orders BEGIN
  INSERT INTO journal(op,id,state) VALUES('c',NEW.id,NEW.state);
END;
CREATE TRIGGER upd AFTER UPDATE ON orders BEGIN
  INSERT INTO journal(op,id,state) VALUES('u',NEW.id,NEW.state);
END;
CREATE TRIGGER del AFTER DELETE ON orders BEGIN
  INSERT INTO journal(op,id,state) VALUES('d',OLD.id,NULL);
END;
"""
TARGET = """
CREATE TABLE orders(id INTEGER PRIMARY KEY, state TEXT NOT NULL);
CREATE TABLE receipts(seq INTEGER PRIMARY KEY, op TEXT, id INTEGER, state TEXT);
"""


def rows(db):
    return db.execute("SELECT id,state FROM orders ORDER BY id").fetchall()


def apply(db, event, interrupt=False):
    if not isinstance(event, (list, tuple)) or len(event) != 4:
        raise ValueError("Expected sequence, operation, order ID and state")
    event = tuple(event)
    seq, op, key, state = event
    if any(type(n) is not int or not 0 < n < 2**63 for n in (seq, key)):
        raise ValueError("Expected positive journal and order IDs")
    if op == "d":
        if state is not None:
            raise ValueError("The exercise encodes a delete with no resulting state")
    elif op not in ("c", "u") or not isinstance(state, str) or not state.strip():
        raise ValueError("Expected a create or update with a nonblank state")
    with db:
        old = db.execute("SELECT * FROM receipts WHERE seq=?", (seq,)).fetchone()
        if old is not None:
            if old != event:
                raise ValueError("Conflicting event identity")
            return "duplicate"
        if op == "c":
            db.execute("INSERT INTO orders VALUES(?,?)", (key, state))
        elif op == "u":
            if db.execute("UPDATE orders SET state=? WHERE id=?", (state, key)).rowcount != 1:
                raise ValueError("Missing update target")
        elif op == "d":
            if db.execute("DELETE FROM orders WHERE id=?", (key,)).rowcount != 1:
                raise ValueError("Missing delete target")
        else:
            raise ValueError("Unsupported operation")
        if interrupt:
            raise InterruptedError("Simulated failure before receipt")
        db.execute("INSERT INTO receipts VALUES(?,?,?,?)", event)
    return "applied"


def run(case):
    if case not in CASES:
        raise ValueError("Unknown case")
    with TemporaryDirectory() as folder:
        src, dst = (Path(folder) / name for name in ("source.db", "sink.db"))
        with closing(sqlite3.connect(src)) as source, closing(sqlite3.connect(dst)) as sink:
            source.executescript(SETUP)
            sink.executescript(TARGET)
            with source:
                source.executemany("INSERT INTO orders VALUES(?,?)", SEED)
            with sink:
                sink.executemany("INSERT INTO orders VALUES(?,?)", SEED)
            cursor = source.execute("SELECT max(seq) FROM journal").fetchone()[0]
            with source:
                source.execute("INSERT INTO orders VALUES(43,'NEW')")
                source.execute("UPDATE orders SET state='PAID' WHERE id=41")
                source.execute("DELETE FROM orders WHERE id=42")
                source.execute("UPDATE orders SET state='SHIPPED' WHERE id=41")
            expected = source.execute(
                "SELECT * FROM journal WHERE seq>? ORDER BY seq", (cursor,)
            ).fetchall()
            truth = rows(source)
            if case == "replay":
                apply(sink, expected[0])  # committed, but the reader still has cursor 2
            if case == "rollback":
                try:
                    apply(sink, expected[0], interrupt=True)
                except InterruptedError:
                    if rows(sink) != SEED or sink.execute("SELECT * FROM receipts").fetchall():
                        raise RuntimeError("Incomplete rollback")

        with closing(sqlite3.connect(dst)) as sink:
            skip = {"gap": 4, "miss-delete": 5}.get(case)
            repeats = []
            if case != "stalled":
                for event in expected:
                    if event[0] != skip and apply(sink, event) == "duplicate":
                        repeats.append(event[0])
            receipts = sink.execute("SELECT * FROM receipts ORDER BY seq").fetchall()
            missing = sorted({e[0] for e in expected} - {e[0] for e in receipts})
            return truth, rows(sink), missing, repeats, receipts == expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES)
    chosen = parser.parse_args().case
    for case in ([chosen] if chosen else CASES):
        source, target, missing, repeats, history = run(case)
        verdict = "REVIEW" if source == target and history else "HOLD"
        print(f"{case} | rows={source == target} history={history} "
              f"missing={missing} repeats={repeats} {verdict}")
        if chosen:
            print("source", source)
            print("target", target)
