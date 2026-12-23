"""Run the temporary index design exercise in one authenticated Chapter 004 session."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
S = runpy.run_path(str(HERE / "027-plan-summary.py"))
SQL = HERE.parent / "labs" / "sql"
PK = {"ch032_orders_pkey"}
NARROW = PK | {"tenant_time", "open_time", "folded_email"}
FINAL = NARROW - {"tenant_time"} | {"cover_time"}
INVENTORY = {"initial": PK, "narrow_inventory": NARROW, "final_inventory": FINAL}
ORDER = ("truth initial baseline composite time_only open_before literal_open literal_closed "
         "custom generic raw_email lower_before lower_after narrow narrow_inventory cover "
         "vacuumed extra_id final_inventory cleanup").split()


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def inventory(name, data):
    check(isinstance(data, dict) and set(data) == INVENTORY[name], "Unexpected index set")
    for index, row in data.items():
        size, valid, ready, live, keys, attrs, definition = row
        expected = 1 if index in PK | {"folded_email"} else 2
        check(type(size) is int and size > 0 and valid is ready is live is True
              and keys == expected and attrs == expected + (index == "cover_time")
              and isinstance(definition, str) and "USING btree" in definition,
              "Invalid index state or key/payload count")
    return data


def plan(name, raw):
    result = S["parse"](raw)
    top = json.loads(raw)[0]["Plan"]
    expected = {"raw_email": 0, "lower_before": 50, "lower_after": 50}.get(name, 20)
    check(top.get("Actual Loops") == 1 and top.get("Actual Rows") == expected
          and result["execution_time_ms"] is not None
          and "Local Hit Blocks" in top and "Local Read Blocks" in top, "Missing or wrong plan evidence")
    allowed = set(PK)
    for marker, index in (("composite","tenant_time"), ("literal_open","open_time"),
                          ("lower_after","folded_email")):
        if ORDER.index(name) >= ORDER.index(marker):
            allowed.add(index)
    if ORDER.index(name) >= ORDER.index("cover"):
        allowed = FINAL
    details = []
    stack = [top]
    while stack:
        node = stack.pop()
        idx = node.get("Index Name")
        if idx:
            check(idx in allowed, "Unknown index")
            check(idx != "open_time" or name in ("literal_open", "custom"),
                  "Unexpected partial index selection")
        item = {"node": node["Node Type"], "index": idx}
        if node["Node Type"] == "Index Only Scan":
            item["heap_fetches"] = S["count"](node["Heap Fetches"], "Heap Fetches")
        details.append(item)
        stack.extend(reversed(node.get("Plans", [])))
    return {"access": details, "plan": result}


def verify(output):
    lines = iter(output.splitlines())
    check(next(lines, "") == "1", "Session guard failed")
    results = {}
    for i, name in enumerate(ORDER):
        if i == 0:
            check(next(lines, "") == name, "Missing first marker")
        if name == "cleanup":
            check(list(lines) == ["t"], "Cleanup not confirmed")
            results[name] = True
            break
        block = []
        for line in lines:
            if line == ORDER[i+1]:
                break
            block.append(line)
        else:
            raise ValueError("Incomplete evidence after " + name)
        raw = "\n".join(block)
        if name == "truth":
            truth = json.loads(raw)
            check(len(truth) == 6 and truth[:5] == [100000, 100, 553, 0, 50]
                  and type(truth[5]) is int and truth[5] > 0, "Fixture mismatch")
            results[name] = truth
        elif name in INVENTORY:
            results[name] = inventory(name, json.loads(raw, object_pairs_hook=S["unique_pairs"]))
        else:
            results[name] = plan(name, raw)
    return results


def main():
    root = Path(os.environ["PG_LAB_ROOT"])
    H["guard"](root)
    H["check_client"](root)
    start = H["admin_start"](root)
    directory = Path(tempfile.mkdtemp(prefix="evidence-032-", dir=root))
    print("Private evidence directory", directory, flush=True)
    role = "lab_admin"
    gate = ("SELECT 1 / CASE WHEN " + H["predicate"](root, role)
            + f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
            + " THEN 1 ELSE 0 END;")
    args = H["args_for"](root, role) + ["-c", gate]
    for step in ("setup", "investigate", "cleanup"):
        args += ["-f", str(SQL / ("032-" + step + ".sql"))]
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = "ch032-index-design"
    env["PGOPTIONS"] += " -c statement_timeout=30s -c lock_timeout=500ms -c transaction_timeout=60s"
    try:
        p = subprocess.run(args, env=env, capture_output=True, timeout=150)
    except subprocess.TimeoutExpired as exc:
        H["private_write"](directory / "timeout.stdout", exc.stdout or b"")
        H["private_write"](directory / "timeout.stderr", exc.stderr or b"")
        raise
    H["private_write"](directory / "run.stdout", p.stdout)
    H["private_write"](directory / "run.stderr", p.stderr)
    check(p.returncode == 0 and not p.stderr.strip(), "Inspect psql diagnostics")
    results = verify(p.stdout.decode("utf-8"))
    H["private_write"](directory / "verified.json", json.dumps(
        {"start": start, "role": role, "results": results}, indent=2, allow_nan=False).encode())
    print("Evidence checks passed. Review the plans and index definitions.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        raise SystemExit("Run unverified. Check the lab, client and any private evidence.")
