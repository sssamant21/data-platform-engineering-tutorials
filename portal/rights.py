"""Publish one rights policy, without modifying course article content."""
from html import escape
from pathlib import Path

from markdown import markdown

MARKER = 'class="tutorial-rights"'


def add_rights(html, home, closing):
    if html.count(closing) != 1 or MARKER in html:
        raise ValueError("Unexpected page or repeated copyright notice")
    notice = (
        '<nav class="tutorial-rights" aria-label="Copyright and licensing" '
        'style="box-sizing:border-box;max-width:72rem;margin:1rem auto;padding:.6rem 1rem;'
        'font-size:.8rem;line-height:1.6;overflow-wrap:anywhere">'
        'Copyright © 2026 the respective rights holders. '
        f'<a href="{escape(home)}copyright/" style="display:inline-block;'
        'color:inherit;text-decoration:underline;text-underline-offset:.16em;'
        'padding:.25rem .1rem">Copyright and licensing</a></nav>'
    )
    if closing == "</article>":
        return html.replace(closing, closing + notice, 1)
    return html.replace(closing, notice + closing, 1)


def publish_policy(root, home):
    source = Path(__file__).resolve().parent.parent / "COPYRIGHT.md"
    content = markdown(source.read_text(encoding="utf-8"), extensions=["tables"])
    output = root / "copyright" / "index.html"
    output.parent.mkdir()
    output.write_text(f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Copyright and licensing — Data Platform Engineering Tutorials</title>
<style>
:root {{color-scheme:light dark;--bg:#f8fafc;--ink:#17243b;--link:#185abd;--line:#cad6e5}}
@media(prefers-color-scheme:dark){{:root{{--bg:#101827;--ink:#e2e8f0;--link:#8bbaff;--line:#52647f}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 system-ui,sans-serif}}
main{{max-width:820px;padding:1.5rem clamp(1rem,4vw,2rem) 3rem;margin:auto;overflow-wrap:anywhere}}
a{{color:var(--link);text-underline-offset:.15em}}a:focus-visible{{outline:3px solid var(--link);outline-offset:3px}}
h1{{font-size:clamp(1.8rem,4vw,2.5rem);line-height:1.2;margin-top:1.5rem}}h2{{font-size:1.3rem;line-height:1.3;margin:1.8rem 0 .5rem}}
table{{border-collapse:collapse;width:100%;table-layout:fixed}}th,td{{border:1px solid var(--line);padding:.65rem;text-align:left;vertical-align:top}}
th:first-child,td:first-child{{width:30%}}@media(max-width:400px){{th,td{{padding:.45rem;font-size:.9rem}}}}
</style>
</head>
<body><main><a href="{escape(home)}">← Data Platform Engineering Tutorials</a>
{content}
</main></body></html>
""", encoding="utf-8")
