"""Read a synthetic single-cluster inventory. No storage access or deletion actions."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re

FIELDS = "cluster artifact kind timeline depends_on expires_utc immutable_until_utc legal_hold verified offsite_verified evidence".split()
TOKEN = re.compile(r"[a-zA-Z0-9_-]{1,80}")
KINDS = {"full","incremental","logical","wal","history","key","target"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def utc(value):
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value), "Expected UTC seconds")
    return datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def review(stream, cluster, at, targets):
    now = utc(at)
    reader = csv.DictReader(stream, strict=True)
    require(reader.fieldnames == FIELDS and TOKEN.fullmatch(cluster), "Check header and cluster")
    rows, edges, roots = {}, {}, {}
    for r in reader:
        require(None not in r and None not in r.values(), "Malformed inventory row")
        name, kind = r["artifact"], r["kind"]
        require(r["cluster"] == cluster and TOKEN.fullmatch(name) and name not in rows,
                "Duplicate, invalid or foreign identifier")
        require(kind in KINDS and re.fullmatch(r"0|[1-9][0-9]*",r["timeline"]), "Check kind and timeline")
        require((kind in {"logical","key"}) == (r["timeline"]=="0"), "Missing or unexpected timeline")
        require(r["legal_hold"] in {"yes","no"} and r["verified"] == r["offsite_verified"] == "yes"
                and TOKEN.fullmatch(r["evidence"]), "Unknown hold or incomplete evidence: "+name)
        deps = r["depends_on"].split("|") if r["depends_on"] else []
        require(len(set(deps)) == len(deps), "Repeated dependency")
        rows[name], edges[name] = r, deps
        reasons = []
        if kind == "target":
            reasons.append("required target")
        if utc(r["expires_utc"]) > now:
            reasons.append("unexpired")
        if r["immutable_until_utc"] != "none" and utc(r["immutable_until_utc"]) > now:
            reasons.append("immutable")
        if r["legal_hold"] == "yes":
            reasons.append("legal hold")
        if reasons:
            roots[name] = reasons
    require(targets and set(targets) == {k for k,r in rows.items() if r["kind"]=="target"},
            "Expected recovery target set differs from inventory")
    for name, deps in edges.items():
        require(all(d in rows for d in deps), "Missing reference: "+name)
        kind, tl = rows[name]["kind"], rows[name]["timeline"]
        types = [rows[d]["kind"] for d in deps]
        parents = [d for d in deps if rows[d]["kind"] in {"full","incremental"}]
        require("target" not in types and ("key" in types or kind=="key"), "Invalid key or target link")
        require(len(parents) == int(kind in {"incremental","target"}), "Wrong base count: "+name)
        if kind in {"key","logical","wal","history"}:
            require(not deps if kind=="key" else set(types)=={"key"}, "Invalid leaf dependency")
        if kind in {"full","incremental","target"}:
            require("logical" not in types, "Logical export cannot supply physical recovery")
            if parents:
                require(int(rows[parents[0]]["timeline"])<=int(tl), "Later timeline as ancestor")
            require(any(rows[d]["kind"]=="wal" and rows[d]["timeline"]==tl for d in deps),
                    "Missing same-timeline WAL: "+name)
            if tl!="1":
                require(any(rows[d]["kind"]=="history" and rows[d]["timeline"]==tl for d in deps),
                        "Missing history: "+name)
            if parents and rows[parents[0]]["timeline"]!=tl:
                require(any(rows[d]["kind"]=="wal" and
                            rows[d]["timeline"]==rows[parents[0]]["timeline"] for d in deps),
                        "Missing parent timeline WAL: "+name)
    active, done = set(), set()

    def visit(node):
        require(node not in active, "Dependency cycle")
        if node not in done:
            active.add(node)
            for dep in edges[node]:
                visit(dep)
            active.remove(node)
            done.add(node)

    for name in rows:
        visit(name)
    protected = dict(roots)
    stack = list(roots)
    while stack:
        name = stack.pop()
        for dep in edges[name]:
            if dep not in protected:
                protected[dep] = ["required by "+name]
                stack.append(dep)
    return {"mode":"dry-run", "protected":protected,
            "manual_review_only":sorted(set(rows)-set(protected)),
            "deletion_authorized":False}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inventory", type=Path)
    p.add_argument("--cluster", required=True)
    p.add_argument("--at", required=True)
    p.add_argument("--target", action="append", required=True)
    args = p.parse_args()
    try:
        with args.inventory.open(encoding="utf-8-sig",newline="") as stream:
            result = review(stream,args.cluster,args.at,args.target)
        print(json.dumps(result,indent=2))
    except (OSError,ValueError,csv.Error,RecursionError) as exc:
        p.error(str(exc))
