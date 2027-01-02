import csv,collections
import re,hashlib,pathlib,json,itertools,functools
def tokens(s):
 s=re.sub(r'https?://[^\s)]+|【[^】]*】|^L[0-9@P-]+:',' ',s,flags=re.M)
 return re.findall('[a-z]+|[0-9]+',s.lower())
stop=set('this that from your with when have will what more into they then only such some each these which where other than also used using there under after about before following must should would'.split())
@functools.lru_cache(None)
def stem(w):return re.sub('(ing|ed|es|s)$','',w) if len(w)>5 else w
def windows(t):
 a=[stem(w) for w in t if len(w)>3 and w not in stop]
 for i in range(0,len(a)-10,7):
  yield a[i:i+18]
def mask(t):return ['N' if w.isdigit() else 'ID' if w in ('orders','customers','users','accounts','events','products','example','sample','test','demo','employees') else w for w in t]
def keys(a):
 return zip(a,a[1:],a[2:],a[3:],a[4:],a[5:],a[6:],a[7:])
def triples(w):
 for i in range(len(w)-2):
  yield tuple(sorted(w[i:i+3]))
E={};idx=collections.defaultdict(list);tri=collections.defaultdict(list);W=[];meta={}
for row in csv.DictReader(open('sources.csv')):
 f=pathlib.Path('ext')/row['id']
 assert hashlib.sha256(f.read_bytes()).hexdigest()==row['capture_sha256'], f
 s=f.read_text();t=tokens(s if f.name.endswith('up') else '\n'.join(s.splitlines()[2:]))
 meta[f.name]=[len(t),hashlib.sha256(s.encode()).hexdigest()]
 if len(t)<60:continue
 a=mask(t);E[f.name]=a
 for i,k in enumerate(keys(a)):
  if len(idx[k])<25:idx[k].append((f.name,i))
 for w in windows(t):
  for k in set(triples(w)):tri[k].append(len(W))
  W.append((f.name,set(w)))
print('ext',len(E),len(W),flush=True)
out=open('hits','w');ledger=open('ledger','w')
for p in csv.DictReader(open('files.csv')):
 f='deepd/'+p['path']
 raw=pathlib.Path(f).read_bytes()
 assert hashlib.sha256(raw).hexdigest()==p['sha256'],f
 s=raw.decode();seen=set();ct=collections.Counter();cat='text';fence=False
 for seg in re.split(r'(?m)(^ *```[^\n]*\n[\s\S]*?^ *``` *$|^#+ .*$|\n\s*\n)',s):
  if seg.startswith('#'):cat='exercise' if re.search('exercise|lab\\b|practice|challenge|task|quiz|question|assignment',seg,re.I) else 'text'
  kind='diagram' if f.endswith('.svg') or seg.strip().startswith(('```mermaid','```dot')) else 'code' if seg.strip().startswith('```') or f.endswith('.sql') else cat
  t=tokens(seg);ct[kind]+=len(t);a=mask(t)
  for i,k in enumerate(keys(a)):
   for name,j in idx.get(k,()):
    b=E[name]
    if i and j and a[i-1]==b[j-1]:continue
    n=8
    while i+n<len(a) and j+n<len(b) and a[i+n]==b[j+n]:n+=1
    if n>=9 and sum(w.isalpha() for w in a[i:i+n] if w!='N')>=4:seen.add((name,kind,'run',n,' '.join(t[i:i+n])[:200]))
  for w in windows(t):
   sw=set(w)
   if len(sw)<10:continue
   for h in set(itertools.chain.from_iterable(tri[k] for k in set(triples(w)) if k in tri and len(tri[k])<100)):
    name,v=W[h];n=len(sw&v)
    if n>=10 and n>=.56*max(len(v),len(sw)):seen.add((name,kind,'stem',n,' '.join(w)))
 for r in sorted(seen):print(f,*r[:-1],hashlib.sha256(r[-1].encode()).hexdigest(),sep='|',file=out)
 print(f,hashlib.sha256(s.encode()).hexdigest(),len(seen),*([ct[k] for k in ('text','code','exercise','diagram')]),sep=',',file=ledger)
json.dump(meta,open('meta','w'))
