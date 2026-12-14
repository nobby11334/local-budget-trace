"""Inspect exact FY2024 manager reports already referenced in transactions.json."""
import io,json,hashlib
import pdfplumber
from collect_primary_sources import ROOT,get
def main():
    rows=json.loads((ROOT/'dist/transactions.json').read_text())['records']
    out=[]
    for r in rows:
        if r['kind']!='receipt':continue
        rec={k:r[k] for k in ['id','name','url','sha256','amount']}
        try:
            b,_=get(r['url'])
            if hashlib.sha256(b).hexdigest()!=r['sha256']:raise ValueError('source hash changed')
            with pdfplumber.open(io.BytesIO(b)) as pdf:
                rec['pages']=[]
                for i,p in enumerate(pdf.pages[:6],1):
                    text=p.extract_text() or ''
                    lines=text.splitlines()
                    hits=[j for j,l in enumerate(lines) if any(k in l for k in ['利用者','利用人数','入館者','来館者','利用件数','収入','支出','収支','管理料','利用料金','合計','稼働率'])]
                    idx=sorted({i for j in hits for i in range(max(0,j-1),min(len(lines),j+2))})
                    if idx:rec['pages'].append({'page':i,'text':'\n'.join(lines[j] for j in idx),'tables':p.extract_tables()[:5]})
            rec['status']='candidate'
        except Exception as e:rec.update(status='failed',error=str(e))
        out.append(rec)
        print(json.dumps({**rec,'pages':[{'page':p['page'],'text':p['text']} for p in rec.get('pages',[])]},ensure_ascii=False))
    (ROOT/'probe-output/facility-fy2024.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':main()
