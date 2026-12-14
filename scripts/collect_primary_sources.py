"""Collect official linked documents for review; no automatic allegations or financial extraction."""
import hashlib,json,re,urllib.request,urllib.parse,io
from pathlib import Path
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
HOSTS={'www.gikai.pref.fukuoka.lg.jp','www.akitakata.jp','www.city.bunkyo.lg.jp'}
LIMIT=35_000_000
class Parser(HTMLParser):
    def __init__(self):super().__init__();self.links=[];self.anchor=None
    def handle_starttag(self,t,a):
        if t=='a':self.anchor=[dict(a).get('href',''),'']
    def handle_data(self,s):
        if self.anchor is not None:self.anchor[1]+=s
    def handle_endtag(self,t):
        if t=='a' and self.anchor is not None:self.links.append(self.anchor);self.anchor=None
def allowed(u):
    p=urllib.parse.urlparse(u)
    return p.scheme=='https' and p.hostname in HOSTS and not p.username and not p.password
def get(u):
    if not allowed(u):raise ValueError('outside approved hosts')
    with urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'local-budget-trace/1.0 (public document indexing)'}),timeout=40) as r:
        if not allowed(r.url):raise ValueError('redirect outside approved hosts')
        b=r.read(LIMIT+1)
        if len(b)>LIMIT:raise ValueError('document too large')
        return b,r.url
def page(s):
    b,u=get(s['url']);p=Parser()
    try:html=b.decode('utf-8-sig')
    except UnicodeDecodeError:html=b.decode('cp932')
    p.feed(html)
    links={}
    for href,title in p.links:
        url=urllib.parse.urldefrag(urllib.parse.urljoin(u,href))[0]
        if not allowed(url) or not re.search(r'\.(pdf|xlsx|xls|csv)$',urllib.parse.urlparse(url).path,re.I):continue
        label=' '.join(title.split())
        links[url]={'url':url,'label':label,'authority':s['authority'],'category':s['category'],'index':s['url']}
    return list(links.values())
def inspect(r):
    try:
        b,u=get(r['url'])
        ext=Path(urllib.parse.urlparse(u).path).suffix.lower()
        if ext=='.pdf' and not b.startswith(b'%PDF-'):raise ValueError('not PDF')
        if ext=='.xlsx' and not b.startswith(b'PK'):raise ValueError('not XLSX')
        r.update(status='retrieved',sha256=hashlib.sha256(b).hexdigest(),bytes=len(b),actual=u)
    except Exception as e:r.update(status='failed',error=str(e))
    return r
def main():
    sources=json.loads((ROOT/'config/primary-sources.json').read_text());docs={};indexes=[]
    for s in sources:
        try:
            links=page(s);indexes.append({**s,'status':'discovered','documents':len(links)})
            for d in links:docs.setdefault(d['url'],d)
        except Exception as e:indexes.append({**s,'status':'failed','error':str(e)})
    # Bounded pilot; retain all discovered links, retrieve at most 12 per index.
    selected=[];counts={}
    for d in docs.values():
        k=d['index'];counts[k]=counts.get(k,0)+1
        if counts[k]<=12:selected.append(d)
        else:d['status']='discovered-not-retrieved'
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(inspect,selected))
    result={'indexes':indexes,'documents':list(docs.values()),'note':'取得確認は内容・金額の照合ではない。原資料は再配布せずURLとハッシュを保存。'}
    out=ROOT/'probe-output';out.mkdir(exist_ok=True)
    (out/'primary-source-catalog.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'indexes':indexes,'documents':len(docs),'retrieved':sum(d.get('status')=='retrieved' for d in docs.values()),'failed':sum(d.get('status')=='failed' for d in docs.values())},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
