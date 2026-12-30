"""Render course homepages from the library and existing MkDocs headings."""
from pathlib import Path
import re

from bs4 import BeautifulSoup
from jinja2 import Environment, FileSystemLoader, StrictUndefined

HERE = Path(__file__).resolve().parent
TEMPLATE = Environment(loader=FileSystemLoader(HERE), autoescape=True,
                       undefined=StrictUndefined).get_template("course.html")
CSS = (HERE / "course.css").read_text(encoding="utf-8")
# Opening lesson, course index and progress page. Keep all paths relative.
LINKS = {
    "sql-tutorials": ("part-01-fundamentals/001-introduction-to-sql", "MASTER-TOC", "STATUS-TRACKER"),
    "postgresql": ("fundamentals", "MASTER-PLAN", "PROGRESS"),
    "mongodb-enterprise": ("01-mongodb-enterprise-fundamentals", "MASTER-LAYOUT", "STATUS"),
    "snowflake": ("01-snowflake-fundamentals", "MASTER-LAYOUT", "STATUS"),
    "redis-enterprise": ("01-redis-enterprise-fundamentals-architecture", "MASTER-LAYOUT", "STATUS"),
    "kafka": ("001-what-is-apache-kafka", "MASTER-TOC", "VALIDATION"),
}


def render(html, directory, library, back):
    course = directory.name
    start, outline, status = LINKS[course]
    for route in LINKS[course]:
        if not (directory / route / "index.html").is_file():
            raise ValueError(f"Missing homepage destination {course}/{route}")

    # Preserve MkDocs' existing heading text and fragment. Keep the rest of the
    # article, menus, search configuration and footer byte-for-byte intact.
    heading = re.search(r'<h1 id="([^"]+)">([^<]+)</h1>', html)
    main = '<main class="md-main" data-md-component="main">'
    if not heading or html.count(main) != 1 or html.count("</head>") != 1:
        raise ValueError(f"Unexpected homepage template for {course}")
    card = library.select_one(f'a.card[href="{course}/"]')
    name = card.h3.get_text(strip=True)
    original = heading[2]
    if not original.startswith(name):
        raise ValueError(f"Check library and homepage titles for {course}")
    first = start.split("/")[-1].split("-")[0] if course != "postgresql" else "000"
    banner = TEMPLATE.render(
        back=back, title=name, detail=original[len(name):], heading_id=heading[1],
        icon=str(card.svg), diagram=str(library.select_one("svg.diagram")),
        count=card.select_one(".meta span").get_text(strip=True),
        summary=card.p.get_text(strip=True), start=start, outline=outline, status=status,
        first=f"Chapter {first}",
        status_label="Completion status" if course == "snowflake" else "Validation progress",
    )
    return (html.replace(heading[0], "", 1)
            .replace("</head>", f"<style>\n{CSS}</style>\n</head>")
            .replace(main, main + "\n" + banner))
