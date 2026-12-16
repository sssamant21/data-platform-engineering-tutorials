#!/usr/bin/env python3
"""Read-only publication reference check; requires pandoc 3.x, Python 3.12+ and Git.
Run from the enterprise track root in a tracked checkout. No labs are executed."""
import concurrent.futures, datetime, hashlib, json, os, pathlib, subprocess, sys
from html.parser import HTMLParser
from urllib.parse import urlsplit, urldefrag, unquote
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from collections import defaultdict

root=pathlib.Path.cwd()
repo=pathlib.Path(subprocess.check_output(["git","rev-parse","--show-toplevel"], text=True).strip())
tracked=set(subprocess.check_output(["git","ls-files","-z"],cwd=repo).decode().split("\0"))
paths=sorted(list(root.glob("chapters/*.md"))+list(root.glob("labs/*/README.md"))+[root/f for f in ("README.md","MASTER-TOC.md","STATUS-TRACKER.md","POSTGRESQL-18-BASELINE.md")])
class HTML(HTMLParser):
    def __init__(self):
        super().__init__(); self.links=[]; self.ids=set(); self.in_title=False; self.title=""
    def handle_starttag(self, tag, attrs):
        d=dict(attrs)
        if d.get("id"): self.ids.add(d["id"])
        if tag=="a":
            if d.get("name"): self.ids.add(d["name"])
            if d.get("href"): self.links.append(d["href"])
        if tag=="img" and d.get("src"): self.links.append(d["src"])
        if tag=="title": self.in_title=True
    def handle_endtag(self,tag):
        if tag=="title": self.in_title=False
    def handle_data(self,data):
        if self.in_title: self.title+=data

def tree(p):
    proc=subprocess.run(["pandoc","--from=gfm","--to=json",str(p)],check=True,capture_output=True)
    return json.loads(proc.stdout)

def collect(node, links, ids):
    if isinstance(node,list):
        for n in node: collect(n,links,ids)
    elif isinstance(node,dict):
        kind=node.get("t"); c=node.get("c")
        if kind in ("Link","Image"): links.append(c[-1][0])
        if kind=="Header": ids.add(c[1][0])
        if kind in ("RawInline","RawBlock") and c[0]=="html":
            parser=HTML(); parser.feed(c[1]); links.extend(parser.links); ids.update(parser.ids)
        if kind not in ("Code","CodeBlock"): collect(c,links,ids)
        if kind is None:
            for k,v in node.items(): collect(v,links,ids)

external=defaultdict(list); internal=[]; anchors={}; file_counts={}
for p in paths:
    links=[]; ids=set(); collect(tree(p),links,ids); anchors[p.resolve()]=ids
    file_counts[str(p.relative_to(root))]=len(links)
    for link in links:
        s=urlsplit(link); src=str(p.relative_to(root))
        if s.scheme in ("https","http"):
            external[link].append(src)
        elif not s.scheme and not s.netloc:
            dest=(p.parent/unquote(s.path)).resolve() if s.path else p.resolve()
            if dest.is_dir(): dest=dest/"README.md"
            try: rel=str(dest.relative_to(repo))
            except ValueError: rel=""
            internal.append({"source":src,"link":link,"target":rel,"status":"present" if rel in tracked else "missing","fragment":unquote(s.fragment)})
        else: internal.append({"source":src,"link":link,"status":"unsupported_scheme"})
for row in internal:
    if row["status"]=="present" and row["fragment"]:
        p=repo/row["target"]
        if p.suffix==".md" and p.is_file():
            if p.resolve() not in anchors:
                links=[]; ids=set(); collect(tree(p),links,ids); anchors[p.resolve()]=ids
            row["status"]="fragment_present_gfm" if row["fragment"] in anchors[p.resolve()] else "fragment_missing_gfm"
        else: row["status"]="fragment_unverified"

def check(url):
    base,frag=urldefrag(url)
    r={"url":url,"sources":external[url],"status":"unverified"}
    try:
        req=Request(base, headers={"User-Agent":"PostgreSQL-DBRE-Publication-Reference-Audit/1.0"})
        with urlopen(req,timeout=15) as resp:
            r.update(http_status=resp.status,final_url=resp.geturl(),content_type=resp.headers.get("Content-Type",""))
            data=resp.read(8_000_001)
            if len(data)>8_000_000: r["status"]="oversize"; return r
            if resp.status!=200: r["status"]="http_error"; return r
            if "html" not in r["content_type"].lower(): r["status"]="not_html"; return r
            html=HTML(); html.feed(data.decode("utf-8",errors="replace"))
            r["title"]=html.title.strip()[:150]
            r["status"]="anchor_present" if frag and unquote(frag) in html.ids else "anchor_missing" if frag else "page_present"
            if resp.geturl()!=base: r["redirected"]=True
            if not r["title"]: r["review_title"]=True
    except HTTPError as e: r.update(status="http_error",http_status=e.code,final_url=e.geturl())
    except Exception as e: r["error"]=f"{type(e).__name__}: {str(e)[:150]}"
    return r

print("files=",len(paths),"internal=",len(internal),"external unique=",len(external),flush=True)
print("internal issues:", [r for r in internal if r["status"] not in ("present","fragment_present_gfm")],flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
    results=list(ex.map(check,sorted(external)))
record={"checked_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"git_head":subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip(),"method":"Pandoc GFM AST Link/Image/HTML link extraction; Git index relative file target existence; GFM AST internal anchor check; external bounded HTTP GET + HTML title/ID parse. Not build or human semantic acceptance.","file_counts":file_counts,"internal":internal,"external":results}
pathlib.Path(sys.argv[1]).write_text(json.dumps(record,indent=2,sort_keys=True)+"\n")
from collections import Counter
print("internal",Counter(r["status"] for r in internal),flush=True)
print("external",Counter(r["status"] for r in results),flush=True)
for r in results:
    if r["status"] not in ("page_present","anchor_present") or r.get("redirected") or r.get("review_title"):
        print(r.get("status"),r["url"],r.get("http_status"),r.get("final_url"),r.get("title"),r.get("error"),flush=True)
