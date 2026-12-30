"""Build an opt-in device check for the published reading pages."""
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile


def build_check(root, courses):
    output = root / "device-check"
    output.mkdir(exist_ok=True)
    source = Path(__file__).parent
    revision = sha256()
    for name, target in (("device.html", "index.html"), ("device.js", "device.js")):
        copyfile(source / name, output / target)
        revision.update((source / name).read_bytes())

    def route(path):
        return path.relative_to(root).as_posix().removesuffix("index.html")

    pages = []
    examples = {}
    titles = {"sql-tutorials": "SQL Engineering", "postgresql": "PostgreSQL",
              "mongodb-enterprise": "MongoDB Enterprise", "redis-enterprise": "Redis Enterprise",
              "snowflake": "Snowflake", "kafka": "Apache Kafka"}
    for course in courses:
        for path in sorted((root / course).glob("*/**/index.html")):
            html = path.read_text(encoding="utf-8")
            revision.update(route(path).encode())
            revision.update(html.encode())
            diagrams = html.count('<pre class="mermaid">')
            tables = html.count("<table")
            code = html.count("<pre") - diagrams
            pages.append(dict(path=route(path), tables=tables, code=code, diagrams=diagrams))
            if diagrams or (tables and code and path.parent.name[:1].isdigit()):
                name = titles.get(course, course)
                if diagrams or name not in examples:
                    examples[name] = route(path)
    targets = sorted(route(p) for p in root.rglob("*") if p.is_file() and output not in p.parents)
    manifest = dict(version=revision.hexdigest()[:16], pages=pages, targets=targets, examples=examples)
    (output / "pages.json").write_text(json.dumps(manifest), encoding="utf-8")
    print(f"Prepared device checks for {len(pages)} reading pages")
