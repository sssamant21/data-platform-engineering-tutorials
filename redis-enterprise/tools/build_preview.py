"""Build a private static preview into a new directory. No deploy step."""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import yaml
from validate_tutorials import ROOT, CHAPTERS, audit


def page_text(source):
    """Nest chapter headings under the title, preserving every fenced example."""
    output = []
    fenced = False
    offset = 0
    for line in source.splitlines(keepends=True):
        if line.startswith("```"):
            fenced = not fenced
        if not fenced and output and line.startswith("#"):
            if line.startswith("# "):
                offset = 1
            if offset and not line.startswith("######"):
                line = "#" + line
        output.append(line)
    return "".join(output)


def build(destination):
    audit()
    if destination.exists() or destination.is_relative_to(ROOT):
        raise SystemExit("Choose a new output directory outside redis-enterprise")
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work) / "docs"
        stage.mkdir()
        parts = {}
        for path in ROOT.glob("*.md"):
            source = path.read_text(encoding="utf-8")
            if path in CHAPTERS:
                source = page_text(source)
            (stage / path.name).write_text(source, encoding="utf-8")
        for path in CHAPTERS:
            source = path.read_text(encoding="utf-8")
            part = re.search(r"^\*\*Part:\*\* (.+)", source, re.M)[1].rstrip(chr(92))
            title = source.splitlines()[0].removeprefix("# Chapter ").replace("`", "")
            parts.setdefault(part, []).append({title: path.name})
        nav = [{"Start": "README.md"}, {"Curriculum": "MASTER-LAYOUT.md"}]
        nav.extend({part: entries} for part, entries in parts.items())
        nav.extend([{"Status": "STATUS.md"}, {"Review": "REVIEW.md"}])
        config = dict(site_name="Redis Enterprise Production Engineering",
                      docs_dir="docs", site_dir=str(destination), nav=nav,
                      theme=dict(name="material", features=["navigation.footer", "content.code.copy"]),
                      markdown_extensions=["tables", "pymdownx.superfences"])
        cfg = Path(work) / "mkdocs.yml"
        cfg.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")
        subprocess.run([sys.executable, "-m", "mkdocs", "build", "--strict", "-f", str(cfg)],
                       check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    build(parser.parse_args().destination.resolve())
