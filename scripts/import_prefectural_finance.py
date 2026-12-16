"""Import the observed Japan Dashboard prefectural leaf table; no inferred population."""
import csv, io, json, hashlib, zipfile, urllib.request, pathlib, sys, re
URL='https://www.digital.go.jp/assets/contents/node/basic_page/field_ref_resources/3a0aed62-9b75-414d-a33b-d6c65b3c7b30/bc10d2b5/20260526_resourcesprefectural-finance.zip'
CLASSES={'歳入':'revenue','歳出 (目的)':'purpose','歳出 (性質)':'nature'}
def parse(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names=[n for n in z.namelist() if n.endswith('/歳入・歳出性質・歳出目的.csv')]
        if len(names)!=1: raise ValueError('unexpected table count')
        raw=z.read(names[0])
    try: txt=raw.decode('utf-8-sig')
    except UnicodeDecodeError: txt=raw.decode('cp932')
    reader=csv.DictReader(io.StringIO(txt))
    assert reader.fieldnames==['年度','都道府県コード','都道府県名','分類','大項目','項目','値【千円】']
    records={}; seen=set(); names={}
    for row in reader:
        y,c,n,k,g,i,v=[row[x] for x in reader.fieldnames]
        assert re.fullmatch(r'20\d\d',y) and c in {f'{x:02}' for x in range(1,48)}
        assert k in CLASSES and g and re.fullmatch(r'-?\d+',v), row
        assert names.setdefault(c,n)==n
        key=(y,c,k,g,i); assert key not in seen,key; seen.add(key)
        d=records.setdefault(y,{}).setdefault(c,{x:{} for x in CLASSES.values()})
        d[CLASSES[k]].setdefault(g,{})[i]=int(v)
    assert set(records)=={str(y) for y in range(2020,2025)}
    schemas={}
    for y,cs in records.items():
        assert set(cs)==set(names) and len(cs)==47
        for c,d in cs.items():
            for k,gs in d.items():
                assert gs
                for g,items in gs.items():assert not ('' in items and len(items)>1),(y,c,k,g)
                shape={(g,i) for g,items in gs.items() for i in items}
                assert schemas.setdefault(k,shape)==shape,(y,c,k)
            assert '議会費' in d['purpose']
            d['totals']={k:sum(v for items in d[k].values() for v in items.values()) for k in CLASSES.values()}
            d['difference']=d['totals']['purpose']-d['totals']['nature']
    return {'source':URL,'sha256':hashlib.sha256(blob).hexdigest(),'tableSha256':hashlib.sha256(raw).hexdigest(),'unit':'千円','names':names,'years':records,'scope':'Japan Dashboard加工表。独立した総務省決算総額との照合未実施。分類別合計差を保持。'}
def main():
    with urllib.request.urlopen(URL,timeout=60) as r: blob=r.read(10_000_001)
    assert len(blob)<=10_000_000
    data=parse(blob)
    p=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else 'dist/prefectural-finance.json')
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    print('Imported',len(data['names']),'prefectures;',len(data['years']),'years; nonzero classification differences:',sum(d['difference']!=0 for cs in data['years'].values() for d in cs.values()))
if __name__=='__main__':main()
