"""Build the 100-chapter track in temporary storage and verify rendered navigation.

Requires mkdocs-material==9.6.23 and PyYAML. An optional output directory receives the verified site.
"""
import argparse
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[1]
OTHER = ("dbre-responsibility-for-postgresql", "postgresql-dbre-sre-enterprise-learning-path")
SOURCE = "https://github.com/sssamant21/data-platform-engineering-tutorials/blob/main/postgresql/"


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = set()
        self.links = []
        self.content = False
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article":
            self.content = True
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if self.content and tag in ("a", "img"):
            url = attrs.get("href") or attrs.get("src")
            if url:
                self.links.append(url)

    def handle_endtag(self, tag):
        if tag == "article":
            self.content = False


def build(work):
    docs = work / "docs"
    shutil.copytree(ROOT, docs, ignore=shutil.ignore_patterns(*OTHER, "__pycache__", ".*", "venv"))
    for file in docs.glob("*.md"):
        text = file.read_text(encoding="utf-8")
        for track in OTHER:
            target = track + "/README.md"
            if not (ROOT / target).is_file():
                raise ValueError(target)
            text = text.replace(f"]({target})", f"]({SOURCE}{target})")
        file.write_text(text, encoding="utf-8")
    # MkDocs excludes templates by default, including the Chapter 030 report.
    nav = [{"Course index": "README.md"}, {"000 · PostgreSQL fundamentals": "fundamentals.md"},
           {"Module guide": "MASTER-PLAN.md"},
           {"Validation tracker": "PROGRESS.md"}, {"Reference review": "REFERENCE-REVIEW.md"}]
    chapters = sorted((docs / "chapters").glob("*.md"))
    labs = sorted((docs / "labs").glob("*.md"))
    modules = [line[3:] for line in (docs / "README.md").read_text(encoding="utf-8").splitlines()
               if line.startswith("## ") and line[3:5].isdigit()]
    if len(modules) != 20 or len(chapters) != 100 or len(labs) != 100:
        raise ValueError("Incomplete course navigation")
    for i, module in enumerate(modules):
        entries = []
        for j in range(i * 5, i * 5 + 5):
            lesson = chapters[j]
            title = lesson.read_text(encoding="utf-8").splitlines()[0].split(" — ", 1)[1]
            entries.append({f"{j+1:03} · {title}": lesson.relative_to(docs).as_posix()})
            entries.append({f"Lab {j+1:03}": labs[j].relative_to(docs).as_posix()})
        nav.append({module: entries})
    config = dict(nav=nav, site_url="https://sssamant21.github.io/data-platform-engineering-tutorials/postgresql/",
                  site_name="PostgreSQL 18 for DBRE and SRE teams", theme={"name": "material"},
                  plugins=["search"], exclude_docs="!/templates/**", validation={"links": {"anchors": "warn"}},
                  markdown_extensions=["tables", "fenced_code", "sane_lists"])
    (work / "mkdocs.yml").write_text(yaml.safe_dump(config), encoding="utf-8")
    subprocess.run([sys.executable, "-m", "mkdocs", "build", "--strict"], cwd=work, check=True)


def check(site):
    pages = {file: Page(file) for file in site.rglob("index.html")}
    links = {file: set() for file in pages}
    count = 0
    for file, page in pages.items():
        for link in page.links:
            url = urlsplit(link)
            if url.scheme or url.netloc:
                continue
            dest = (file.parent / unquote(url.path)).resolve() if url.path else file
            if dest.is_dir():
                dest /= "index.html"
            if not dest.is_relative_to(site) or not dest.is_file():
                raise ValueError((file, link))
            if url.fragment and dest in pages and unquote(url.fragment) not in pages[dest].ids:
                raise ValueError((file, link))
            links[file].add(dest)
            count += 1
    home = site / "index.html"
    chapters, labs = [sorted((site / folder).glob("[0-9][0-9][0-9]-*/index.html"))
                      for folder in ("chapters", "labs")]
    for group in (chapters, labs):
        if [p.parent.name[:3] for p in group] != [f"{n:03}" for n in range(1, 101)]:
            raise ValueError("Expected exactly one page for each number from 001 through 100")
    intro = site / "fundamentals/index.html"
    guide = site / "MASTER-PLAN/index.html"
    if site / "diagrams/booking-architecture.svg" not in links[intro] or chapters[1] not in links[intro]:
        raise ValueError("Missing introductory architecture diagram or Chapter 002 link")
    for origin in (home, guide, chapters[0]):
        if intro not in links[origin] or origin not in links[intro]:
            raise ValueError(("Missing fundamentals navigation", origin))
    for i, (chapter, lab) in enumerate(zip(chapters, labs)):
        for index in (home, site / "MASTER-PLAN/index.html"):
            if not {chapter, lab} <= links[index]:
                raise ValueError((index, chapter))
        if chapter not in links[site / "PROGRESS/index.html"]:
            raise ValueError(chapter)
        needed = {home, lab, *chapters[max(0, i-1):i], *chapters[i+1:i+2]}
        if not needed <= links[chapter] or not {home, chapter} <= links[lab]:
            raise ValueError((chapter, lab))
    print(f"Verified Chapter 000, 100 chapter/lab pairs and {count} local links across {len(pages)} pages.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path, help="New destination for the verified site")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        work = Path(temp).resolve()
        build(work)
        check(work / "site")
        if args.output:
            shutil.copytree(work / "site", args.output)
