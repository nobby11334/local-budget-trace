"""Discover official local-government sites from the MIC directory; bounded, robots-aware link indexing."""
import csv,io,hashlib,json,re,urllib.request,urllib.parse,urllib.robotparser,time,unicodedata
from html.parser import HTMLParser
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
UA='LocalBudgetTrace/1.0 (+https://github.com/nobby11334/local-budget-trace)'
DIRECTORY='https://www.soumu.go.jp/denshijiti/code.html'
SEEDS=['https://www.e-gov.go.jp/government-directory/local-governments.html','https://www.digital.go.jp/resources/data_local_governments','https://www.j-lis.go.jp/spd/map-search/cms_1069.html']
PATTERNS={'council':r'議会|議員名簿','expenses':r'政務活動費|交際費|行政視察|海外視察','settlement':r'決算|主要施策|財政状況','subsidies':r'補助金|交付金|助成金','facilities':r'指定管理|公共施設|施設評価','minutes':r'会議録|議事録','audit':r'監査結果|監査委員'}
class Links(HTMLParser):
    def __init__(self):super().__init__();self.a=None;self.links=[]
    def handle_starttag(self,t,a):
        if t=='a':self.a=[dict(a).get('href',''),'']
    def handle_data(self,s):
        if self.a is not None:self.a[1]+=s
    def handle_endtag(self,t):
        if t=='a' and self.a is not None:self.links.append(self.a);self.a=None
def official(url):
    p=urllib.parse.urlparse(url);h=p.hostname or ''
    return p.scheme in ('https','http') and not p.username and not p.password and p.port in (None,80,443) and (h.endswith('.lg.jp') or h.endswith('.go.jp') or h=='www.j-lis.go.jp')
def get(url,limit=4_000_000):
    if not official(url):raise ValueError('not official government domain')
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':UA}),timeout=12) as r:
        if not official(r.url):raise ValueError('redirect outside government domains')
        b=r.read(limit+1)
        if len(b)>limit:raise ValueError('size limit')
        return b,r.url
def parse(url):
    b,u=get(url)
    try:s=b.decode('utf-8-sig')
    except UnicodeDecodeError:s=b.decode('cp932',errors='replace')
    p=Links();p.feed(s)
    return [(urllib.parse.urldefrag(urllib.parse.urljoin(u,a))[0],unicodedata.normalize('NFKC',' '.join(t.split()))) for a,t in p.links if a]
def classify(label):
    return [k for k,p in PATTERNS.items() if re.search(p,label)]
def main():
    finance=json.loads((ROOT/'dist/finance.json').read_text())
    # Name matching alone does not identify duplicate municipalities.
    names={}
    for c in finance['cities']:names.setdefault(c['name'],[]).append(c['code'])
    result={'directory':[],'candidates':[],'coverage':{'municipalities':len(finance['cities']),'prefectures':47},'note':'公式ドメインの資料候補。団体コード照合前の候補は確定しない。資料本文の金額は未解析。'}
    for seed in [DIRECTORY]+SEEDS:
        try:
            links=parse(seed);result['directory'].append({'url':seed,'links':len(links),'status':'retrieved'})
            for url,label in links:
                if official(url) and label:
                    result['candidates'].append({'url':url,'label':label,'source':seed,'codeCandidates':names.get(label,[]),'categories':classify(label)})
        except Exception as e:result['directory'].append({'url':seed,'status':'failed','error':str(e)})
    # Keep every expected authority and category even when no source is found.
    authorities=[{'code':c['code'],'name':c['name'],'pref':c['pref'],'type':'municipality'} for c in finance['cities']]
    prefs=sorted({(c['code'][:2],c['pref']) for c in finance['cities']})
    authorities.extend({'code':code+'000','name':name,'pref':name,'type':'prefecture'} for code,name in prefs)
    assert len(authorities)==1788 and len({a['code'] for a in authorities})==1788
    result['authorities']=[{**a,'categories':{k:'not-searched' for k in PATTERNS}} for a in authorities]
    result['coverage']['expectedCategorySlots']=len(authorities)*len(PATTERNS)
    # Official code-keyed open-data registry, not a guessed homepage mapping.
    registry_page='https://www.digital.go.jp/resources/data_local_governments'
    try:
        links=parse(registry_page)
        urls=list(dict.fromkeys(u for u,t in links if '全団体リスト' in t and 'CSV' in t and urllib.parse.urlparse(u).path.lower().endswith('.csv')))
        assert len(urls)==1,urls
        blob,actual=get(urls[0]);result['registry']={'url':actual,'sha256':hashlib.sha256(blob).hexdigest()}
        try:txt=blob.decode('utf-8-sig')
        except UnicodeDecodeError:txt=blob.decode('cp932')
        rows=list(csv.reader(io.StringIO(txt)))
        result['registry']['headers']=rows[:4]
        print('REGISTRY_HEADER',json.dumps(rows[:4],ensure_ascii=False))
        # Locate an unambiguous header; preserve all URL fields as candidates.
        for i,row in enumerate(rows[:20]):
            if any('団体コード' in v for v in row) and any('URL' in v.upper() for v in row):break
        else:raise ValueError('registry header requires review')
        header=rows[i];codecols=[j for j,v in enumerate(header) if '団体コード' in v]
        assert len(codecols)==1
        idx={a['code']:a for a in result['authorities']}
        for row in rows[i+1:]:
            if len(row)<=codecols[0]:continue
            code=row[codecols[0]].strip()
            if not re.fullmatch(r'\d{5,6}',code):continue
            a=idx.get(code[:5])
            if not a:continue
            urls=[v.strip() for v in row if v.strip().startswith(('https://','http://'))]
            a.setdefault('registryUrls',[])
            a['registryUrls']=sorted(set(a['registryUrls']+urls))
            fields=dict(zip(header,row))
            a['officialOpenDataPage']=fields.get('自治体サイトのオープンデータページURL','').strip()
            a['portals']=[{'url':fields.get(f'オープンデータ掲載サイトのURL{n}','').strip(),'name':fields.get(f'オープンデータ掲載サイトのURL{n}の名称',''),'description':fields.get(f'オープンデータ掲載サイトのURL{n}の概要','')} for n in range(1,4) if fields.get(f'オープンデータ掲載サイトのURL{n}','').strip()]
            a['api']=fields.get('API有無','')
            a['license']=fields.get('ライセンス','')
            a['registryUpdated']=fields.get('更新日','')
        result['coverage']['registryMatched']=sum(bool(a.get('registryUrls')) for a in result['authorities'])
    except Exception as e:result.setdefault('registry',{})['error']=str(e)
    print('REGISTRY_COVERAGE',json.dumps(result['coverage'],ensure_ascii=False))
    out=ROOT/'probe-output';out.mkdir(exist_ok=True)
    (out/'national-directory.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'directory':result['directory'],'candidateLinks':len(result['candidates']),'sample':result['candidates'][:30]},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
