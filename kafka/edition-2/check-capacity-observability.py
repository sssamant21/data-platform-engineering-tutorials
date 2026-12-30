"""Offline checks for 051–060. Use --promtool with Prometheus 3.5.0 on PATH."""
import argparse
import csv
import json
import re
import runpy
import subprocess
import sys
from fractions import Fraction as F
from itertools import permutations, product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPTS = {51: "consumer-capacity", 52: "broker-review", 53: "storage-forecast",
           54: "capacity-review", 55: "scrape-review", 57: "freshness-review",
           58: "trace-review", 59: "budget-burn", 60: "delay-review"}


def load(i, name):
    return runpy.run_path(str(ROOT / (SCRIPTS[i] + ".py")))[name]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def rows(name):
    with (ROOT / (name + ".csv")).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f, strict=True))


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError((fn, args))


def examples(promtool):
    queries = []
    for i in range(51, 61):
        doc = next(ROOT.glob(f"{i:03}-*.md")).read_text(encoding="utf-8")
        if i in SCRIPTS:
            result = subprocess.check_output([sys.executable, SCRIPTS[i] + ".py"],
                                             text=True, cwd=ROOT, timeout=20)
            assert "```text\n" + result + "```" in doc, i
        for block in re.findall(r"```bash\n(.*?)```", doc, re.S):
            subprocess.run(["bash", "-n"], input=block, text=True, check=True)
        queries.extend(re.findall(r"```promql\n(.*?)```", doc, re.S))
    panels = json.loads(read("broker-controller-dashboard.json"))["panels"]
    assert len(panels) == len({p["id"] for p in panels}) == 12
    cells = set()
    for p in panels:
        rect = p["gridPos"]
        x, y, w, h = (rect[k] for k in ("x", "y", "w", "h"))
        area = set(product(range(x, x+w), range(y, y+h)))
        assert area and 0 <= x < x+w <= 24 and y >= 0 and cells.isdisjoint(area)
        cells.update(area)
        target, = p["targets"]
        assert target["instant"] == (p["type"] == "stat") != target["range"]
        assert target["datasource"]["uid"] == "${DS_PROMETHEUS}"
        queries.append(target["expr"].replace("$cluster", "orders-lab"))
    assert len(queries) == 20
    if promtool:
        for query in queries:
            subprocess.run(["promtool", "--experimental", "promql", "format", query],
                           check=True, stdout=subprocess.DEVNULL)
        for command in ("check rules order-freshness.rules.yml", "test rules order-freshness.test.yml",
                        "test rules observability.test.yml"):
            subprocess.run(["promtool", *command.split()], cwd=ROOT, check=True)


def capacity():
    model = load(51, "model")
    for members, service, peak, base in product(range(1, 17), [250, 500], [0, 2000, 2500, 8000],
                                                 [0, 800, 2000, 4000]):
        rate = 1000000 // service
        busiest = (12 + members - 1) // members
        wait = 60 * max(0, busiest * peak - rate)
        spare = rate - busiest * base
        expected = None if spare < 0 or (wait and not spare) else F(wait, spare) if wait else 0
        active, idle, _, drain = model([peak]*12, [base]*12, members, service)
        assert (active, idle, drain) == (min(12, members), max(0, members-12), expected)
    validate = load(52, "validate")
    data = rows("broker-windows")
    for change in [dict(handler_idle="4"), dict(ack_p99_ms="39"), dict(cpu_pct="nan")]:
        reject(validate, data[:3] + [dict(data[3], **change)] + data[4:])
    forecast = load(53, "forecast")
    for opts, disk, cost in [({}, 6700, 5436), (dict(copy=320), 6500, 5340),
                             (dict(days=14), 13300, 8604), (dict(daily=1280, growth=10), 8500, 6300)]:
        _, lost, _, seconds, transfer, size, price = forecast(**opts)
        assert (size, price) == (disk, cost)
        assert transfer == lost + seconds * opts.get("growth", 8) / 1024
        assert (size-100)*75 < transfer*110 <= size*75
    for opts in [dict(copy=8), dict(reserve=100)]:
        reject(lambda: forecast(**opts))
    score = load(54, "score")
    trial = rows("capacity-trials")[10]
    for ack, receipt, drain, isr, gross in product([49, 50, 51], [199, 200, 201], [119, 120, 121],
                                                   [1, 2, 3], [8, 313, 314, 320]):
        _, (issues, _) = score(dict(trial, ack_ms=str(ack), delivery_ms=str(receipt),
                                    drain_s=str(drain), min_isr_seen=str(isr), copy_mib_s=str(gross)))
        assert (not issues) == (ack <= 50 and receipt <= 200 and drain <= 120 and isr >= 2 and gross >= 314)


def reconcile_trace(events, trace):
    # The two published exercises share one unchanged snapshot.
    load(57, "audit")(events)
    age, _ = load(58, "review")(trace)
    ledger = {(int(e["partition"]), int(e["offset"])): e for e in events}
    for line in trace:
        stage = json.loads(line)
        row = ledger.get((stage["partition"], stage["offset"]))
        if (not row or row["event_id"] != stage["event"] or row["completed_s"]
                or 120 - int(row["created_s"]) != age):
            raise ValueError("Trace differs from the pending event in Chapter 057")


def evidence():
    audit = load(55, "audit")
    data = rows("scrape-slots")
    assert audit(data[:4] + [dict(data[4], up="1", orders_total="200")] + data[5:])[2][2] == "+60"
    assert audit(data[:4] + data[5:])[2][2] == "BASE"
    events = rows("freshness-events")
    check = load(57, "audit")
    for flags in product([False, True], repeat=7):
        sample = [dict(e, completed_s="120" if done else "") for e, done in zip(events, (*flags, False))]
        for p, _, _, first, count, oldest, risk in check(sample):
            pending = [r for r in sample if int(r["partition"]) == p and not r["completed_s"]]
            assert count == len(pending)
            assert oldest == max((120-int(r["created_s"]) for r in pending), default=None)
            assert risk == sum(int(r["offset"]) < (104, 202)[p] for r in pending)
            assert first == (int(pending[0]["offset"]) if pending else (104, 204)[p])
    reject(check, events[:1] + events[2:])
    trace = read("order-trace.jsonl").splitlines()
    for field, value in zip(("partition", "offset", "created_s", "completed_s"),
                            ("+0", "1_01", "２０", "2_3")):
        reject(check, [events[0], dict(events[1], **{field: value}), *events[2:]])
    reconcile_trace(events[::-1], trace)
    for change in (dict(event_id="E99"), dict(created_s="19"), dict(completed_s="118")):
        reject(reconcile_trace, [events[0], dict(events[1], **change), *events[2:]], trace)
    reject(reconcile_trace, [events[0], dict(events[1], event_id="E03"),
                             dict(events[2], event_id="E02"), *events[3:]], trace)
    review = load(58, "review")
    for order in permutations(trace):
        assert review(order) == (100, 91)
    reject(review, trace[:2] + trace[3:])
    reject(review, [json.dumps(dict(json.loads(trace[0]), payload="DO_NOT_LOG"))] + trace[1:])
    reject(review, [trace[0], trace[1].replace("1111111111111111", "9111111111111111"), *trace[2:]])


def reliability():
    assess = load(59, "assess")
    for increments in product([0, 30, 31, 72, 73, 432, 864, 2160], repeat=4):
        bad = [sum(increments[:n]) for n in range(1, 5)]
        _, status = assess(list(zip([5000, 30000, 60000, 360000], bad)))
        page = (bad[0] > 72 and bad[2] > 864) or (bad[1] > 180 and bad[3] > 2160)
        assert (status == "PAGE") == page
    assert assess([(0, 0)]*4)[1] == "NO TRAFFIC"
    reject(assess, [(5000, 433), (30000, 432), (60000, 865), (360000, 2160)])
    replay = load(60, "replay")
    slots = rows("delay-slots")
    for i, (_, state, pending, rates) in enumerate(replay(slots), 1):
        assert rates == [F(200 * max(0, min(i, 10)-max(0, i-n)), n) for n in (10, 60, 120, 720)]
        assert pending == min(i, 10)*100 - min(max(i-10, 0), 12)*75 - 100*(i >= 24)
        assert state == ("FIRING" if 9 <= i < 20 else "OPEN" if i < 24 else "WATCH" if i < 34 else "REVIEW")
    for age in [-1, 0, 90, 91]:
        for up in [0, 1]:
            result = replay(slots[:28] + [dict(slots[28], up=str(up), reconcile_age_s=str(age))] + slots[29:])
            good = up and 0 <= age <= 90
            assert result[28][1] == ("WATCH" if good else "UNKNOWN")
            assert result[-1][1] == ("REVIEW" if good else "WATCH")
    assert replay(slots[:23] + [dict(slots[23], repaired="99")] + slots[24:])[-1][1:3] == ("OPEN", 1)
    reject(replay, slots[:23] + [dict(slots[23], repaired="101")] + slots[24:])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--promtool", action="store_true")
    examples(parser.parse_args().promtool)
    capacity()
    evidence()
    reliability()
    print("051–060 offline checks passed")
