"""Finish the combined GitHub Pages artifact without changing individual course builds."""
from hashlib import sha256
from importlib.metadata import distribution
from html import escape
from os.path import relpath
from pathlib import Path
import re
import sys

from bs4 import BeautifulSoup
from markdown import markdown
from course import render
from device import build_check

HOME = "/data-platform-engineering-tutorials/"
COURSES = ("sql-tutorials", "postgresql", "mongodb-enterprise", "snowflake",
           "redis-enterprise", "kafka")
MARKER = '<article class="md-content__inner md-typeset">'
BACK = f'''<nav aria-label="Tutorial library" class="md-typeset" style="margin:0 .8rem .85rem">
  <a class="tutorial-home" href="{HOME}" style="display:inline-flex;align-items:center;gap:.32rem;min-height:2rem;font-size:.72rem;font-weight:600">
    <svg aria-hidden="true" width="17" height="17" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M17 10H3m6-6-6 6 6 6"/></svg>
    Data Platform Engineering Tutorials
  </a>
</nav>
'''


def render_diagrams(html, course):
    """Normalize fenced diagrams for Material, leaving their escaped source intact."""
    if course == "postgresql":
        html = html.replace('<pre><code class="language-mermaid">',
                            '<pre class="mermaid"><code>')
    elif course == "mongodb-enterprise":
        # SuperFences loses the language tag on the MongoDB flow and state diagrams.
        html = re.sub(
            r'<div class="highlight"><pre><span></span><code>'
            r'((?:flowchart TD|stateDiagram-v2)\n[^<]*)</code></pre></div>',
            r'<pre class="mermaid"><code>\1</code></pre>', html)
    return re.sub(
        r'(<pre class="mermaid"><code>[^<]*</code></pre>)',
        r'<div class="diagram-scroll" role="region" aria-label="Diagram" tabindex="0">\1</div>',
        html)


AUTHOR = "Author and Maintainer — Surendra Samant"


def publish_policy(root):
    source = Path(__file__).parent
    policy = markdown((source / "COPYRIGHT.md").read_text(encoding="utf-8"))
    theme = distribution("mkdocs-material")
    notice = theme.read_text("licenses/LICENSE")
    if not notice or "Permission is hereby granted" not in notice:
        raise ValueError("Missing Material for MkDocs license")
    policy += (f'<h2 id="theme-license">Material for MkDocs {escape(theme.version)}</h2>'
               '<p>This MIT license covers the site theme. The tutorial reuse terms above still apply.</p>'
               f'<pre style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(notice)}</pre>')
    icons = theme.locate_file("material/templates/.icons")
    mdi = (icons / "material/LICENSE").read_text(encoding="utf-8")
    awesome = (icons / "fontawesome/LICENSE.txt").read_text(encoding="utf-8")
    apache = (source / "Apache-2.0.txt").read_text(encoding="utf-8")
    octicons = (icons / "octicons/LICENSE").read_text(encoding="utf-8")
    if "GitHub" not in octicons or "Permission is hereby granted" not in octicons:
        raise ValueError("Missing Octicons MIT notice")
    if "Pictogrammers" not in mdi or "CC BY 4.0" not in awesome or "END OF TERMS" not in apache:
        raise ValueError("Missing or unexpected icon notices")
    policy += (
        '<h2 id="icon-credits">Site icons</h2>'
        '<p>The theme embeds and styles SVG icons for navigation, search and display controls. '
        'These notices apply to the indicated third-party assets only.</p>'
        '<h3>Material Design Icons</h3>'
        '<p><a href="https://pictogrammers.com/library/mdi/">Pictogrammers and contributors</a>. '
        'The collection includes Apache 2.0 icons and icons under their respective terms.</p>'
        '<h3>GitHub Octicons</h3>'
        '<p>The theme stylesheet includes <a href="https://primer.style/octicons/">Octicons</a> '
        'by GitHub, Inc. under the MIT license.</p>'
        '<h3>Font Awesome icons</h3>'
        '<p><a href="https://fontawesome.com/icons/git-alt?style=brands">Git Alt</a> and the stylesheet icon from '
        'Font Awesome Free 7.1.0 by @fontawesome, © 2025 Fonticons, Inc. '
        '<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. '
        'The theme scales and colors the icons. Brand rights remain with their owners.</p>'
    )
    for label, text in (("Pictogrammers Free License", mdi), ("Apache License 2.0", apache),
                        ("Octicons MIT License", octicons), ("Font Awesome Free License", awesome)):
        policy += (f'<details><summary>{label}</summary>'
                   f'<pre style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(text)}</pre></details>')
    template = (source / "copyright.html").read_text(encoding="utf-8")
    if template.count("{{ policy }}") != 1 or "Copyright and licensing" not in policy:
        raise ValueError("Unexpected copyright template or policy")
    (root / "copyright.html").write_text(template.replace("{{ policy }}", policy), encoding="utf-8")


def check_credit(text, href, page):
    if (text.count(AUTHOR) != 1 or text.count(f'<span data-author-credit>{AUTHOR}</span>') != 1
            or text.count(f'<a data-rights href="{href}">Copyright and licensing</a>') != 1):
        raise ValueError(f"Missing or duplicate author credit or copyright link on {page}")


# Published supporting documents omitted from the generated course menus.
SUPPLEMENTS = {
    "snowflake": (("CHAPTER-STANDARD", "Chapter standard"),
                  ("VALIDATION-REPORT-CH01-10", "Validation report for Chapters 1–10")),
    "sql-tutorials": (("labs/validation/SQL-STATIC-REVIEW-081-2026-11-25",
                       "Chapter 81 static review"),),
}


def connect(root):
    home = (root / "index.html").read_text(encoding="utf-8")
    if 'href="postgresql-enterprise/' in home:
        raise ValueError("Retired course still listed")
    check_credit(home, "copyright.html", "portal")
    library = BeautifulSoup(home, "html.parser")
    css = Path(__file__).with_name("chapter.css").read_bytes()
    stylesheet = root / f"chapter-{sha256(css).hexdigest()[:12]}.css"
    stylesheet.write_bytes(css)
    count = 0
    for course in COURSES:
        if home.count(f'href="{course}/"') != 1 or not (root / course / "index.html").is_file():
            raise ValueError(f"Missing course or duplicate card: {course}")
        card = library.select_one(f'a.card[href="{course}/"]')
        course_link = (f'<a class="course-home" href="{HOME}{course}/">'
                       f'{card.svg}{escape(card.h3.get_text(strip=True))}</a>')
        trail = f'<div class="chapter-trail">{BACK}{course_link}</div>\n'
        for page in (root / course).rglob("*.html"):
            original = page.read_text(encoding="utf-8")
            if original.count(MARKER) != 1 or 'class="tutorial-home"' in original:
                raise ValueError(f"Unexpected template or repeated processing: {page}")
            if page == root / course / "index.html":
                result = render(original, page.parent, library, BACK)
                if course in SUPPLEMENTS:
                    links = []
                    for path, label in SUPPLEMENTS[course]:
                        if not (page.parent / path / "index.html").is_file():
                            raise ValueError(f"Missing course document {course}/{path}")
                        links.append(f'<a href="{path}/">{label}</a>')
                    result = result.replace("</article>", '<nav aria-label="Course documentation">'
                                            + " · ".join(links) + "</nav></article>", 1)
                check_credit(result, "../copyright.html", page)
            elif page.name == "index.html":
                # Leave the entire generated article and its heading anchors untouched.
                if original.count("</head>") != 1 or not original.split(MARKER)[1].lstrip().startswith("<h1"):
                    raise ValueError(f"Unexpected chapter layout: {page}")
                href = Path(relpath(stylesheet, page.parent)).as_posix()
                link = f'<link rel="stylesheet" href="{href}">'
                result = (original.replace("</head>", link + "\n</head>")
                          .replace(MARKER, trail + MARKER))
                result = render_diagrams(result, course)
                policy = Path(relpath(root / "copyright.html", page.parent)).as_posix()
                credit = (f'<div class="tutorial-credit"><span data-author-credit>{AUTHOR}</span>'
                          f'<a data-rights href="{policy}">Copyright and licensing</a></div>')
                article = result.index(MARKER)
                after_title = result.index("</h1>", article) + len("</h1>")
                result = result[:after_title] + credit + result[after_title:]
                check_credit(result, policy, page)
            else:
                result = original.replace(MARKER, BACK + MARKER)
            if result.count('class="tutorial-home"') != 1:
                raise ValueError(f"Missing library navigation on {page}")
            page.write_text(result, encoding="utf-8")
            count += 1
    print(f"Added library navigation to {count} pages across {len(COURSES)} courses")


def redirect(root):
    # Fixed historical URLs must survive changes to the archived Markdown tree.
    legacy = root / "postgresql-enterprise"
    if legacy.exists():
        raise ValueError("The retired site should no longer be built")
    mappings = Path(__file__).with_name("postgresql-redirects.txt").read_text().splitlines()
    if len(mappings) != 50:
        raise ValueError("Expected all 50 historical PostgreSQL Enterprise routes")
    for line in mappings:
        old, new = line.split()
        if not (root / "postgresql" / new / "index.html").is_file():
            raise ValueError(f"Missing PostgreSQL destination: {new}")
        target = HOME + "postgresql/" + ("" if new == "." else escape(new) + "/")
        page = legacy / old / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        with page.open("x", encoding="utf-8") as output:
            output.write(f'''<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>PostgreSQL Enterprise has retired</title>
<link rel="canonical" href="{target}">
<meta http-equiv="refresh" content="0; url={target}">
</head><body>
<p>The PostgreSQL Enterprise tutorial has retired. <a href="{target}">Continue to PostgreSQL 18</a>.</p>
<a href="{HOME}">Data Platform Engineering Tutorials</a>
</body></html>
''')
    print(f"Verified {len(mappings)} retirement redirects")


if __name__ == "__main__":
    build = Path(sys.argv[1])
    publish_policy(build)
    connect(build)
    redirect(build)
    build_check(build, COURSES)
