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


def check_consistency():
    import csv
    from collections import defaultdict

    toc = docs["MASTER-TOC.md"]
    durations = []
    inventory = defaultdict(list)
    for i, name in enumerate(chapters, 1):
        body = docs[name]
        header, footer = body.splitlines()[2], body.strip().splitlines()[-1]
        require(f"[Master contents](MASTER-TOC.md#part-{(i+5)//6:02})" in header,
                name + " part navigation")
        if i > 1:
            require(header.startswith(f"[Previous · {i-1:03}]({chapters[i-2]})"), name + " previous")
        if i < len(chapters):
            title = docs[chapters[i]].splitlines()[0].split(" — ", 1)[-1]
            require(footer.endswith(f"[Next · {i+1:03}, {title}]({chapters[i]})"), name + " next")
        else:
            require(footer.endswith(f"[Return to the first lesson]({chapters[0]})"), name + " restart")
        sections = re.findall(r"^## (\d+)\. .*? (\d+) minutes", body, re.M)
        require([int(n) for n, _ in sections] == list(range(1, len(sections)+1)),
                name + " timed sequence")
        stats["timed sections"] += len(sections)
        durations.append(sum(int(t) for _, t in sections))
        for link in re.findall(r"\]\((https?://[^)]+)\)", body):
            inventory[link].append(name[:3])

    require(durations == [90 if i in (6, 12, 18, 24, 30, 36, 120) else 60
                          for i in range(1, 121)], "curriculum duration mismatch")
    for n in range(1, 21):
        require(f"| [{n:02}](#part-{n:02}) | {6*n-5:03}–{6*n:03} |" in toc,
                f"part {n} range")
    old = re.findall(r"\[(\d{3})\]\(https://", docs["MIGRATION.md"])
    require(sorted(map(int, old)) == list(range(1, 121)), "Edition 1 mapping")
    with (root / "external-links.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    require(len(rows) == len(inventory) and {r["url"] for r in rows} == set(inventory),
            "external destination inventory")
    for row in rows:
        occurrences = inventory[row["url"]]
        require(row["chapters"].split() == occurrences and int(row["occurrences"]) == len(occurrences),
                "link count or chapter mismatch " + row["url"])
    mapped = set()
    points, locators = set(), set()
    batches = Counter()
    with (root / "source-review.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            name = row["chapter"]
            require(name in chapters and "](" + row["chapter_source"] + ")" in docs[name],
                    name + " unlinked source " + row["chapter_source"])
            require(row["reviewed_point"].strip() and row["find_in_source"].strip(),
                    name + " missing review point or locator")
            point = (name, " ".join(row["reviewed_point"].split()).casefold())
            locator = (name, row["chapter_source"], " ".join(row["find_in_source"].split()).casefold())
            require(point not in points, f"duplicate teaching point {point}")
            require(locator not in locators, f"reused source locator {locator}")
            points.add(point)
            locators.add(locator)
            batches[(int(name[:3]) - 1) // 10] += 1
            mapped.add((name[:3], row["chapter_source"]))
            stats["source records"] += 1
    expected = {(number, url) for url, numbers in inventory.items() for number in numbers}
    require(mapped == expected, f"source coverage mismatch {sorted(mapped ^ expected)}")

    tracker = docs["VALIDATION.md"]
    summary = (f"maps {len(points)} points across {len(chapters)} chapters to "
               f"{len(inventory)} distinct sources")
    require(summary in tracker and f"all {len(expected)} distinct chapter and URL pairs" in tracker,
            "stale reference totals in VALIDATION.md")
    for start in range(1, 121, 10):
        label = f"Chapters {start:03}–{start+9:03}"
        count = batches[(start - 1) // 10]
        pairs = sum(start <= int(number) < start + 10 for number, _ in expected)
        pattern = (rf"^{label} (?:now )?have {count} mapped points "
                   rf"(?:across|covering) (?:all )?{pairs} chapter and reference pairs[.]")
        require(re.search(pattern, tracker, re.M), f"stale reference totals for {label}")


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
    check_consistency()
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
