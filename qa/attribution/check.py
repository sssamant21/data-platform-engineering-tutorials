"""Validate provenance declarations for changes to published tutorial source."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import PurePosixPath
from urllib.parse import urlsplit

ROOTS = {"sql-tutorials", "postgresql", "mongodb-enterprise", "snowflake",
         "redis-enterprise", "kafka", "portal"}
POLICIES = {"portal/COPYRIGHT.md", "THIRD-PARTY-LICENSES.md", "README.md"}
RECORDS = "qa/attribution/reviews/"
NOTICE_NAME = re.compile(r"^(?:licen[cs]e|notice|copying|copyright)(?:[._-]|$)", re.I)
NOTICE_LINE = re.compile(r"(?:SPDX-License-Identifier:|SPDX-FileCopyrightText:|Copyright\s*(?:©|\(c\)|\d{4}))", re.I)


def git(*args):
    return subprocess.check_output(["git", *args])


def tree(ref):
    result = {}
    for line in git("ls-tree", "-r", "-z", ref).split(b"\0"):
        if not line:
            continue
        meta, path = line.split(b"\t", 1)
        mode, typ, oid = meta.decode().split()
        result[path.decode("utf-8")] = (mode, typ, oid)
    return result


def blob(entry):
    if entry[1] != "blob":
        raise ValueError("Non-blob material must be reviewed separately")
    return git("cat-file", "blob", entry[2])


def digest(entry):
    return hashlib.sha256(blob(entry)).hexdigest() if entry is not None else None


def scoped(path):
    return path in POLICIES or path.split("/")[0] in ROOTS or (
        "/" not in path and bool(NOTICE_NAME.match(path)))


def notice_lines(entry):
    if entry is None:
        return set()
    return {line.strip() for line in blob(entry).decode("utf-8", errors="ignore").splitlines()
            if NOTICE_LINE.search(line)}


def meaningful(x):
    return isinstance(x, str) and bool(x.strip()) and x.strip().lower() not in {
        "todo", "tbd", "unknown", "n/a", "pending", "none", "placeholder"}


def require_text(obj, keys, where, errors):
    for key in keys:
        if not meaningful(obj.get(key)):
            errors.append(f"{where}: missing meaningful {key}")


def url_ok(x):
    if not meaningful(x):
        return False
    try:
        u = urlsplit(x)
        return u.scheme in {"https", "http"} and bool(u.hostname) and not u.username and not u.password
    except ValueError:
        return False


def validate_source(source, where, current, errors, reuse):
    if not isinstance(source, dict):
        errors.append(f"{where}: source must be an object")
        return
    if not url_ok(source.get("url")):
        errors.append(f"{where}: source URL must be an HTTP(S) URL")
    require_text(source, ("revision", "material"), where, errors)
    if not reuse:
        return
    require_text(source, ("rights_holder", "terms", "evidence", "attribution",
                          "modifications"), where, errors)
    if source.get("basis") not in {"license", "permission", "public-domain", "legal-exception"}:
        errors.append(f"{where}: specific rights basis required; citation alone is insufficient")
    notices = source.get("notice_paths")
    if not isinstance(notices, list) or not all(isinstance(p, str) and p in current for p in notices):
        errors.append(f"{where}: notice_paths must list existing tracked files")
    elif not notices and not meaningful(source.get("no_notice_reason")):
        errors.append(f"{where}: explain why no notice file is required")


def review(base, head):
    before, current = tree(base), tree(head)
    changed = sorted(p for p in before.keys() | current.keys() if before.get(p) != current.get(p))
    errors = []
    required = {}
    for path in changed:
        if not scoped(path):
            continue
        old, new = before.get(path), current.get(path)
        if "/" not in path and NOTICE_NAME.match(path):
            errors.append(f"{path}: repository-wide license/notice changes require a separate owner-approved policy change")
        if new is None and path not in POLICIES and not NOTICE_NAME.match(PurePosixPath(path).name):
            if not notice_lines(old):
                continue
        if new is not None and new[0] not in {"100644", "100755"}:
            errors.append(f"{path}: unsupported file mode; review symlink/submodule separately")
            continue
        removed = notice_lines(old) - notice_lines(new)
        required[path] = {"path": path, "sha256": digest(new),
                          "notice_change": bool(removed or (old is not None and NOTICE_NAME.match(PurePosixPath(path).name)))}
    for policy in POLICIES:
        if policy not in current or current[policy][1] != "blob" or not blob(current[policy]).strip():
            errors.append(f"{policy}: required policy file missing or empty")
    records = {}
    for path in changed:
        if not path.startswith(RECORDS):
            continue
        if path in before or path not in current or not path.endswith(".json") or current[path][0] != "100644":
            errors.append(f"{path}: review evidence is append-only; add a new JSON record")
            continue
        try:
            record = json.loads(blob(current[path]))
            if not isinstance(record, dict) or record.get("schema") != 1:
                raise ValueError("expected schema 1 object")
            require_text(record, ("reviewer", "review_summary"), path, errors)
            if record.get("decision") != "approved":
                errors.append(f"{path}: declared review decision must be approved")
            items = record.get("items")
            if not isinstance(items, list) or not items:
                raise ValueError("items must be a nonempty list")
            for item in items:
                if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                    errors.append(f"{path}: invalid item")
                    continue
                p = item["path"]
                if p in records:
                    errors.append(f"{p}: duplicate review item")
                else:
                    records[p] = item
        except (ValueError, UnicodeError) as exc:
            errors.append(f"{path}: {exc}")
    for p, expected in required.items():
        item = records.get(p)
        if item is None:
            errors.append(f"{p}: missing new provenance review record")
            continue
        if "sha256" not in item or item["sha256"] != expected["sha256"]:
            errors.append(f"{p}: review digest does not match changed file (or deletion)")
        require_text(item, ("summary",), p, errors)
        if expected["notice_change"] and not meaningful(item.get("notice_change_reason")):
            errors.append(f"{p}: explain removed/changed copyright or license notices")
        kind = item.get("kind")
        sources = item.get("sources")
        if kind not in {"original", "reference-only", "third-party", "deletion"}:
            errors.append(f"{p}: invalid provenance kind")
        if (kind == "deletion") != (expected["sha256"] is None):
            errors.append(f"{p}: deletion kind must match actual deletion")
        if not isinstance(sources, list):
            errors.append(f"{p}: sources must be a list")
            continue
        if kind in {"reference-only", "third-party"} and not sources:
            errors.append(f"{p}: source details required")
        if kind in {"original", "deletion"} and sources:
            errors.append(f"{p}: use reference-only or third-party for source declarations")
        for i, source in enumerate(sources):
            validate_source(source, f"{p} source {i+1}", current, errors, kind == "third-party")
    for p in sorted(records.keys() - required.keys()):
        errors.append(f"{p}: record does not match a changed in-scope file")
    return {"base": base, "head": head, "scope": sorted(ROOTS), "tracked_scope_files": sum(map(scoped, current)),
            "required": list(required.values()), "reviewed": len(records), "errors": errors,
            "status": "FAIL" if errors else "PASS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--report")
    parser.add_argument("--inventory", action="store_true", help="List required review items without enforcing them")
    args = parser.parse_args()
    result = review(args.base, args.head)
    payload = json.dumps(result, indent=2, ensure_ascii=True)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as stream:
            stream.write(payload + "\n")
    print(payload)
    return 0 if args.inventory or not result["errors"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
