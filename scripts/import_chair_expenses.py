"""Parse monthly chair expense statements only when every row and total reconcile."""
import io,re,json,hashlib,unicodedata
from pathlib import Path
import pdfplumber
from collect_primary_sources import ROOT,get
def norm(v):return unicodedata.normalize('NFKC',v or '').strip()
def compact(v):return re.sub(r'\s+','',norm(v))
def money(v):
    s=compact(v).replace(',','').removesuffix('円')
    if not re.fullmatch(r'\d+',s):raise ValueError('unrecognized amount')
    return int(s)
def parse(blob):
    with pdfplumber.open(io.BytesIO(blob)) as pdf:
        if len(pdf.pages)!=1:raise ValueError('unsupported page count')
        p=pdf.pages[0];t=norm(p.extract_text())
        m=re.search(r'(20\d{2})\s*[（(]令和\s*\d+[）)]\s*年\s*(\d{1,2})月',t)
        if not m or '議長交際費明細' not in t:raise ValueError('not supported monthly statement')
        year,month=map(int,m.groups())
        if not 1<=month<=12:raise ValueError('invalid month')
        tables=[a for a in p.extract_tables() if a and [compact(v) for v in a[0]]==['月日','支出区分','金額','支出内容']]
        if len(tables)!=1:raise ValueError('unexpected table count')
        rows=[];total=None
        for row in tables[0][1:]:
            if len(row)!=4:raise ValueError('unexpected column count')
            a,b,c,d=map(norm,row)
            if not any((a,b,c,d)):continue
            if compact(a)=='合計':
                if total is not None:raise ValueError('duplicate total')
                total=money(c);continue
            if total is not None:raise ValueError('row after total')
            date=re.fullmatch(r'(\d{1,2})月(\d{1,2})日',compact(a))
            if not date or int(date[1])!=month or not b or not d:raise ValueError('unrecognized detail')
            import datetime
            day=datetime.date(year,month,int(date[2])).isoformat()
            rows.append({'date':day,'category':b,'amount':money(c),'description':d,'page':1})
        if total is None or total!=sum(r['amount'] for r in rows):raise ValueError('total mismatch')
        return {'month':f'{year:04}-{month:02}','total':total,'rows':rows}
def main():
    cat=json.loads((ROOT/'probe-output/primary-source-catalog.json').read_text())
    records=[];unparsed=[]
    for d in cat['documents']:
        if d['authority']!='akitakata' or d['category']!='chair-expenses' or d.get('status')!='retrieved':continue
        if not d['url'].lower().endswith('.pdf'):continue
        try:
            b,_=get(d['url'])
            if hashlib.sha256(b).hexdigest()!=d['sha256']:raise ValueError('source changed')
            records.append({**parse(b),'source':d['url'],'sha256':d['sha256']})
        except Exception as e:unparsed.append({'source':d['url'],'reason':str(e)})
    counts={}
    for r in records:counts[r['month']]=counts.get(r['month'],0)+1
    unique=[r for r in records if counts[r['month']]==1]
    for r in records:
        if counts[r['month']]>1:unparsed.append({'source':r['source'],'reason':'duplicate month; review required'})
    out={'authority':'安芸高田市','unit':'円','records':sorted(unique,key=lambda r:r['month']),'unparsed':unparsed,'note':'抽出明細と公表合計の機械照合。原資料の目視確認は別途必要。未収録月は0円ではない。'}
    (ROOT/'probe-output/chair-expenses.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(out,ensure_ascii=False))
if __name__=='__main__':main()
