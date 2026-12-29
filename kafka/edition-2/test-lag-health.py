"""Run with python3 test-lag-health.py from the lesson directory."""
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parent
expected = {
    "A": (0, "OK p0=20 p1=5 max=20"),
    "B": (1, "REVIEW p0=190 p1=10 max=190"),
    "C": (2, "UNKNOWN partitions"),
    "D": (2, "UNKNOWN cluster"),
    "E": (2, "UNKNOWN stale"),
    "F": (2, "UNKNOWN deadline"),
    "G": (3, "BLOCKED action"),
    "H": (1, "REVIEW p0=100 p1=1 max=100"),
    "I": (2, "UNKNOWN input"),
    "J": (2, "UNKNOWN offsets"),
}


def check(case, code, line):
    run = subprocess.run(["bash", str(folder / "lag-health.sh"), case],
                         text=True, capture_output=True, timeout=10)
    if (run.returncode, run.stdout) != (code, line + "\n"):
        raise AssertionError((case, code, line, run))


with TemporaryDirectory() as temp:
    folder = Path(temp)
    for name in ("lag-health.sh", "lag-health.py", "lag-review-cases.csv"):
        shutil.copyfile(root / name, folder / name)
    for case, answer in expected.items():
        check(case, *answer)
    check("Z", 2, "UNKNOWN case")
    data = folder / "lag-review-cases.csv"
    original = data.read_text(encoding="utf-8")
    for old, new, code, line in [
        ("900,1000", "901,1000", 0, "OK p0=99 p1=1 max=99"),
        ("report,1,999", "report,0,999", 2, "UNKNOWN partitions"),
        ("900,1000", "-1,1000", 2, "UNKNOWN input"),
        ("orders-dashboard,orders", "other,orders", 2, "UNKNOWN resource"),
        ("orders-dashboard,orders", "orders-dashboard,other", 2, "UNKNOWN resource"),
        ("60,4,report,1", "59,4,report,1", 2, "UNKNOWN timing"),
        ("900,1000", "900,9223372036854775808", 2, "UNKNOWN input"),
        ("case,cluster_id", "case,other", 2, "UNKNOWN schema"),
    ]:
        data.write_text(original.replace(old, new), encoding="utf-8")
        check("H", code, line)
    data.unlink()
    check("A", 2, "UNKNOWN input")
    # Replace only the temporary evaluator. A premature OK must never escape.
    evaluator = folder / "lag-health.py"
    evaluator.write_text("print('OK early')\nraise SystemExit(1)\n")
    check("A", 2, "UNKNOWN runner")
    evaluator.write_text("print('OK early')\n")
    check("A", 2, "UNKNOWN runner")
    evaluator.write_text("print('OK p0=0 p1=0 max=0')\nprint()\n")
    check("A", 2, "UNKNOWN runner")
    for output, code in [
        ("OK p0=0 p1=0 max=0\x00", 0),
        ("O\x00K p0=0 p1=0 max=0", 0),
        ("UNKNOWN unexpected", 2),
        ("BLOCKED other", 3),
        ("OK p0=0 p1=0 max=0", 137),
        ("OK p0=100 p1=3 max=100", 0),
        ("REVIEW p0=99 p1=3 max=99", 1),
        ("OK p0=2 p1=98 max=2", 0),
        ("OK p0=08 p1=1 max=8", 0),
        ("REVIEW p0=9223372036854775808 p1=1 max=9223372036854775808", 1),
    ]:
        evaluator.write_text(f"print({output!r})\nraise SystemExit({code})\n")
        check("A", 2, "UNKNOWN runner")
    upper = "REVIEW p0=1 p1=9223372036854775807 max=9223372036854775807"
    evaluator.write_text(f"print({upper!r})\nraise SystemExit(1)\n")
    check("A", 1, upper)
    evaluator.write_text("import time\nprint('OK early', flush=True)\ntime.sleep(30)\n")
    check("A", 2, "UNKNOWN timeout")
print("PASS 10 fixture cases and 25 additional checks")
