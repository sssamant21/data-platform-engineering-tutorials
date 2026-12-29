"""Offline regression for Chapters 061–070. Python 3.11+ and Bash, no Kafka calls."""
import csv
import re
import runpy
import subprocess
import sys
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
PROGRAMS = ("config-source", "offset-review", "recovery-review", "upgrade-review",
            "restore-rehearsal", "controlled-change", "incident-triage",
            "failure-triage", "client-triage", "connection-triage")


def module(number):
    return runpy.run_path(str(ROOT / (PROGRAMS[number-61] + ".py")))


def output(number, *args, code=0):
    result = subprocess.run([sys.executable, PROGRAMS[number-61] + ".py", *args],
                            cwd=ROOT, text=True, capture_output=True, timeout=15)
    assert result.returncode == code, (number, result.stderr)
    return result.stdout


def rows(name):
    with (ROOT / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, strict=True))


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError((fn, args))


def examples():
    extra = {62: ["before.csv", "preview.csv", "--state", "Empty", "--members", "0"],
             67: ["--as-of", "10:03"]}
    for i in range(61, 71):
        doc = next(ROOT.glob(f"{i:03}-*.md")).read_text(encoding="utf-8")
        assert "```text\n" + output(i, *extra.get(i, [])) + "```" in doc, i
        for block in re.findall(r"```bash\n(.*?)```", doc, re.S):
            subprocess.run(["bash", "-n"], input=block, text=True, check=True)
    assert "outside the initial" in output(61, "--target", "21")
    assert "inherited setting changed" in output(61, "--later-default", "16")
    assert "direct return" in output(61, "--target", "5", "--later-default", "16")


def administration():
    cfg = module(61)
    for layers in product([None, 5, 8, 10, 11, 12, 14, 16], repeat=3):
        values = (*layers, 8)
        index = next(i for i, n in enumerate(values) if n is not None)
        assert cfg["effective"](*layers) == (values[index], cfg["SOURCES"][index])
    for old, new in product(range(1, 33), range(1, 66)):
        assert cfg["resize_allowed"](old, new) == (2*new+1 >= old and new <= 2*old)
    offsets = module(62)
    parse, review = offsets["parse"], offsets["review"]
    original = parse(["orders-lab,1,202", "orders-lab,0,104", ""])
    assert review(original, {0: 101}, "Empty", 0) == (3, 4, 7)
    for state, members, target in product(["Empty", "Stable", "Dead"], [0, 1], range(89, 110)):
        if (state, members, target) != ("Empty", 0, 101):
            reject(review, original, {0: target}, state, members)
    reject(review, original, {0: 101, 1: 201}, "Empty", 0)
    reject(review, {0: 104, 1: 204}, {0: 101}, "Empty", 0)
    for bad in ["Error: command failed", "", "orders-lab,0,102", "orders-lab,1,2_02"]:
        reject(parse, ["orders-lab,0,104", bad, "orders-lab,1,202"])
    replay = module(63)["replay"]
    data = rows("broker-recovery.csv")
    for change in [dict(offline="1"), dict(p1_isr="10 12"), dict(quorum_ok="0"), dict(active="10 11")]:
        assert replay(data[:5]+[dict(data[5], **change)]+data[6:])[5:] == ["ESCALATE"]*4
    assert replay(data[:5]+[dict(data[5], telemetry_ok="1")]+data[6:]).index("REVIEW") == 6
    assert replay(data[:-1]+[dict(data[-1], probe_ok="0")])[-1] == "CLIENT HOLD"
    assert module(63)["check"](dict(data[-1], active="11 12")) == "UNKNOWN"
    for field in ("active", "p0_isr", "p1_isr"):
        for invalid in (" ", "1_0 11 12", "10 11 11 12"):
            reject(replay, data[:-1] + [dict(data[-1], **{field: invalid})])
    for field, invalid in [("minute", "+8"), ("offline", "0_0"), ("ack_p99_ms", "4_0")]:
        reject(replay, data[:-1] + [dict(data[-1], **{field: invalid})])
    u = module(64)
    base, target = u["BASE"], u["TARGET"]
    for versions in product([u["OLD"], u["NEW"]], repeat=6):
        nodes = dict(zip(u["NODES"], versions))
        for pin, actual, flags in product([None, base, target], [None, base, target],
                                          product([True, False], repeat=3)):
            complete = all(flags) and u["OLD"] not in versions and pin == actual
            expected = "HOLD"
            if actual == target:
                expected = "VERIFY" if complete else "ESCALATE"
            elif complete and actual == base:
                expected = "REVIEW"
            assert u["review"](nodes, pin, actual, *flags).startswith(expected)
    nodes.pop("b12")
    reject(u["review"], nodes, base, base, True, True, True)


def change():
    for fault in ("config", "missing", "duplicate", "order", "value"):
        result = output(65, "--fault", fault, code=1)
        assert result.strip() == ("CONFIG FAIL | DATA SKIPPED" if fault == "config" else "CONFIG PASS | DATA FAIL")
    with TemporaryDirectory() as d:
        path = Path(d) / "sample.json"
        path.write_text('{"value":"cancelled","value":"paid"}', encoding="utf-8")
        assert not module(65)["verify"](path, {"value": "paid"})
        restore = module(65)
        export = ["cluster", "topic", restore["TOPIC"], restore["EVENTS"]]
        source_ids = ("cluster", "topic")
        def check_export(data, valid=False):
            restore["write"](path, data)
            if valid:
                assert restore["checked_export"](path, source_ids) == data
            else:
                reject(restore["checked_export"], path, source_ids)
        check_export(export, True)
        reject(restore["checked_export"], path, None)
        for ids in [("other", "topic"), ("cluster", "other"), ("topic", "cluster")]:
            check_export([*ids, *export[2:]])
        check_export(export[:-1])
        check_export(["", *export[1:]])
        check_export([export[0], " ", *export[2:]])
        check_export([*export[:2], dict(export[2], partitions=3), export[3]])
        events = export[3]["0"]
        for altered in [events[:-1], events[::-1], [events[0]] * 2,
                        [dict(events[0], source_offset=70.0), events[1]],
                        [dict(events[0], value="changed"), events[1]]]:
            check_export([*export[:3], {**export[3], "0": altered}])
        check_export(export, True)
        path.write_text(path.read_text().replace('"id":', '"id":"shadow","id":', 1))
        reject(restore["checked_export"], path, source_ids)
    c = module(66)
    for control, canary, requests, errors, completed in product([14, 15, 25, 26], [22, 24, 25, 26],
                                                               [179, 180, 181], [0, 1], [999, 1000]):
        expect = (max(control, canary) <= 25 and canary-control <= 10 and requests <= 180
                  and not errors and completed == 1000)
        for prefix in ["", "control_"]:
            window = c["Window"](control, canary, requests,
                                 **{prefix+"errors": errors, prefix+"completed": completed})
            assert (c["check"](window, 180) == "pass") == expect
    for case, expected in [("benefit", "TRIAL PASSED"), ("missing", "result=incomplete"),
                           ("control-missing", "result=incomplete"), ("send-error", "result=errors"),
                           ("relapse", "ESCALATE")]:
        transcript = output(66, "--case", case)
        assert expected in transcript
        if case in ("missing", "control-missing", "send-error"):
            assert "SETTING RESTORED / HOLD: reconcile trial outcomes" in transcript


def triage():
    timeline = module(67)["timeline"]
    data = rows("incident-timeline.csv")
    for i, r in enumerate(data, 1):
        assert len(timeline(data, r["utc"])) == i
    assert "gaps=10,305" in timeline(data, "10:03")[-1]
    assert "gaps=10,15" in timeline(data, "10:08")[-1]
    reject(timeline, data[::-1], "10:08")
    marked = output(67, "--pairs")
    assert [s[:5] for s in marked.splitlines() if "[page threshold met]" in s] == ["10:01"]
    assert [s[:5] for s in marked.splitlines() if "[recovery monitoring candidate]" in s] == ["10:08"]
    for a, b, spacing in product(range(101), range(101), (1, 2)):
        pair = [dict(data[0], utc="10:00", late=str(a)),
                dict(data[0], utc=f"10:0{spacing}", late=str(b))]
        result = timeline(pair, "10:02", True)[-1]
        assert ("[page threshold met]" in result) == (spacing == 1 and min(a, b) >= 5)
        assert ("[recovery monitoring candidate]" in result) == (spacing == 1 and max(a, b) < 5)
    reject(timeline, [dict(data[0], late="0_5")], "10:03")
    f = module(68)
    for free, dirs, leader, isr, quorum in product([0, 6, 10, 11, 100], [0, 1, 2], [True, False],
                                                  range(4), ["stable", "unstable", "unknown"]):
        s = f["Snapshot"](free, dirs, leader, isr, quorum)
        if leader and not isr:
            reject(f["assess"], s)
            continue
        findings = f["assess"](s)
        assert ("capacity pressure" in findings) == (free <= 10)
        assert ("offline directory" in findings) == bool(dirs)
        assert ("no partition leader" in findings) == (not leader)
        assert ("at minimum ISR" in findings) == (leader and isr == 2)
        assert ("below minimum ISR" in findings) == (leader and isr < 2)
        assert ("quorum unverified" in findings) == (quorum == "unknown")
        assert ("controller instability" in findings) == (quorum == "unstable")
    client = module(69)
    assert client["producer"](5000, 8192, 0, "admission timeout") == "check metadata and buffer history"
    for e, p, d, c in product(range(4), repeat=4):
        for age in (29, 30, 34):
            snapshot = client["Progress"](e, p, d, c, age)
            if not max(d, c) <= p <= e:
                reject(client["consumer"], snapshot)
                continue
            result = client["consumer"](snapshot)
            assert ("poll budget" in result) == (age >= 30)
            assert ("commit ahead" in result) == (c > d)
            assert ("check commits" in result) == (d > c)
            assert ("check processing" in result) == (p > d)
            assert ("fetch progress" in result) == (e > p)
    conn = module(70)
    for error, (level, finding) in conn["ERRORS"].items():
        for n in range(6):
            result = conn["classify"](conn["STAGES"][:n], error)
            assert result.startswith("conflict" if n > level else "incomplete" if n < level else finding)
    assert conn["classify"](("resolution", "TCP"), "TimeoutException").startswith("unresolved")
    reject(conn["classify"], ("TCP",), "SSLHandshakeException")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    examples()
    administration()
    change()
    triage()
    print("061–070 offline checks passed")
