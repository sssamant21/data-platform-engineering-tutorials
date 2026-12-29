#!/usr/bin/env python3
"""Phase 5: inventory chapter lab signals without asserting runtime certification."""
from __future__ import annotations
import argparse
import csv
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from runtime_coverage import batch_guide
from validate_code_blocks import extract

CHAPTER = re.compile(r"^\d{3}[-_].*\.md$", re.I)
SHELL = {"bash", "sh", "shell", "console", "powershell"}
K8S = {"yaml", "yml"}
RISK = re.compile(r"\b(workspace\.sh\s+delete|kubectl\s+delete|helm\s+uninstall|kafka-topics(?:\.sh)?[^\n]*--delete|rm\s+-rf)\b", re.I)

def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path("kafka/edition-2"))
    p.add_argument("--output", type=Path, default=Path("kafka/qa/evidence/edition-2/chapter-certification-inventory.json"))
    args = p.parse_args()
    if not args.root.is_dir():
        p.error(f"missing root: {args.root}")
    chapters = sorted(f for f in args.root.rglob("*.md")
                      if CHAPTER.fullmatch(f.name)
                      and not any(part in {"qa", "evidence", "node_modules", ".git"} for part in f.parts))
    if [f.name[:3] for f in chapters] != [f"{n:03}" for n in range(1, 121)]:
        p.error("Expected exactly one Edition 2 chapter per number from 001 through 120")
    records = []
    for file in chapters:
        data = file.read_text(encoding="utf-8")
        blocks = list(extract(data))
        if any(unclosed for *_, unclosed in blocks):
            p.error(f"Unclosed fence in {file}")
        languages = [block[2] for block in blocks]
        records.append({
            "chapter": str(file.as_posix()),
            "fenced_blocks": len(languages),
            "shell_blocks": sum(x in SHELL for x in languages),
            "yaml_blocks": sum(x in K8S for x in languages),
            "has_lab_language": bool(re.search(r"\b(lab|hands.on|exercise|validation)\b", data, re.I)),
            "potentially_destructive_commands": any(RISK.search(b[3]) for b in blocks if b[2] in SHELL),
            "certification": "NOT_CERTIFIED",
            "runtime_evidence": None,
            "batch_guide": batch_guide(int(file.name[:3])),
            "notes": "Inventory only; requires mapped executable test and successful evidence."
        })
    counts = Counter(r["certification"] for r in records)
    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "method": "Read-only Markdown discovery; no chapter commands executed.",
        "chapter_count": len(records),
        "certification_counts": dict(counts),
        "runtime_certified_count": 0,
        "chapters": records
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    csv_path = args.output.with_suffix(".csv")
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]) if records else ["chapter", "certification"])
        writer.writeheader()
        writer.writerows(records)
    print(f"Chapter inventory: {len(records)} discovered, 0 runtime-certified by this scan.")
    print(f"Evidence: {args.output} and {csv_path}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
