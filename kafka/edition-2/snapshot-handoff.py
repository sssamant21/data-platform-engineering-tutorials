"""SQLite snapshot demonstration. The journal is a teaching table, not a WAL decoder."""
import argparse
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory


def run(case):
    if case not in ("normal", "late", "replay"):
        raise ValueError("Unknown case")
    with TemporaryDirectory() as folder:
        path = Path(folder) / "orders.db"
        with closing(sqlite3.connect(path)) as writer, closing(sqlite3.connect(path)) as reader:
            if writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                raise RuntimeError("SQLite WAL mode required")
            writer.executescript("""
                CREATE TABLE orders(id INTEGER PRIMARY KEY, state TEXT NOT NULL);
                CREATE TABLE changes(seq INTEGER PRIMARY KEY AUTOINCREMENT,
                                     op TEXT, id INTEGER, state TEXT);
                CREATE TRIGGER ins AFTER INSERT ON orders BEGIN
                  INSERT INTO changes(op,id,state) VALUES('c',NEW.id,NEW.state);
                END;
                CREATE TRIGGER upd AFTER UPDATE ON orders BEGIN
                  INSERT INTO changes(op,id,state) VALUES('u',NEW.id,NEW.state);
                END;
                CREATE TRIGGER del AFTER DELETE ON orders BEGIN
                  INSERT INTO changes(op,id,state) VALUES('d',OLD.id,NULL);
                END;
                INSERT INTO orders VALUES(42,'NEW'),(43,'NEW');
            """)
            high = "SELECT max(seq) FROM changes"
            reader.execute("BEGIN")
            boundary = reader.execute(high).fetchone()[0]  # pins the read view
            with writer:
                writer.execute("UPDATE orders SET state='PAID' WHERE id=42")
                writer.execute("INSERT INTO orders VALUES(44,'NEW')")
            writer.execute("UPDATE orders SET state='VOID' WHERE id=42")
            writer.rollback()
            snapshot = reader.execute("SELECT id,state FROM orders ORDER BY id").fetchall()
            reader.commit()
            start = reader.execute(high).fetchone()[0] if case == "late" else boundary
            with writer:
                writer.execute("DELETE FROM orders WHERE id=43")
            events = reader.execute(
                "SELECT seq,op,id,state FROM changes WHERE seq>? ORDER BY seq", (start,)
            ).fetchall()
            truth = dict(reader.execute("SELECT id,state FROM orders"))
    if case == "replay":
        events = events[:1] + events
    view = dict(snapshot)
    repeated, seen = [], set()
    for seq, op, key, state in events:
        if seq in seen:
            repeated.append(seq)
        seen.add(seq)
        if op == "d":
            view.pop(key, None)
        else:
            view[key] = state
    return boundary, start, snapshot, events, repeated, view, truth


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=["normal", "late", "replay"], default="normal")
    boundary, start, snapshot, events, repeated, view, truth = run(parser.parse_args().case)
    print(f"boundary={boundary} stream_after={start}")
    for key, state in snapshot:
        print("snapshot r", key, state)
    for seq, op, key, state in events:
        print("stream", seq, op, key, state)
    print("repeated sequences:", repeated)
    print("view:", view)
    print("source:", truth)
    print("state matches:", view == truth)
