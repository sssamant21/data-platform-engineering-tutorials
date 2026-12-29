"""Regression checks for the trusted offline worksheets in Chapters 031–040."""
from dataclasses import replace
from itertools import combinations, product
from pathlib import Path
import re
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
SCRIPTS = {31: "quorum-members", 32: "metadata-replay", 33: "quorum-outage",
           34: "quorum-health", 35: "controller-plan", 36: "metadata-incident",
           38: "placement-audit", 40: "drain-review"}


def subsets(ids):
    for size in range(len(ids) + 1):
        yield from combinations(ids, size)


def examples():
    def run(n, args="", error=""):
        cmd = [sys.executable, SCRIPTS[n] + ".py", *args.split()]
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=10)
        assert proc.returncode == (2 if error else 0), (cmd, proc)
        if error:
            assert error in proc.stderr, proc.stderr
        return proc.stdout

    for n in SCRIPTS:
        path, = ROOT.glob(f"{n:03}-*.md")
        body = path.read_text(encoding="utf8")
        args = re.findall(r"^python3 " + re.escape(SCRIPTS[n]) + r"\.py(.*)$", body, re.M)
        expected = re.findall(r"^```text\n(.*?)^```", body, re.M | re.S)[-1]
        shown = args[:1] if n in {32, 36, 38} else args
        assert "".join(run(n, a) for a in shown) == expected, n
    assert "retention.ms=3600000" in run(32, "--end 125")
    run(32, "--fault gap", "expected offset 122, found 123")
    run(32, "--fault epoch", "epoch decreased at 122")
    assert "NO MAJORITY" in run(33, "one")
    run(34, "election", "leadership changed")
    run(34, "replacement", "voter directory changed")
    assert "NO MAJORITY | LEADER ABSENT" in run(36, "mixed")
    assert run(36, "conflict").count("RECHECK SAMPLE") == 3
    assert run(38, "--trial move").count("below minimum=[]") == 2
    assert run(38, "--trial recover").count("below minimum=[]") == 3
    run(38, "--trial drift", "broker 11")
    assert run(40, "recovered") == "recovered | CPU\n"


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError((fn, args))


def boundaries():
    ws = {n: runpy.run_path(str(ROOT / (name + ".py"))) for n, name in SCRIPTS.items()}
    for count in range(1, 8):
        voters = tuple(range(count))
        for down in subsets(voters + (100,)):
            left, need, result = ws[31]["evaluate"](voters, (100,), 0, down)
            assert left == sorted(set(voters) - set(down)) and need == count//2+1
            assert result == ("NO MAJORITY" if len(left)*2 <= count else
                              "ELECTION REQUIRED" if 0 in down else "MAJORITY BY COUNT")
    tail, rebuild = ws[32]["TAIL"], ws[32]["rebuild"]
    for end in range(120, 126):
        image = rebuild(tail, end)
        assert image["orders.leader"] == (202 if end in (122, 123) else 201)
        assert image["orders.retention.ms"] == (86400000 if end < 123 else 172800000 if end < 125 else 3600000)
        for i in range(5):
            for field in (0, 1):
                bad = [list(row) for row in tail]
                bad[i][field] -= 2
                if i < end - 120:
                    reject(rebuild, bad, end)
                else:
                    assert rebuild(bad, end) == image
    for groups in product(range(4), repeat=3):
        # 0 represents an offline voter. Other numbers label isolated components.
        parts = [[i for i, g in enumerate(groups) if g == j] for j in (1, 2, 3)]
        majority, status = ws[33]["assess"]((0, 1, 2), 0, [p for p in parts if p])
        assert majority == next((p for p in parts if len(p) >= 2), [])
        assert status == ("NO MAJORITY" if not majority else
                          "PRIOR LEADER IN MAJORITY" if 0 in majority else "NEW LEADER NEEDED")
    q = ws[34]
    for x, y in product(range(21), repeat=2):
        a = replace(q["A"], voters={101: 200, 102: 200-x, 103: 200}, high_watermark=200)
        b = replace(q["B"], voters={101: 225, 102: 225-y, 103: 225}, high_watermark=225)
        want = "level with leader" if y == 0 else "closing" if x > y else "growing" if x < y else "unchanged gap"
        assert q["compare"](a, b)[0] == (102, x, y, want)
    for change in (dict(epoch=11), dict(cluster=""), dict(leader=102), dict(observers={104: -1}),
                   dict(observers={104: 216}), dict(high_watermark=216), dict(high_watermark=198),
                   dict(high_watermark=199, voters={101: 199, 102: 199, 103: 199})):
        reject(q["compare"], q["A"], replace(q["B"], **change))
    ids = q["DIRECTORIES"]
    for directories in (None, {}, {101: "a", 102: "b"}, {**ids, 104: "extra"},
                        {**ids, 102: ""}, {**ids, 102: " "}, {**ids, 102: None},
                        {**ids, 102: ids[101]}, {**ids, 102: "new"},
                        {101: "dir-a", 102.0: "dir-b", 103: "dir-c"},
                        {101: "dir-b", 102: "dir-a", 103: "dir-c"}):
        reject(q["compare"], q["A"], replace(q["B"], directories=directories))
    reordered = replace(q["B"], directories=dict(reversed(list(ids.items()))))
    assert q["compare"](q["A"], reordered) == q["compare"](q["A"], q["B"])
    plan = ws[35]
    for step, base in [plan["CASES"][k] for k in ("restart", "add", "stop", "remove")]:
        for leader, settled, identity, version, ready in product(
                (101, 102, 103, 104), (True, False), (True, False), (0, 1), subsets(plan["EXPANDED"])):
            sample = replace(base, leader=leader, settled=settled, identity_ok=identity,
                             version=version, ready=frozenset(ready))
            good = leader == 101 and settled and identity and (version == 1 or step == "restart")
            if step == "restart":
                good &= plan["ORIGINAL"] <= set(ready)
            else:
                good &= set(ready) == (plan["EXPANDED"] - {103} if step == "remove" else plan["EXPANDED"])
            assert plan["review"](step, sample).startswith("REVIEW") == good
    assert plan["review"]("restart", replace(plan["base"], epoch=11)).startswith("HOLD")
    incident = ws[36]
    for majority, commit, leader, match in product((False, True, None), repeat=4):
        result = incident["assess"](incident["Evidence"](majority, commit, leader, match))
        if majority is False and commit is True:
            assert result == ("RECHECK SAMPLE",)*3
        else:
            assert result[0] == ("NO MAJORITY" if majority is False else "COMMIT OBSERVED" if commit else "PROGRESS UNKNOWN")
            assert result[1] == {True:"LEADER PRESENT", False:"LEADER ABSENT", None:"LEADER UNKNOWN"}[leader]
            assert result[2] == {True:"MATCH", False:"MISMATCH", None:"UNVERIFIED"}[match]
    audit = ws[38]
    for replicas in combinations(audit["BROKERS"], 3):
        for isr in subsets(replicas):
            _, counts = audit["inspect"](audit["BROKERS"], replicas, isr)
            assert counts == [len(set(isr) - pair) for pair in ({10, 11}, {12, 13}, {14, 15})]
    drain = ws[40]
    for stale in (dict(current=False), dict(healthy=2, allowed=1), dict(allowed=2)):
        assert "refresh PDB" in drain["inspect"](replace(drain["fit"], **stale))
    assert "check Drain Cleaner handoff" in drain["inspect"](drain["CASES"]["cleaner"])
    for cpu, memory, zone, available, sync, connected in product(
            (2249, 2250, 2251), (4607, 4608, 4609), ("A", "B"), (0, 1),
            subsets((10, 11, 12)), subsets((10, 11, 12))):
        row = replace(drain["fit"], cpu_m=cpu, memory_mi=memory, zone=zone,
                      allowed=available, isr=sync, communicating=connected)
        findings = drain["inspect"](row)
        assert ("controller majority" in findings) == (not {11, 12} <= set(connected))
        assert ("ISR" in findings) == (not {11, 12} <= set(sync))
        assert ("CPU" in findings) == (cpu < 2250)
        assert ("memory" in findings) == (memory < 4608)
        assert ("volume zone" in findings) == (zone != "A")
        assert ("PDB blocks eviction" in findings) == (available == 0)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions")
    examples()
    boundaries()
    print("031–040 offline Python examples and boundary checks passed")
