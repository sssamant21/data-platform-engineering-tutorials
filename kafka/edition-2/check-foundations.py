"""Run only on trusted lesson files. Executes the inline Python in 001–010."""
import contextlib
import io
import itertools
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def lesson(number):
    path, = ROOT.glob(f"{number:03}-*.md")
    return path.read_text(encoding="utf-8")


def blocks(number, language):
    return re.findall(r"^```" + language + r"\n(.*?)^```$", lesson(number), re.M | re.S)


def run(number):
    programs = blocks(number, "python")
    expected, = blocks(number, "text")
    assert len(programs) == (2 if number == 2 else 1)
    scope = {}
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        for index, code in enumerate(programs):
            exec(compile(code, f"chapter-{number:03}-block-{index+1}", "exec"), scope)
            if index == 0:
                assert output.getvalue() == expected, number
    if number == 2:
        assert output.getvalue() == expected + "8 checks passed\n"
    return scope


def check():
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    assert sum(len(blocks(n, "python")) for n in range(1, 11)) == 9
    samples = {n: run(n) for n in (2, 3, 4, 5, 7, 8, 9, 10)}
    assert json.loads(blocks(2, "json")[0]) == samples[2]["created"]
    seeds = ",".join(samples[7]["seeds"])
    assert blocks(7, "properties") == [f"bootstrap.servers={seeds}\n"]

    def reject(func, *args):
        try:
            func(*args)
        except ValueError:
            return
        raise AssertionError((func.__name__, args))

    event = samples[2]["created"]
    for extra in (True, 1):
        reject(samples[2]["reconcile"], [("o42", event | {"extra": extra})])
    for x in (True, 1.0, "1", None):
        reject(samples[3]["read_from"], x)
        reject(samples[5]["reconstruct"], [(x, 1, "A", "a1", 1, "Created")])
        reject(samples[5]["reconstruct"], [(0, x, "A", "a1", 1, "Created")])
        reject(samples[7]["trace"], x, samples[7]["all_up"], samples[7]["leaders"])
        reject(samples[7]["trace"], 1, samples[7]["all_up"], {x: 1})
        reject(samples[8]["inspect_position"], "orders.events", x, 18)
        reject(samples[8]["inspect_position"], "orders.events", 0, x)
        reject(samples[10]["assess"], 1, {1, 2}, {x, 2})
        reject(samples[10]["assess"], 1, {x, 2}, {1, 2})
        if x is not None:
            reject(samples[7]["trace"], 1, samples[7]["all_up"], {1: x})
            reject(samples[10]["assess"], x, {1, 2}, {1, 2})
    for index in (2, 3, 5):
        row = [0, 1, "A", "a1", 1, "Created"]
        row[index] = "  "
        reject(samples[5]["reconstruct"], [row])
    reject(samples[9]["route"], "new-key", 3)
    assert samples[9]["route"]("new-key", 3, explicit=2) == 2
    assert samples[3]["read_from"](21) == []
    reject(samples[3]["read_from"], 22)
    reject(samples[8]["inspect_position"], "orders.events", 0, 18.5)
    project = samples[4]["project"]
    for start, rate, capacity, seconds in itertools.product(range(10), repeat=4):
        pending = start
        for _ in range(seconds):
            pending = max(0, pending + rate - capacity)
        assert project(start, rate, capacity, seconds)[0] == pending
    assert project(90000, 600, 1100, 180) == (0, 180)
    assert project(0, 450, 0, 120)[0] == 54000
    assert project(54000, 450, 750, 180) == (0, 180)
    assert project(54000, 450, 450, 180) == (54000, None)

    ordering = samples[5]
    for rows in itertools.permutations(ordering["rows"]):
        assert ordering["reconstruct"](rows) == (ordering["history"], 1)
    for version in (True, 1.0, "1", 0, -1, None):
        try:
            ordering["reconstruct"]([(0, 1, "A", "a1", version, "Created")])
        except ValueError as error:
            assert str(error) == "invalid version"
        else:
            raise AssertionError(version)

    offsets = samples[8]
    for key, (start, end, data) in offsets["logs"].items():
        for pos in range(start-1, end+2):
            found = next(((i, data[i]) for i in range(pos, end) if i in data), None)
            if pos < start or pos > end:
                expected = ("outside range", None)
            elif pos == end:
                expected = ("at end", None)
            else:
                expected = ("exact" if pos in data else "gap", found)
            assert offsets["inspect_position"](*key, pos) == expected

    for key, value in zip(("o42", "o43", "o44", "o45", ""),
                          (482837896, 2039326823, 1636714536, 560425057, 275646681)):
        assert samples[9]["values"][key] == value
        for count in (2, 3, 4):
            assert samples[9]["route"](key, count) == value % count

    members = [{i for i in (1, 2, 3) if mask & (1 << (i-1))} for mask in range(8)]
    for leader, isr, copied in itertools.product((1, 2, 3), members, members):
        if leader in isr and leader in copied:
            expected = "below minimum" if len(isr) == 1 else (
                "waiting" if isr - copied else "replication condition met")
            assert samples[10]["assess"](leader, isr, copied) == expected
    print("001–010 passed: eight programs, fixtures and offline boundary checks")


if __name__ == "__main__":
    check()
