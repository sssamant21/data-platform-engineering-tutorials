"""Chapter 027. Synthetic Kafka offsets, real temporary SQLite receipts."""
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

POLL = ((40, "p40"), (41, "p41"), (42, "p42"))


def apply(db, event):
    with db:
        result = db.execute(
            "INSERT INTO receipts(event_id) VALUES (?) ON CONFLICT(event_id) DO NOTHING",
            (event,),
        )
        return result.rowcount == 1


def trial(done, committed):
    """Close after 'done' durable receipts and restart from a supplied group offset."""
    if (type(done) is not int or type(committed) is not int
            or done not in range(4) or committed not in range(40, 44)):
        raise ValueError("expected 0..3 completed receipts and offset 40..43")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "receipts.db"
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE receipts(event_id TEXT PRIMARY KEY)")
            for _, event in POLL[:done]:
                apply(db, event)

        repeated = []
        with closing(sqlite3.connect(path)) as db:
            for offset, event in POLL:
                if offset >= committed and not apply(db, event):
                    repeated.append(offset)
            saved = {row[0] for row in db.execute("SELECT event_id FROM receipts")}
        missing = [offset for offset, event in POLL if event not in saved]
        return repeated, missing, len(saved)


if __name__ == "__main__":
    for done, committed in [(0, 40), (2, 40), (2, 43), (2, 42), (3, 40), (3, 43)]:
        repeated, missing, count = trial(done, committed)
        print(f"done={done} commit={committed} | repeated={repeated} "
              f"| missing={missing} | rows={count}")
