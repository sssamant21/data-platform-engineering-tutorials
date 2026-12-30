"""Build and audit a local Kafka preview in a new directory. Never deploys."""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import yaml
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
PORTAL = "https://sssamant21.github.io/data-platform-engineering-tutorials/"


def stage(base):
    docs = base / "docs"
    docs.mkdir(parents=True)
    nav = [{"Course home": "index.md"}, "MASTER-TOC.md", "CURRICULUM.md"]
    lessons = sorted(ROOT.glob("[0-9]*.md"))
    toc = (ROOT / "MASTER-TOC.md").read_text(encoding="utf-8")
    parts = re.findall(r"^## Part (\d+)\n\n\*\*(.+)\*\*", toc, re.M)
    if len(parts) != 20:
        raise ValueError("expected 20 parts")
    for number, title in parts:
        stop = int(number) * 6
        nav.append({number + " · " + title: [
            {p.stem[:3] + " · " + p.read_text(encoding="utf-8").splitlines()[0].split(" — ", 1)[1]: p.name}
            for p in lessons[stop-6:stop]]})
    nav.extend(["orders-release-decision.md", "MIGRATION.md", "VALIDATION.md"])
    nav.append({"All tutorials": PORTAL})
    files = subprocess.check_output(["git", "ls-files", "-z", "--", "."], cwd=ROOT)
    for name in files.decode().split("\0"):
        if not name:
            continue
        src = ROOT / name
        if src.is_symlink() or src.parent != ROOT:
            raise ValueError("review new source layout " + name)
        dest = docs / name
        if src.suffix == ".md":
            # Python-Markdown treats details contents as raw HTML by default.
            body = src.read_text(encoding="utf-8").replace("<details>", '<details markdown="1">')
            dest.write_text(body, encoding="utf-8")
        else:
            dest.write_bytes(src.read_bytes())
    cfg = dict(site_name="Kafka Edition 2 · Educational release", site_url=PORTAL + "kafka/",
               theme={"name": "material", "font": False, "features": ["content.code.copy"]},
               nav=nav, markdown_extensions=["tables", "attr_list", "md_in_html",
                   {"pymdownx.superfences": {"custom_fences": [
                       {"name": "mermaid", "class": "mermaid", "format": "MERMAID"}]}}])
    config = base / "mkdocs.yml"
    config.write_text(yaml.safe_dump(cfg, allow_unicode=True).replace(
        "format: MERMAID", "format: !!python/name:pymdownx.superfences.fence_code_format"), encoding="utf-8")
    subprocess.run([sys.executable, "-m", "mkdocs", "build", "--strict", "-f", str(config)], check=True)


def audit(base):
    site = base / "site"
    targets, links, stats = {}, [], Counter()
    chapter_urls = [PORTAL + "kafka/" + p.stem + "/" for p in sorted(ROOT.glob("[0-9]*.md"))]
    chapter_set = set(chapter_urls)
    for src in sorted((base / "docs").glob("*.md")):
        f = site / ("." if src.name == "index.md" else src.stem) / "index.html"
        html = f.read_text(encoding="utf-8")
        canonical = PORTAL + "kafka/" + f.relative_to(site).as_posix().removesuffix("index.html")
        if f'rel="canonical" href="{canonical}"' not in html:
            raise ValueError(f"wrong Pages route for {src.name}")
        # Check the generated menu separately from the lesson's own links.
        menu = BeautifulSoup(html[:html.index("<article")], "html.parser").select_one("nav.md-nav--primary")
        if menu is None:
            raise ValueError(f"missing primary navigation for {src.name}")
        routes = [urljoin(canonical, a["href"]) for a in menu.select("a[href]")]
        if [url for url in routes if url in chapter_set] != chapter_urls:
            raise ValueError(f"incomplete or out-of-order chapter menu for {src.name}")
        if PORTAL not in routes:
            raise ValueError(f"missing portal return link for {src.name}")
        stats["chapter menu links"] += len(chapter_urls)
        article = BeautifulSoup(html[html.index("<article"):html.index("</article>")], "html.parser")
        targets[f] = {t["id"] for t in article.select("[id]")}
        stats["pages"] += 1
        for a in article.select("a[href]"):
            if not a["href"].startswith("https:"):
                links.append((f, a["href"]))
        body = src.read_text(encoding="utf-8")
        prose = re.sub(r"^```.*?^```[ \t]*$", "", body, flags=re.M | re.S)
        # A preserved block count alone can hide altered commands and truncated table cells.
        blocks = re.findall(r"^```[^\n]*\n(.*?)^```[ \t]*$", body, re.M | re.S)
        for number, (original, rendered) in enumerate(
                zip(blocks, article.select("pre"), strict=True), 1):
            if original.rstrip("\n") != rendered.get_text().rstrip("\n"):
                raise ValueError(f"{src.name} changed code in block {number}")
        rows = [line for line in prose.splitlines()
                if line.startswith("|") and not re.match(r"^\|\s*:?-{2,}", line)]
        for number, (line, row) in enumerate(
                zip(rows, article.select("table tr"), strict=True), 1):
            cells = len(re.split(r"(?<!\\)\|", line.strip().strip("|")))
            if cells != len(row.find_all(["td", "th"], recursive=False)):
                raise ValueError(f"{src.name} changed table width in row {number}")
            stats["table rows"] += 1
        for tag, pattern in [("h1", "^# "), ("h2", "^## "), ("h3", "^### "),
                             ("table", r"^\|\s*:?-{2,}"), ("a[href]", r"\]\("),
                             ("details", "^<details"), ("pre", r"^```[a-z]")]:
            count = len(article.select(tag))
            if count != len(re.findall(pattern, body if tag == "pre" else prose, re.M)):
                raise ValueError(f"{src.name} rendered {tag} count")
            stats[tag] += count
    for f, link in links:
        url = urlsplit(urljoin("/" + f.relative_to(site).as_posix(), link))
        target = site / unquote(url.path).lstrip("/")
        if target.is_dir():
            target /= "index.html"
        if not target.is_file() or (url.fragment and unquote(url.fragment) not in targets.get(target, set())):
            raise ValueError(f"{f} broken link {link}")
        stats["local links"] += 1
        if target.suffix != ".html":
            if target.read_bytes() != (ROOT / target.name).read_bytes():
                raise ValueError(f"download changed {link}")
            stats["download links"] += 1
    expected = {site / src.stem / "index.html" for src in ROOT.glob("[0-9]*.md")}
    if len(expected) != 120 or not expected.issubset(targets) or site / "index.html" not in targets:
        raise ValueError("incomplete Kafka site")
    index = json.loads((site / "search/search_index.json").read_text(encoding="utf-8"))
    indexed = {site / unquote(urlsplit(doc["location"]).path) / "index.html" for doc in index["docs"]}
    if indexed != set(targets):
        raise ValueError(f"search coverage mismatch {indexed.symmetric_difference(targets)}")
    print(dict(stats))
    print(site / "index.html")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 preview-edition.py NEW_DIRECTORY")
    out = Path(sys.argv[1]).resolve()
    if out.exists() or out.is_relative_to(ROOT):
        raise SystemExit("Choose an unused directory outside the edition")
    out.mkdir(parents=True)
    stage(out)
    audit(out)
