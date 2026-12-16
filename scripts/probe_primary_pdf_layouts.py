"""Inspect pilot PDF table layouts; extract candidates only, never publish unreviewed amounts."""
import io,json,hashlib
from pathlib import Path
import pdfplumber
from collect_primary_sources import get,ROOT
def main():
    catalog=json.loads((ROOT/'probe-output/primary-source-catalog.json').read_text())
    out=[]
    for category in ['chair-expenses','overseas','political-funds','facility-evaluation','settlement']:
        docs=[d for d in catalog['documents'] if d['category']==category and d.get('status')=='retrieved' and d['url'].lower().endswith('.pdf')]
        if category=='political-funds':
            selected=[]
            for authority in ['fukuoka','akitakata','bunkyo']:selected.extend([d for d in docs if d['authority']==authority][:2])
        else:selected=docs[:3]
        if category=='facility-evaluation':
            selected=[d for d in docs if not any(k in d['label'] for k in ['一覧','ガイドライン','モニタリング','実施結果'])][:6]
        for d in selected:
            rec={k:d[k] for k in ['authority','category','url','label','sha256']}
            try:
                b,_=get(d['url'])
                if hashlib.sha256(b).hexdigest()!=d['sha256']:raise ValueError('source changed during run')
                with pdfplumber.open(io.BytesIO(b)) as pdf:
                    rec['pageCount']=len(pdf.pages)
                    rec['pages']=[]
                    for i,p in enumerate(pdf.pages[:5],1):
                        # Preserve table cell layout and page evidence. Do not include raw receipt images.
                        tables=p.extract_tables()
                        rec['pages'].append({'page':i,'text':(p.extract_text() or '')[:10000],'tables':[t[:45] for t in tables[:5]]})
                rec['status']='candidate-layout'
            except Exception as e:rec.update(status='failed',error=str(e))
            out.append(rec)
    (ROOT/'probe-output/pdf-layouts.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    for r in out:
        print(json.dumps(r,ensure_ascii=False))
if __name__=='__main__':main()
