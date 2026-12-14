"""Probe historical MIC workbook headers and first municipality row, without assuming column offsets."""
import io,json,urllib.request,hashlib,openpyxl
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
FILES={2020:['000800819','000800822','000800823','000800826','000800830','000800832'],2021:['000871018','000871020','000871021','000871023','000871025','000871026'],2022:['000937287','000937289','000937290','000937292','000937294','000937295'],2023:['000999900','000999902','000999903','000999905','000999908','000999910']}
def probe(item):
    year,id=item
    url='https://www.soumu.go.jp/main_content/'+id+'.xlsx'
    with urllib.request.urlopen(url,timeout=60) as r:b=r.read(30_000_001)
    assert len(b)<=30_000_000
    ws=openpyxl.load_workbook(io.BytesIO(b),read_only=True,data_only=True).active
    header=[];sample=None
    for j,row in enumerate(ws.iter_rows(values_only=True),1):
        if j<=14:header.append([j,{openpyxl.utils.get_column_letter(i):str(v) for i,v in enumerate(row,1) if v is not None}])
        if len(row)>15 and str(row[14] or '').isdigit() and len(str(row[14]))==6:
            sample=[j,{openpyxl.utils.get_column_letter(i):str(v) for i,v in enumerate(row,1) if v is not None}];break
        if j>=40:break
    return {'year':year,'id':id,'sha256':hashlib.sha256(b).hexdigest(),'header':header,'sample':sample}
if __name__=='__main__':
    out=list(ThreadPoolExecutor(max_workers=4).map(probe,[(y,i) for y,ids in FILES.items() for i in ids]))
    p=Path('probe-output');p.mkdir(exist_ok=True)
    (p/'historical-workbooks.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    for x in out:
        # Compact relevant column labels and sample values in logs.
        cols=['O','P','Q','R','Y','AE','AJ','AK','AL','AN','AO','AR','AS','BE','BF','BQ','CM','CN','CO','CP','CQ','EF','EN','EO','EP','EU','FL','FS','FW','FZ','GA','GB','GC','GD']
        print(json.dumps({'year':x['year'],'id':x['id'],'headers':[[j,{k:v for k,v in row.items() if k in cols}] for j,row in x['header']],'sample':x['sample'][0] if x['sample'] else None},ensure_ascii=False))
