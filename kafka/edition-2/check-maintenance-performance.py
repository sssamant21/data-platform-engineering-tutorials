"""Offline regression for Chapters 041–050. Run with Python 3.11+, Bash and OpenSSL 3 on Linux."""
import csv
import gzip
import json
import math
import random
import re
import runpy
import subprocess
import sys
from collections import Counter
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if not __debug__:
    raise SystemExit("Run without -O")


def chapter(i):
    return next(ROOT.glob(f"{i:03}-*.md")).read_text(encoding="utf-8")


def rows(name):
    with (ROOT / name).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream, strict=True))


def script(name):
    return runpy.run_path(str(ROOT / (name + ".py")))


def output(name, *args, code=0):
    p = subprocess.run([sys.executable, name + ".py", *args], cwd=ROOT,
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == code, (name, p.stdout, p.stderr)
    return p.stdout


def invalid(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(args)


def examples():
    for i, name in [(41, "replica-budget"), (44, "tls-rollover"), (45, "renewal-budget"),
                    (46, "tenant-acls"), (47, "evidence-review"), (48, "rotation-review"),
                    (49, "workload-profile")]:
        result = output(name, code=1 if i == 47 else 0)
        if i == 45:
            result += output(name, "--outage", "200") + output(name, "--outage", "240")
            result += output(name, "--outage", "240", "--refresh", "480")
        assert "```text\n" + result + "```" in chapter(i), i
    for i in range(41, 51):
        for block in re.findall(r"```bash\n(.*?)```", chapter(i), re.S):
            subprocess.run(["bash", "-n"], input=block, text=True, check=True)
    subprocess.run(["bash", "-n", "listener-check.sh"], cwd=ROOT, check=True)
    assert json.loads(chapter(47).split("```json\n")[1].split("```")[0])["key"] == "order-704"


def maintenance():
    m = script("replica-budget")
    assert m["movement"](m["MOVES"], m["ZONES"]) == 200
    invalid(m["movement"], [(120, (10, 11, 12), (10, 15, 12))], m["ZONES"])
    p0, p2 = m["MOVES"]
    assert m["movement"](iter((p2, p0)), m["ZONES"]) == 200
    for plan in ([], [p0], [p2, p2], [p0, p2, p0], [(80, *p0[1:]), p2],
                 [(120, (10.0, 11, 12), p0[2]), p2], [(120, p0[1], (15.0, 11, 12)), p2],
                 [(120, p0[1], (10, 15, 12)), p2]):
        invalid(m["movement"], plan, m["ZONES"])
    for rate, free, window in product([16, 64, 80, 120], range(300, 321), [3199, 3200, 3600]):
        result = m["estimate"](200, rate, 16, free, 60, window)
        if rate == 16:
            assert result is None
            continue
        sec = math.ceil(204800 / (rate - 16))
        capacity = (free - 60) * 1024
        fits = all(204800 + t * 16 <= capacity for t in (window, sec))
        assert result == (sec, 204800 + sec * 16, 204800 + max(window, sec) * 16,
                          fits, sec <= window)
    timeline = rows("maintenance-window.csv")
    assert [r["utc"] for r in timeline] == ["01:00", "01:10", "01:15", "01:20",
                                             "01:25", "01:30", "01:35", "01:40"]
    for i, row in enumerate(timeline):
        for p in (0, 1):
            members = row[f"orders_{p}_isr"].split()
            leader = row[f"orders_{p}_leader"]
            assert leader in members and leader == ("12" if p and i else "11")
            assert len(set(members)) == len(members)
            target = "10" if i < 2 else "11"
            assert len(set(members) - {target}) == (1 if i == 2 or (p and i in (0, 3, 4)) else 2)
        assert int(row["offline_partitions"]) == 0 and float(row["producer_errors_pct"]) < 1
        assert (int(row["oldest_unprocessed_s"]) > 60) == (i == 4)
        assert (int(row["oldest_unprocessed_s"]) > 30) == (i in (3, 4))
        assert (int(row["ready_brokers"]), int(row["pdb_allowed"])) == ((2, 0) if i == 2 else (3, 1))


def identity():
    budget = script("renewal-budget")["budget"]
    for start, outage in product([480, 600], range(401)):
        assert budget(900, start, outage, 30, 10, 60) == (840, start + outage + 40, 800 - start - outage)
    a = script("tenant-acls")
    rules, allow, rule = a["policy"](), a["allowed"], a["Rule"]
    for user, tenant, role, op in product(["red", "blue"], ["red", "blue"],
                                           ["reader", "writer"], ["Read", "Write"]):
        who = f"User:{user}-{role}"
        assert allow(rules, who, op, "topic", tenant + ".orders") == (
            user == tenant and (role == "reader") == (op == "Read"))
        if op == "Read":
            assert allow(rules, who, op, "group", tenant + ".audit") == (user == tenant and role == "reader")
    reader = "User:red-reader"
    wildcard = rule(reader, "Read", "topic", "*")
    deny = rule(reader, "Read", "topic", "blue.", "prefix", "deny")
    assert a["consume"](rules + [wildcard], reader, "blue.orders", "red.audit") == (True, True)
    for pair in ([wildcard, deny], [deny, wildcard]):
        assert not allow(pair, reader, "Read", "topic", "blue.orders")
    invalid(allow, [rule("User:*", "Read", "topic", "*")], reader, "Read", "topic", "blue.orders")
    for principal, topic, group in product(
            ("User:red-reader", "User:blue-reader", "User:red-writer", "User:blue-writer"),
            ("red.orders", "blue.orders", "red.payroll", "redwood.orders"),
            ("red.audit", "blue.audit", "red.other", "redwood.audit")):
        tenant = principal.split(":")[1].split("-")[0]
        expect = (principal.endswith("-reader") and topic == tenant + ".orders",
                  principal.endswith("-reader") and group == tenant + ".audit")
        assert a["consume"](iter(rules), principal, topic, group) == expect
        if group == "red.audit":
            assert allow(rules, principal, "Write", "topic", topic) == (
                principal.endswith("-writer") and topic == tenant + ".orders")
    unsupported = rule("User:*", "Read", "topic", "*")
    for pair in ([deny, unsupported], [unsupported, deny]):
        invalid(allow, pair, reader, "Read", "topic", "blue.orders")
    review = script("evidence-review")["review"]
    copies = rows("copy-register.csv")
    invalid(review, copies + copies[:1])
    for i, row in enumerate(copies):
        assert row["copy"] + ": missing row" in review(copies[:i] + copies[i+1:])
    ledger = rows("rotation-events.csv")
    rotation = script("rotation-review")
    check = rotation["continuity"]
    assert check(ledger) == check(ledger[::-1]) == 13
    for i, row in enumerate(ledger):
        sent = int(row["sent_s"])
        invalid(check, ledger[:i] + ledger[i+1:])
        invalid(check, ledger + [row])
        for field, value in [("event_id", "E99"), ("writer", "other"),
                             ("sent_s", str(sent + 1)), ("ack_s", str(sent + 3)),
                             ("received_s", str(sent + 6))]:
            invalid(check, ledger[:i] + [dict(row, **{field: value})] + ledger[i+1:])
    for i, field, value in [(6, "received_s", "60"), (7, "event_id", "E07"),
                            (1, "sent_s", "1_0"), (7, "ack_s", "73"), (7, "received_s", "76")]:
        invalid(check, ledger[:i] + [dict(ledger[i], **{field: value})] + ledger[i+1:])
    good = ("authentication-failed", "closed-confirmed", "authenticated",
            "acknowledged-and-received", "topic-denied")
    assert not rotation["review"](*good[:3], "acknowledged", good[-1])
    for labels in product(*[(v, "unknown", "timeout") for v in good]):
        assert rotation["review"](*labels) == (labels == good)


def performance():
    w = script("workload-profile")
    assert output("workload-profile").endswith("Phase decision: HOLD | failed latency limits: burst\n")
    for bad_count in (True, 1.0, 0, -1):
        invalid(w["score"], [(1, 1, 1)], bad_count)
    assert w["score"](iter([(50, 200, 1)]), 1) == (50, 200, "PASS")
    rng = random.Random(49)
    for _ in range(500):
        sample = sorted(rng.randrange(300) for _ in range(rng.randint(1, 500)))
        assert w["p99"](list(Counter(sample).items())) == sample[-(len(sample)//100 + 1)]
    for ack, end, status in [(50, 200, "PASS"), (51, 200, "HOLD"), (50, 201, "HOLD")]:
        assert w["score"]([(ack, end, 1)], 1)[2] == status
    assert w["payload_bytes"](6000000, w["SIZES"]) == 13200000 * 1024
    for n in range(100, 10001, 100):
        expanded = [size for size, pct in w["SIZES"] for _ in range(n * pct // 100)]
        assert len(expanded) == n and sum(expanded) == w["payload_bytes"](n, w["SIZES"])
    for n, mix in [(0, w["SIZES"]), (1, w["SIZES"]), (100, [(1024, 99)])]:
        invalid(w["payload_bytes"], n, mix)
    b = script("batch-compression")
    for structured in (True, False):
        parts = b["corpus"](structured)
        assert len(parts) == 12
        assert Counter(len(v) for part in parts for v in part) == {1024: 960, 4096: 180, 16384: 60}
        if structured:
            assert all(json.loads(v)["order"] == i + 12*j for i, part in enumerate(parts)
                       for j, v in enumerate(part))
        for limit, expected in [(16384, 204), (65536, 48)]:
            blocks = [block for part in parts for block in b["chunks"](part, limit)]
            assert len(blocks) == expected and max(map(len, blocks)) <= limit
            assert b"".join(blocks) == b"".join(v for part in parts for v in part)
            assert all(gzip.decompress(gzip.compress(x, compresslevel=6)) == x for x in blocks)
    print(output("batch-compression"), end="")


if __name__ == "__main__":
    examples()
    maintenance()
    identity()
    performance()
    print("041–050 offline checks passed")
