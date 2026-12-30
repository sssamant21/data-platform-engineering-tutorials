"""Chapter 030. Local payment replay with synthetic inputs and a simulated group."""
import argparse
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

# Offset, operation ID, USD cents. Offset 42 repeats the first business request.
INPUTS = ((40, "pay-A", 1200), (41, "pay-B", 2500),
          (42, "pay-A", 1200), (43, "pay-C", 800))
EXPECTED = {"pay-A": 1200, "pay-B": 2500, "pay-C": 800}


def post(db, key, amount):
    with db:
        cursor = db.execute(
            "INSERT INTO ledger VALUES (?, ?) ON CONFLICT(id) DO NOTHING",
            (key, amount),
        )
        saved = db.execute("SELECT cents FROM ledger WHERE id=?", (key,)).fetchone()[0]
        if saved != amount:
            raise ValueError(f"{key} has {saved} cents, received {amount}")
        return cursor.rowcount == 1


def position(db):
    rows = db.execute("SELECT next_offset FROM checkpoint").fetchall()
    if len(rows) != 1:
        raise ValueError("expected one checkpoint")
    start = rows[0][0]
    if type(start) is not int or not INPUTS[0][0] <= start <= INPUTS[-1][0] + 1:
        raise ValueError("checkpoint outside the fixture")
    return start


def worker(db, stop, conflict):
    # This small fixture retains the entire input and uses a single sequential writer.
    try:
        start = position(db)
        ledger = dict(db.execute("SELECT id, cents FROM ledger"))
    except ValueError as error:
        print(f"HOLD | {error}")
        return 2
    # Only the current operation can be durable ahead of this sequential checkpoint.
    allowed = {key for offset, key, _ in INPUTS if offset <= start}
    if any(key not in allowed or EXPECTED.get(key) != cents for key, cents in ledger.items()):
        print("HOLD | ledger outside the expected recovery window or amount mismatch")
        return 2
    for offset, key, amount in INPUTS:
        if conflict and offset == 42:
            amount = 1500
        if offset < start:
            if ledger.get(key) != amount:
                print(f"HOLD | checkpoint skips unresolved input at {offset}")
                return 2
            continue
        try:
            inserted = post(db, key, amount)
        except ValueError as error:
            print(f"{offset} HOLD | {error}")
            return 2
        print(offset, key, "posted" if inserted else "matched")
        if offset == stop:
            return 75  # Controlled exit after the ledger commit, before the checkpoint.
        with db:
            db.execute("UPDATE checkpoint SET next_offset=?", (offset + 1,))
    return 0


def inspect(db, label):
    rows = dict(db.execute("SELECT id, cents FROM ledger ORDER BY id"))
    print(f"{label} | next={position(db)} | {rows} | cents={sum(rows.values())}")
    return rows


def run(stop, conflict):
    with TemporaryDirectory() as directory:
        path = Path(directory) / "lab.db"
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE ledger(id TEXT PRIMARY KEY, cents INTEGER NOT NULL);
                CREATE TABLE checkpoint(next_offset INTEGER NOT NULL);
                INSERT INTO checkpoint VALUES (40);
            """)
        def launch(at):
            code = ("import runpy, sys; ns = runpy.run_path(sys.argv.pop(1)); "
                    "raise SystemExit(ns['main_worker']())")
            proc = subprocess.run(
                [sys.executable, "-c", code, str(Path(__file__).resolve()), str(path), str(at), str(int(conflict))],
                cwd=Path(__file__).resolve().parent, capture_output=True, text=True)
            print(proc.stdout, end="")
            if proc.returncode not in (0, 2, 75):
                raise RuntimeError(proc.stderr or "unexpected worker exit")
            return proc.returncode

        status = launch(stop)
        with closing(sqlite3.connect(path)) as db:
            if status == 75:
                stopped = inspect(db, "stopped")
                expected_stop = {key: amount for offset, key, amount in INPUTS if offset <= stop}
                if position(db) != stop or stopped != expected_stop:
                    raise RuntimeError("incorrect state at simulated stop")
                status = launch(-1)
            elif not (conflict and stop >= 42 and status == 2):
                raise RuntimeError("expected a controlled stop before restart")
            rows = inspect(db, "restart" if status == 0 else "held")
            if conflict:
                if status != 2 or position(db) != 42 or rows != {"pay-A": 1200, "pay-B": 2500}:
                    raise RuntimeError("conflict did not preserve the expected ledger and checkpoint")
                return 2
            if status != 0:
                raise RuntimeError("unexpected restart failure")
            if rows != EXPECTED or position(db) != 44:
                raise RuntimeError("reconciliation failed")
            # Independent repeat of all inputs. Never reset the group checkpoint.
            for _, key, amount in INPUTS:
                if post(db, key, amount):
                    raise RuntimeError("unexpected additional posting")
            if inspect(db, "repeat") != rows or position(db) != 44:
                raise RuntimeError("repeat changed state")
            return 0


def main_worker():
    with closing(sqlite3.connect(sys.argv[1])) as db:
        return worker(db, int(sys.argv[2]), bool(int(sys.argv[3])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stop", type=int, choices=range(40, 44), default=41)
    parser.add_argument("--conflict", action="store_true")
    options = parser.parse_args()
    sys.exit(run(options.stop, options.conflict))
