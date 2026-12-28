"""Offline structural review of the Edition 2 checkout. Python 3.11+ and Bash."""
import json
import re
import subprocess
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

root = Path(__file__).resolve().parent
docs = {p.name: p.read_text(encoding="utf-8") for p in root.glob("*.md")}
chapters = sorted(n for n in docs if re.match(r"^\d{3}-", n))
stats = Counter()
issues = []


def require(test, label):
    if not test:
        issues.append(label)


def check_chapters():
    require(len(chapters) == 120, "expected 120 chapters")
    for name in ["MASTER-TOC.md", "VALIDATION.md"]:
        body = docs[name]
        if name == "VALIDATION.md":
            # Detailed reviews also link lessons, often in reverse batch order.
            sections = re.split(r"^## Chapter evidence[ \t]*$", body, flags=re.M)
            require(len(sections) == 2, "expected one Chapter evidence section")
            body = re.split(r"^## ", sections[-1], maxsplit=1, flags=re.M)[0]
        rows = re.findall(r"^\| .*?\]\((\d{3}-[^)]+\.md)\)", body, re.M)
        require(rows == chapters, name + " chapter sequence")
    for i, name in enumerate(chapters, 1):
        body = docs[name]
        number = f"{i:03}"
        require(name.startswith(number + "-"), name + " numbering")
        title = body.splitlines()[0]
        require(title.startswith("# Chapter " + number + " — "), name + " heading")
        require("[" + title.split(" — ", 1)[-1] + "](" + name + ")" in docs["MASTER-TOC.md"],
                name + " course title")
        require(f"MASTER-TOC.md#part-{(i+5)//6:02}" in body, name + " part")
        for neighbor in (i-2, i):
            if 0 <= neighbor < len(chapters):
                require("](" + chapters[neighbor] + ")" in body, name + " adjacent lesson")
        total = sum(map(int, re.findall(r"^## .*? (\d+) minutes", body, re.M)))
        require(f"**{total} minutes" in body, name + " session duration")
        stats["minutes"] += total


def check_docs():
    fence = re.compile(r"^```([^\n]*)\n(.*?)^```[ \t]*$", re.M | re.S)
    for name, body in docs.items():
        prose = fence.sub("", body)
        require(not re.search(r"^```", prose, re.M), name + " unmatched fence")
        for lang, block in fence.findall(body):
            if lang == "bash":
                subprocess.run(["bash", "-n"], input=block, text=True, check=True)
                stats["bash examples"] += 1
            elif lang == "json":
                json.loads(block)
            elif lang == "python":
                if block.startswith("    "):
                    block = "def inserted_example():\n" + block
                compile(block, name, "exec")
        for url in re.findall(r"\]\(([^)]+)\)", prose):
            if "://" in url:
                stats["external links inventoried"] += 1
                continue
            stats["local links"] += 1
            path, _, fragment = unquote(url).partition("#")
            target = root / (path or name)
            if not target.is_file():
                issues.append(name + " missing " + url)
            elif fragment:
                content = target.read_text(encoding="utf-8")
                heads = re.findall(r"^#+ (.*)", content, re.M)
                anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in heads}
                require(fragment in anchors or f'id="{fragment}"' in content, name + " " + url)


if __name__ == "__main__":
    check_chapters()
    check_docs()
    for path in root.iterdir():
        if path.suffix == ".py":
            compile(path.read_bytes(), str(path), "exec")
        elif path.suffix == ".sh":
            subprocess.run(["bash", "-n", str(path)], check=True)
        elif path.suffix in {".json", ".avsc"}:
            json.loads(path.read_bytes())
        elif path.suffix == ".jsonl":
            for row in path.read_bytes().splitlines():
                json.loads(row)
    if issues:
        raise SystemExit("\n".join(issues))
    print(len(chapters), "chapters", dict(stats))
