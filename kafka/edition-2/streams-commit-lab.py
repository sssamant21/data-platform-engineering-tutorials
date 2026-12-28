"""Offline model only. SQLite represents committed Kafka data, not a Streams runtime."""
import argparse
import sqlite3
from contextlib import closing

EVENTS = (("e1", "Ada", 1000), ("e2", "Bo", 500), ("e3", "Ada", 700))
CASES = ("clean", "before", "after", "protected", "duplicate")


def restore(db):
    state = {}
    for key, total in db.execute("SELECT customer,total FROM changes ORDER BY seq"):
        state[key] = total
    return state


def simulate(events, crash_at=None, phase="before", protected=False):
    if phase not in ("before", "after"):
        raise ValueError("Choose before or after commit")
    if crash_at is not None and (type(crash_at) is not int or not 0 <= crash_at < len(events)):
        raise ValueError("Crash offset outside the input")
    if type(protected) is not bool:
        raise ValueError("Supply an explicit protection flag")
    delivered = {}
    effects, attempts = [], []
    resume = None
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE changes(seq INTEGER PRIMARY KEY, customer TEXT, total INTEGER);
            CREATE TABLE output(pos INTEGER, customer TEXT, total INTEGER);
            CREATE TABLE progress(next_pos INTEGER);
            INSERT INTO progress VALUES(0);
        """)
        state = {}
        while True:
            pos = db.execute("SELECT next_pos FROM progress").fetchone()[0]
            if pos == len(events):
                break
            event, key, cents = events[pos]
            attempts.append(pos)
            state[key] = state.get(key, 0) + cents
            db.execute("BEGIN")
            db.execute("INSERT INTO changes(customer,total) VALUES(?,?)", (key, state[key]))
            db.execute("INSERT INTO output VALUES(?,?,?)", (pos, key, state[key]))
            db.execute("UPDATE progress SET next_pos=?", (pos + 1,))
            # This simulated external service is outside the SQLite transaction.
            if protected and event in delivered and delivered[event] != (key, cents):
                raise ValueError("Conflicting notification content")
            if not protected or event not in delivered:
                delivered[event] = (key, cents)
                effects.append(event)
            crash = pos == crash_at and resume is None
            if crash and phase == "before":
                db.rollback()
            else:
                db.commit()
            if crash:
                state = restore(db)
                resume = (db.execute("SELECT next_pos FROM progress").fetchone()[0], state.copy())
        output = db.execute("SELECT * FROM output ORDER BY rowid").fetchall()
        return resume, attempts, output, restore(db), effects


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, default="before")
    case = parser.parse_args().case
    records = EVENTS + (EVENTS[-1],) if case == "duplicate" else EVENTS
    failure = 2 if case in ("before", "after", "protected") else None
    result = simulate(records, failure, "after" if case == "after" else "before", case == "protected")
    for label, value in zip(("restart", "attempts", "committed", "restored", "effects"), result):
        print(label, value)
