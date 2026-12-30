"""Offline checks for Chapters 021–030. Run only on trusted local worksheets."""
import contextlib
import io
import itertools
import sqlite3
import re
import runpy
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
NAMES = ("retention-worksheet", "customer-replay", "tiered-reads", "offset-audit",
         "producer-batches", "retry-traces", "consumer-restart", "group-handoff",
         "transaction-boundary", "payment-replay")


def cases():
    """Check the displayed results, excluding the live Kafka CLI exercise."""
    def run(n, *args, status=0):
        result = subprocess.run([sys.executable, NAMES[n-21] + ".py", *args],
                                cwd=ROOT, capture_output=True, text=True, timeout=30)
        assert result.returncode == status, (n, args, result)
        return result.stdout

    def expected(n):
        path, = ROOT.glob(f"{n:03}-*.md")
        return re.findall(r"^```text\n(.*?)^```", path.read_text(encoding="utf8"), re.M | re.S)

    for n in (21, 22, 25, 26, 27, 29):
        assert [run(n)] == expected(n), n
    assert [run(23, "99", "167", "300", "480", "500", "501") + "\n" +
            run(23, "167", "480", "--fault", "metadata") + "\n" +
            run(23, "167", "480", "--fault", "storage")] == expected(23)
    assert ["".join(run(24, "100", "340", *pair.split()) for pair in
                    ("167 170", "170 167", "170 170", "90 170"))] == expected(24)
    assert len(run(25, "--slots", "2").splitlines()) == 5
    assert len(run(25, "--linger", "10").splitlines()) == 3
    assert "pay-42, pay-42" in run(26, "--resubmit")
    assert "B,A possible" in run(26, "--mode", "off")
    assert "A,B if both succeed" in run(26, "--mode", "off", "--inflight", "1")
    assert "B,A possible" in run(26, "--acks", "1")
    assert "B,A possible" in run(26, "--mode", "off", "--inflight", "6")
    assert run(26, "--acks=-1") == expected(26)[0]
    run(26, "--mode", "on", "--acks", "1", status=2)
    run(26, "--inflight", "6", status=2)
    assert [run(28, "confirmed") + run(28, "lost") +
            run(28, "confirmed", "--done", "40", "42") + run(28, "unknown")] == expected(28)
    assert [run(30), run(30, "--conflict", status=2)] == expected(30)
    for stop in range(40, 44):
        normal = run(30, "--stop", str(stop))
        assert f"stopped | next={stop} |" in normal and normal.endswith(expected(30)[0].splitlines(True)[-1])
        held = run(30, "--stop", str(stop), "--conflict", status=2)
        assert held.endswith("".join(expected(30)[1].splitlines(True)[-2:]))
        assert ("stopped |" in held) == (stop < 42)


def checkpoint_cases():
    worker = runpy.run_path(str(ROOT / "payment-replay.py"))["worker"]
    # A malformed checkpoint must not cause additional postings or silently skip a conflict.
    for positions, conflict in [
        ([], False), ([40, 41], False), ([39], False), ([45], False),
        ([41.5], False), ([42], False), ([43], True), ([44], False),
    ]:
        with contextlib.closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                CREATE TABLE ledger(id TEXT PRIMARY KEY, cents INTEGER NOT NULL);
                CREATE TABLE checkpoint(next_offset INTEGER NOT NULL);
                INSERT INTO ledger VALUES ('pay-A',1200);
            """)
            if conflict:
                db.execute("INSERT INTO ledger VALUES ('pay-B',2500)")
            db.executemany("INSERT INTO checkpoint VALUES (?)", [(n,) for n in positions])
            db.commit()
            before = db.total_changes
            with contextlib.redirect_stdout(io.StringIO()) as output:
                assert worker(db, -1, conflict) == 2
            assert output.getvalue().startswith("HOLD |") and before == db.total_changes
    # Enumerate every subset of the manifest at each next position. A crash can
    # leave exactly the current posting ahead of progress, including a duplicate.
    manifest = [("pay-A", 1200), ("pay-B", 2500), ("pay-C", 800)]
    valid = {40: {0, 1}, 41: {1, 3}, 42: {3}, 43: {3, 7}, 44: {7}}
    for start, mask in itertools.product(valid, range(10)):
        rows = [row for i, row in enumerate(manifest) if mask & (1 << i)]
        if mask == 8:
            rows = manifest + [("unknown", 10)]
        if mask == 9:
            rows = [("pay-A", 1500)]
        with contextlib.closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                CREATE TABLE ledger(id TEXT PRIMARY KEY, cents INTEGER NOT NULL);
                CREATE TABLE checkpoint(next_offset INTEGER NOT NULL);
            """)
            db.executemany("INSERT INTO ledger VALUES (?, ?)", rows)
            db.execute("INSERT INTO checkpoint VALUES (?)", (start,))
            db.commit()
            before = db.total_changes
            with contextlib.redirect_stdout(io.StringIO()):
                status = worker(db, -1, False)
            if mask in valid[start]:
                assert status == 0 and db.execute("SELECT next_offset FROM checkpoint").fetchall() == [(44,)]
                assert db.execute("SELECT * FROM ledger ORDER BY id").fetchall() == manifest
            else:
                assert status == 2 and before == db.total_changes, (start, mask)
    print("030 eight checkpoint refusals and 50 ledger recovery cases passed")


def boundaries():
    ws = {i: runpy.run_path(str(ROOT / (name + ".py"))) for i, name in enumerate(NAMES, 21)}
    for fn, args in [
        (ws[21]["log_start"], (629,)), (ws[21]["size_start"], (True,)),
        (ws[21]["seek"], (167.5,)), (ws[21]["replay"], (167, 99)),
        (ws[22]["replay"], ([(1, "a", None), (1, "a", "old")],)),
        (ws[23]["classify"], (-1,)), (ws[24]["audit"], (0, 10, 11, 10)),
        (ws[25]["ready"], ([], 5, 0)), (ws[25]["ready"], ([], 5, 1.5)),
        (ws[25]["ready"], ([(1, True, "x")], 5, 1)),
        (ws[25]["ready"], ([(1.5, 1, "x")], 5, 1)),
        (ws[25]["ready"], ([], False, 1)),
        (ws[28]["handoff"], ([40, 40.0], "confirmed")),
        (ws[26]["policy"], ("off", "all", 2147483648, 2)),
        (ws[27]["trial"], (True, 40)), (ws[27]["trial"], (2, 42.0)),
        (ws[28]["handoff"], ([43], "lost")),
    ]:
        try:
            fn(*args)
        except ValueError:
            continue
        raise AssertionError((fn, args))
    for t in range(630, 1440):
        assert ws[21]["log_start"](t) == (100 if t <= 648 else 200 if t <= 688 else 300 if t <= 690 else 340)
    for size in range(-1, 102):
        target = 100 if size == -1 or size > 60 else 200 if size > 20 else 300 if size else 340
        assert ws[21]["size_start"](size) == target
    for pos in range(100, 200):
        assert ws[21]["seek"](pos) == max((a, b) for a, b in
            [(100, 0), (120, 8192), (150, 20480), (180, 32768)] if a <= pos)
    for actions in itertools.product(("a", "b"), ("one", None)):
        key, value = actions
        assert ws[22]["replay"]([(4, key, value)], snapshot={key: "old"}, start=3) == (
            {} if value is None else {key: value})
    for pos in range(502):
        for fault, remote in zip(("none", "metadata", "storage"),
                                 ("REMOTE", "REMOTE METADATA UNAVAILABLE", "REMOTE DATA UNAVAILABLE")):
            want = ("OUT OF RANGE" if pos < 100 or pos > 500 else "AT END" if pos == 500
                    else "LOCAL" if pos >= 300 else remote)
            assert ws[23]["classify"](pos, fault) == want
    for start, durable, commit in itertools.product(range(11), repeat=3):
        want = ("STOP" if min(durable, commit) < start else "ALIGNED" if durable == commit
                else "SKIP RISK" if durable < commit else "REPEAT RISK")
        assert ws[24]["audit"](start, 10, durable, commit).split(" | ")[0] == want
    for linger, slots in itertools.product(range(12), range(1, 8)):
        batches = ws[25]["ready"](ws[25]["EVENTS"], linger, slots)
        for p in (1, 2):
            events = [(t, k) for t, part, k in ws[25]["EVENTS"] if part == p]
            for when, part, reason, keys in batches:
                if part != p:
                    continue
                deadline = events[0][0] + linger
                batch = events[:1] + [(t, k) for t, k in events[1:slots] if t < deadline]
                assert keys == tuple(k for t, k in batch)
                assert (when, reason) == ((batch[-1][0], "full") if len(batch) == slots else (deadline, "timer"))
                events = events[len(batch):]
            assert not events
    for mode, ack, retry, limit in itertools.product(
            ("on", "off", "default"), ("all", "-1", "0", "1"), (0, 1, 3, 2147483647), (1, 2, 5, 6, 2147483647)):
        compatible = ack in ("all", "-1") and retry > 0 and limit <= 5
        reject = (mode == "on" and not compatible) or (mode == "default" and limit > 5)
        try:
            enabled = ws[26]["policy"](mode, ack, retry, limit)
        except ValueError:
            assert reject
        else:
            assert not reject and enabled == (compatible and mode != "off")
    for done, saved in itertools.product(range(4), repeat=2):
        assert ws[27]["trial"](done, 40 + saved) == (
            list(range(40 + saved, 40 + done)), list(range(40 + done, 40 + saved)), 3 - max(0, saved - done))
    for flags in itertools.product((False, True), repeat=3):
        done = [40+i for i, flag in enumerate(flags) if flag]
        for outcome in ("confirmed", "lost", "unknown"):
            result = ws[28]["handoff"](done, outcome)
            if outcome == "unknown":
                assert result is None
            else:
                start = 40 if outcome == "lost" else min(set(range(40, 43)) - set(done), default=43)
                assert result == (start, list(range(start, 43)), [x for x in done if x >= start])
    for guard in (False, True):
        for seq in itertools.product(("abort", "commit"), repeat=4):
            with TemporaryDirectory() as root:
                for i, action in enumerate(seq):
                    prefix = seq[:i+1]
                    saved = int("commit" in prefix)
                    charges = 1 if guard else prefix.index("commit")+1 if saved else len(prefix)
                    assert ws[29]["attempt"](Path(root), action, guard) == (40+saved, saved, charges)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions to run this checker")
    cases()
    checkpoint_cases()
    boundaries()
    print("021–030 passed: displayed results, boundary cases and SQLite recovery")
