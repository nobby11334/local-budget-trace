"""Historical municipal purpose expenditure, independently reconciled to summary totals."""
import io,json,hashlib,urllib.request,openpyxl
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from probe_historical_workbooks import FILES
ROOT=Path(__file__).resolve().parents[1]
NATURE={'人件費':'Q','物件費':'EA','維持補修費':'EI','扶助費':'EJ','補助費等':'EK','普通建設事業費':'EP','災害復旧事業費':'FH','失業対策事業費':'FO','公債費':'FR','積立金':'FU','投資及び出資金':'FV','貸付金':'FW','繰出金':'FX','前年度繰上充用金':'FY'}
DETAIL={'議員報酬等':'R','旅費':'EB','交際費':'EC','委託料':'EG'}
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
        selected=ids
        tables=list(ThreadPoolExecutor(max_workers=4).map(fetch,selected))
        for (a,ah,am),(p,ph,pm),(n,nh,nm) in zip(tables[::3],tables[1::3],tables[2::3]):
            assert set(a)==set(p)==set(n)
            nature_cols={}
            for k in NATURE:
                matches=[openpyxl.utils.get_column_letter(i) for i,v in enumerate(nh[10],1) if ''.join(str(v).split())==k]
                assert len(matches)==1,(year,k,matches)
                nature_cols[k]=matches[0]
            for k,col in DETAIL.items():assert ''.join(str(cell(nh[11],col)).split())==k,(year,k,cell(nh[11],col))
            sources[nm['url']]=nm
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
                nj,nr=n[c];assert str(r[15])==str(nr[15])
                nature={k:num(cell(nr,col)) for k,col in nature_cols.items()}
                assert sum(nature.values())==total,(year,c,'nature',sum(nature.values()),total)
                detail={k:num(cell(nr,col)) for k,col in DETAIL.items()}
                assert detail['議員報酬等']<=nature['人件費'] and sum(detail[k] for k in ('旅費','交際費','委託料'))<=nature['物件費']
                pop=num(cell(r,'Q'));assert pop>0
                out[c]={'population':pop,'total':total,'purpose':vals,'nature':nature,'detail':detail,'natureSource':nm['url'],'natureRow':nj,'source':pm['url'],'row':pj,'summarySource':am['url'],'summaryRow':j}
        assert set(out)==set(cities),(year,len(out))
        result[str(year)]={'cities':out,'sources':sources}
        print('Verified',year,len(out),'purpose and nature totals')
    out={'unit':'千円','years':result}
    (ROOT/'dist/municipal-history.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
if __name__=='__main__':main()
