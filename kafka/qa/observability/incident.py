"""Reconcile synthetic IDs at each slot independently of the alert state."""
from collections import deque
from contextlib import closing
import csv
from pathlib import Path
import runpy
import sqlite3

COURSE = Path(__file__).resolve().parents[2] / "edition-2"


def check(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def run():
    with (COURSE / "delay-slots.csv").open() as f:
        slots = list(csv.DictReader(f))
    replay = runpy.run_path(str(COURSE / "delay-review.py"))["replay"]
    timeline = replay(slots)
    pending = deque()
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE due(id INTEGER PRIMARY KEY, missed INTEGER, version INTEGER);
            CREATE TABLE visible(id INTEGER PRIMARY KEY, version INTEGER);
        """)
        for i, (row, (clock, state, outstanding, _)) in enumerate(zip(slots, timeline)):
            first = i*500
            late = int(row["late"])
            with db:
                db.executemany("INSERT INTO due VALUES (?, ?, 1)",
                               ((first+n, n < late) for n in range(500)))
                db.executemany("INSERT INTO visible VALUES (?, 1)",
                               ((first+n,) for n in range(late,500)))
                db.executemany("INSERT INTO visible VALUES (?, 1)",
                               ((pending.popleft(),) for _ in range(int(row["repaired"]))))
            pending.extend(range(first,first+late))
            missing = db.execute("SELECT id FROM due WHERE (id,version) NOT IN "
                                 "(SELECT id,version FROM visible) ORDER BY id").fetchall()
            check([n for n, in missing]==list(pending) and len(pending)==outstanding,clock)
            if i in (8,19,23,33):
                print("060",clock,state,outstanding)
        check(db.execute("SELECT count(*), sum(missed) FROM due").fetchone()==(17000,1000),"due")
        check(db.execute("SELECT count(*) FROM visible").fetchone()==(17000,),"visible")
        check(next(t for t,s,_,_ in timeline if s=="FIRING")=="09:04:30","page")
        check(timeline[19][1:3]==("OPEN",250) and timeline[23][1:3]==("WATCH",0)
              and timeline[33][1]=="REVIEW","closure gates")
        # A stale version leaves the row count unchanged.
        db.execute("UPDATE visible SET version=0 WHERE id=1")
        check(db.execute("SELECT id,version FROM due EXCEPT SELECT * FROM visible").fetchall()==[(1,1)],
              "version mismatch")
        print("060 17000 IDs reconciled, 1000 deadline misses retained, wrong-version control detected")


if __name__ == "__main__":
    run()
