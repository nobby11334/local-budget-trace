"""Read-only official-source discovery; do not publish or infer accounting data."""
import hashlib, json, urllib.request, urllib.parse, io, zipfile, csv, collections
from pathlib import Path
from html.parser import HTMLParser
OUT=Path('probe-output'); OUT.mkdir(exist_ok=True)
HOSTS={'www.digital.go.jp','www.soumu.go.jp','www.gikai.pref.fukuoka.lg.jp'}
SOURCES={
 'prefectures':'https://www.digital.go.jp/resources/japandashboard/prefectural-finance',
 'municipal-years':'https://www.soumu.go.jp/iken/kessan_jokyo_2.html',
 'fukuoka-hawaii':'https://www.gikai.pref.fukuoka.lg.jp/uploaded/attachment/480.pdf',
 'fukuoka-korea':'https://www.gikai.pref.fukuoka.lg.jp/uploaded/attachment/483.pdf'}
def get(url):
    p=urllib.parse.urlparse(url)
    if p.scheme!='https' or p.hostname not in HOSTS: raise ValueError('unapproved URL')
    req=urllib.request.Request(url,headers={'User-Agent':'local-budget-trace source discovery'})
    with urllib.request.urlopen(req,timeout=35) as r:
        if urllib.parse.urlparse(r.url).hostname not in HOSTS: raise ValueError('redirect outside allowlist')
        b=r.read(50_000_001)
        if len(b)>50_000_000: raise ValueError('download exceeds limit')
        return b,r.url,r.headers.get('Content-Type','')
class Links(HTMLParser):
    def __init__(self): super().__init__(); self.items=[]; self.current=None
    def handle_starttag(self,t,a):
        if t=='a': self.current=[dict(a).get('href',''),'']
    def handle_data(self,s):
        if self.current is not None:self.current[1]+=s
    def handle_endtag(self,t):
        if t=='a' and self.current is not None:self.items.append(self.current);self.current=None
report={}
for year in range(2020,2024):
    url=f'https://www.soumu.go.jp/iken/zaisei/r{year-2018:02}_shichouson.html'
    try:
        b,actual,mime=get(url)
        parser=Links()
        try: html=b.decode('utf-8-sig')
        except UnicodeDecodeError: html=b.decode('cp932')
        parser.feed(html)
        report['municipal-'+str(year)]={'url':url,'tables':[{'url':urllib.parse.urljoin(actual,u),'label':' '.join(t.split())} for u,t in parser.items if urllib.parse.urlparse(u).path.lower().endswith(('.xlsx','.xls','.zip'))]}
    except Exception as e:report['municipal-'+str(year)]={'url':url,'error':str(e)}

for key,url in SOURCES.items():
    try:
        b,actual,mime=get(url)
        row={'url':url,'actual':actual,'mime':mime,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
        report[key]=row
        if b.startswith(b'%PDF-'):
            row['status']='pdf-retrieved';continue
        parser=Links()
        try: html=b.decode('utf-8-sig')
        except UnicodeDecodeError: html=b.decode('cp932')
        parser.feed(html)
        links=[{'url':urllib.parse.urljoin(actual,u),'label':' '.join(t.split())} for u,t in parser.items if u]
        row['links']=links;row['status']='html-retrieved'
        if key=='prefectures':
            row['archives']=[]
            candidates=list(dict.fromkeys(x['url'] for x in links if urllib.parse.urlparse(x['url']).path.lower().endswith('.zip')))[:5]
            for u in candidates:
                result={'url':u};row['archives'].append(result)
                try:
                    blob,_,_=get(u)
                    result['sha256']=hashlib.sha256(blob).hexdigest()
                    with zipfile.ZipFile(io.BytesIO(blob)) as z:
                        result['files']=[{'name':f.filename,'bytes':f.file_size} for f in z.infolist()]
                        result['headers']={}
                        result['profiles']={}
                        for f in z.infolist():
                            if not f.filename.lower().endswith('.csv') or f.file_size>100_000_000:continue
                            with z.open(f) as stream: sample=stream.read(8192)
                            for enc in ('utf-8-sig','cp932'):
                                try: txt=sample.decode(enc,errors='strict');break
                                except UnicodeDecodeError:continue
                            else:continue
                            result['headers'][f.filename]=txt.splitlines()[:3]
                            if f.filename.endswith('歳入・歳出性質・歳出目的.csv'):
                                with z.open(f) as stream: rows=list(csv.DictReader(io.TextIOWrapper(stream,encoding=enc)))
                                profile={'years':sorted({r['年度'] for r in rows}),'codes':sorted({r['都道府県コード'] for r in rows}),'classes':{}}
                                for row in rows:
                                    k=row['分類']; p=profile['classes'].setdefault(k,{})
                                    p.setdefault(row['大項目'],set()).add(row['項目'])
                                profile['classes']={k:{g:sorted(v) for g,v in p.items()} for k,p in profile['classes'].items()}
                                profile['sampleFukuoka2024']=[r for r in rows if r['年度']=='2024' and r['都道府県コード']=='40']
                                result['profiles'][f.filename]=profile
                except Exception as e:result['error']=str(e)
    except Exception as e:report[key]={'url':url,'status':'failed','error':str(e)}
(OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
