"""Offline audit for the Redis Enterprise track. Python 3.10+."""
import argparse
import collections
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BLOCK = re.compile(r"^``` *(\w*) *\n(.*?)^``` *$", re.M | re.S)
LINK = re.compile(r"\]\(([^)]+)\)")
CHAPTERS = sorted(ROOT.glob("[0-9][0-9]-*.md"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(extended=False):
    if extended:
        import yaml

    require([int(p.name[:2]) for p in CHAPTERS] == list(range(1, 81)), "Chapter sequence")
    docs = {p.name: p.read_text(encoding="utf-8") for p in ROOT.glob("*.md")}
    layout = docs["MASTER-LAYOUT.md"]
    groups = re.split(r"^## (Part \d+ — .+)$", layout, flags=re.M)
    require(len(groups) == 27, "Expected 13 curriculum parts")
    entries = []
    for i in range(1, len(groups), 2):
        part = groups[i]
        require(part.startswith(f"Part {i//2 + 1} — "), part)
        for number, title, target in re.findall(
                r"^\| (\d\d) \| \[(.+?)\]\((.+?)\) \| Reviewed \|$", groups[i+1], re.M):
            entries.append((part, number, title, target))
    require(len(entries) == 80, "Curriculum rows")
    counts = collections.Counter()
    sections = local = 0
    external = set()
    for name, doc in docs.items():
        prose = BLOCK.sub("", doc)
        require("```" not in prose, f"Unmatched fence in {name}")
        for link in LINK.findall(prose):
            if link.startswith(("https://", "http://")):
                if name[:2].isdigit():
                    external.add(link)
                continue
            file, _, fragment = link.partition("#")
            target = (ROOT / (file or name)).resolve()
            require(target.parent == ROOT and target.name in docs, f"{name} -> {link}")
            if fragment:
                headings = re.findall(r"^#+ (.+)$", BLOCK.sub("", docs[target.name]), re.M)
                ids = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
                require(fragment in ids, f"{name} -> {link}")
            local += 1

    for i, (path, entry) in enumerate(zip(CHAPTERS, entries)):
        part, number, title, target = entry
        doc = docs[path.name]
        prose = BLOCK.sub("", doc)
        require(target == path.name and number == path.name[:2], target)
        require(doc.splitlines()[0] == f"# Chapter {number} — {title}", title)
        require(f"**Part:** {part}"+chr(92)+"\n" in doc, f"{number} part")
        require("**Status:** Static review complete, live validation pending" in doc, number)
        links = LINK.findall(prose.splitlines()[2])
        neighbors = [p.name for j, p in enumerate(CHAPTERS) if abs(i-j) == 1]
        require(set(neighbors + ["MASTER-LAYOUT.md"]) <= set(links), f"{number} navigation")
        nums = list(map(int, re.findall(r"^#+ (\d+)\. ", prose, re.M)))
        require(nums and nums == list(range(1, len(nums)+1)), f"{number} sections")
        sections += len(nums)
        require("references" in prose.lower() and "](https://" in prose, f"{number} sources")
        for language, code in BLOCK.findall(doc):
            counts[language] += 1
            if language in {"redis", "bash", "powershell", "lua", "python"}:
                require(not re.search(r"(?im)^\s*flush(?:all|db)\b", code), f"{number} flush")
            if language == "python":
                compile(code, path.name, "exec")
            elif language == "json":
                json.loads(code)
            elif extended and language == "bash":
                subprocess.run(["bash", "-n"], input=code, text=True, check=True)
            elif extended and language == "yaml":
                list(yaml.safe_load_all(code))
    print(f"80 chapters, 13 parts, {sections} sections, {local} local links, "
          f"{len(external)} distinct external chapter links (count only)")
    print("Fence inventory:", dict(sorted(counts.items())))
    print("Checked structure, navigation, Python compilation and JSON parsing.")
    if extended:
        print("Checked Bash syntax and YAML parsing.")


def cache_lab():
    """Only run on a trusted checkout. Executes two reviewed Chapter 12 examples."""
    doc = CHAPTERS[11].read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        for section, filename, marker in [(38, "cache_aside.py", "class CacheAside:"),
                                          (49, "cache_lab.py", "def run_offline():")]:
            body = re.split(rf"^## {section}\. ", doc, flags=re.M)[1]
            body = re.split(r"^##? ", body, flags=re.M)[0]
            snippets = [s for lang, s in BLOCK.findall(body) if lang == "python"]
            require(len(snippets) == 1 and marker in snippets[0], filename)
            (Path(tmp) / filename).write_text(snippets[0], encoding="utf-8")
        subprocess.run([sys.executable, "-ES", "cache_lab.py"], cwd=tmp, timeout=30, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extended", action="store_true", help="Requires Bash and PyYAML")
    parser.add_argument("--cache-lab", action="store_true", help="Execute trusted offline Chapter 12 lab")
    args = parser.parse_args()
    audit(args.extended)
    if args.cache_lab:
        cache_lab()
