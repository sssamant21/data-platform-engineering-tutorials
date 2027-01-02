"""Verify direct policy links in a generated tutorial website."""
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import urljoin, urlsplit

REPOSITORY = "data-platform-engineering-tutorials"
ORIGIN = f"https://sssamant21.github.io/{REPOSITORY}/"
POLICY_URL = ORIGIN + "copyright.html"
BASELINE = Path(__file__).with_name("policy_routes.txt")


class Anchors(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.hrefs = []
        self.base = None
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "base" and self.base is None:
            self.base = attributes.get("href")
        if tag == "a" and attributes.get("href") and "hidden" not in attributes:
            self.hrefs.append(attributes["href"])


def page_url(path):
    return ORIGIN + path.removesuffix("index.html") if path.endswith("/index.html") or path == "index.html" else ORIGIN + path


def policy_link(text, path):
    parser = Anchors(text)
    base = page_url(path)
    if parser.base:
        base = urljoin(base, parser.base)
    # A real anchor to this exact published policy, not an external lookalike or text in a code block.
    for href in parser.hrefs:
        try:
            target = urlsplit(urljoin(base, href))
            if target._replace(query="", fragment="").geturl() == POLICY_URL:
                return True
        except ValueError:
            continue
    return False


def safe_path(root, path):
    item = root / path
    if not item.resolve().is_relative_to(root.resolve()) or item.suffix != ".html":
        raise ValueError(f"Invalid local reading route: {path}")
    return item


def baseline_paths():
    rows = [x.strip() for x in BASELINE.read_text(encoding="utf-8").splitlines()
            if x.strip() and not x.startswith("#")]
    if not rows or len(rows) != len(set(rows)):
        raise ValueError("Empty or duplicate baseline reading routes")
    return set(rows)


def check(root, expected=None):
    root = root.resolve()
    expected = baseline_paths() if expected is None else set(expected)
    routes = expected | discovered(root)
    errors = []
    policy = root / "copyright.html"
    if not policy.is_file() or not policy.stat().st_size:
        errors.append("Missing or empty root policy: copyright.html")
    for path in sorted(routes):
        try:
            page = safe_path(root, path)
            if not page.is_file():
                errors.append(f"Missing reading page: {path}")
            elif not policy_link(page.read_text(encoding="utf-8"), path):
                errors.append(f"Missing direct policy link: {path}")
        except (OSError, UnicodeError, ValueError) as exc:
            errors.append(f"{path}: {exc}")
    return {"baseline": len(expected), "checked_reading_pages": len(routes),
            "policy_exists": policy.is_file() and policy.stat().st_size > 0,
            "errors": errors, "pass": not errors}


def discovered(root):
    courses = ("sql-tutorials", "postgresql", "mongodb-enterprise", "snowflake",
               "redis-enterprise", "kafka")
    return {"index.html", *(f"{course}/index.html" for course in courses)} | {
        p.relative_to(root).as_posix() for course in courses
        for p in (root / course).rglob("index.html") if p.is_file()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = check(args.site)
    rendered = json.dumps(report, indent=2) + "\n"
    print(rendered, end="")
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered, encoding="utf-8")
    raise SystemExit(0 if report["pass"] else 1)


if __name__ == "__main__":
    main()
