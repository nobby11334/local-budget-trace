"""Historical municipal purpose expenditure, independently reconciled to summary totals."""
import io,json,hashlib,urllib.request,openpyxl
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from probe_historical_workbooks import FILES
ROOT=Path(__file__).resolve().parents[1]
MAP={'議会費':'Q','総務費':'R','民生費':'Y','衛生費':'AE','労働費':'AJ AK','農林水産業費':'AL','商工費':'AR','土木費':'AS','消防費':'BE','教育費':'BF','災害復旧費':'BQ','公債費':'CM','諸支出金':'CN CO CP','前年度繰上充用金':'CQ'}
def cell(row,col):
    return row[openpyxl.utils.column_index_from_string(col)-1]
def num(v):
    if v in (None,'','-'):return 0
    assert type(v) in (int,float) and int(v)==v,v
    return int(v)
def fetch(id):
    url='https://www.soumu.go.jp/main_content/'+id+'.xlsx'
    with urllib.request.urlopen(url,timeout=60) as r:b=r.read(30_000_001)
    assert len(b)<=30_000_000
    ws=openpyxl.load_workbook(io.BytesIO(b),read_only=True,data_only=True).active
    rows={}; header={}
    for j,r in enumerate(ws.iter_rows(values_only=True),1):
        if j<=14:header[j]=r
        if len(r)>15 and len(str(r[14] or ''))==6 and str(r[14]).isdigit():
            c=str(r[14])[:5];assert c not in rows
            rows[c]=(j,r)
    return rows,header,{'url':url,'sha256':hashlib.sha256(b).hexdigest()}
def main():
    finance=json.loads((ROOT/'dist/finance.json').read_text())
    cities={c['code']:c for c in finance['cities']}
    result={}
    for year,ids in FILES.items():
        out={};sources={}
        selected=[ids[i] for i in (0,1,3,4)]
        tables=list(ThreadPoolExecutor(max_workers=4).map(fetch,selected))
        for (a,ah,am),(p,ph,pm) in zip(tables[::2],tables[1::2]):
            assert set(a)==set(p)
            assert cell(ah[10],'AO')=='歳出総額'
            for k,cols in MAP.items():
                if len(cols.split())==1:assert ''.join(str(cell(ph[10],cols)).split())==k,(year,k,cell(ph[10],cols))
            sources[am['url']]=am;sources[pm['url']]=pm
            for c,(j,r) in a.items():
                assert c in cities and c not in out
                pj,pr=p[c]
                assert str(r[15])==str(pr[15]),(year,c)
                vals={k:sum(num(cell(pr,col)) for col in cols.split()) for k,cols in MAP.items()}
                total=num(cell(r,'AO'))
                assert total==sum(vals.values()),(year,c,total,sum(vals.values()))
                pop=num(cell(r,'Q'));assert pop>0
                out[c]={'population':pop,'total':total,'purpose':vals,'source':pm['url'],'row':pj,'summarySource':am['url'],'summaryRow':j}
        assert set(out)==set(cities),(year,len(out))
        result[str(year)]={'cities':out,'sources':sources}
        print('Verified',year,len(out),'purpose totals')
    out={'unit':'千円','years':result}
    (ROOT/'dist/municipal-history.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
if __name__=='__main__':main()
