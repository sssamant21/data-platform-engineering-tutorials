"""Build the 100-chapter track in temporary storage and verify rendered navigation.

Requires mkdocs-material==9.6.23 and PyYAML. No deployment or database access.
"""
import re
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
    config = dict(site_name="PostgreSQL 18 for DBRE and SRE teams", theme={"name": "material"},
                  plugins=[], exclude_docs="!/templates/**", validation={"links": {"anchors": "warn"}},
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
    for i, (chapter, lab) in enumerate(zip(chapters, labs)):
        for index in (home, site / "MASTER-PLAN/index.html"):
            if not {chapter, lab} <= links[index]:
                raise ValueError((index, chapter))
        if chapter not in links[site / "PROGRESS/index.html"]:
            raise ValueError(chapter)
        needed = {home, lab, *chapters[max(0, i-1):i], *chapters[i+1:i+2]}
        if not needed <= links[chapter] or not {home, chapter} <= links[lab]:
            raise ValueError((chapter, lab))
    print(f"Verified 100 chapter/lab pairs and {count} local links across {len(pages)} pages.")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        work = Path(temp).resolve()
        build(work)
        check(work / "site")
