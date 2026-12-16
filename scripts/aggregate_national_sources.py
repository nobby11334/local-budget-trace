"""Aggregate nationwide crawl artifacts; retain missing prefectures and authorities."""
import collections,json
from pathlib import Path
from discover_national_sources import ROOT,PATTERNS
def main():
    base=ROOT/'probe-output'
    directory=json.loads((base/'national-directory.json').read_text())
    expected={a['code']:a for a in directory['authorities']}
    assert len(expected)==1788
    records={};regions=[]
    for n in range(1,48):
        pref=f'{n:02}'; files=list(base.rglob('national-crawl-'+pref+'.json'))
        if not files:
            regions.append({'prefCode':pref,'status':'missing-artifact'});continue
        assert len(files)==1,(pref,files)
        shard=json.loads(files[0].read_text())
        assert shard['prefCode']==pref
        seen=set()
        for r in shard['authorities']:
            code=r['code'];assert code in expected and code.startswith(pref) and code not in records
            assert r['name']==expected[code]['name']
            assert set(r['categories'])==set(PATTERNS)
            seen.add(code);records[code]=r
        assert seen=={c for c in expected if c.startswith(pref)},pref
        regions.append({'prefCode':pref,'status':'aggregated','authorities':len(seen)})
    authorities=[]
    for code,a in sorted(expected.items()):
        r=records.get(code,{'code':code,'name':a['name'],'pref':a['pref'],'status':'not-run','categories':{k:'not-searched' for k in PATTERNS},'documents':[],'pages':[],'errors':[]})
        authorities.append(r)
    categories={k:dict(collections.Counter(a['categories'][k] for a in authorities)) for k in PATTERNS}
    summary={'authorities':len(authorities),'regionArtifacts':sum(r['status']=='aggregated' for r in regions),'registryMatched':directory['coverage'].get('registryMatched',0),'statuses':dict(collections.Counter(a['status'] for a in authorities)),'categoryCoverage':categories,'candidateDocuments':sum(len(a['documents']) for a in authorities),'distinctCandidateUrls':len({d['url'] for a in authorities for d in a['documents']}),'retrievedPages':sum(len(a['pages']) for a in authorities)}
    output={'summary':summary,'regions':regions,'authorities':authorities,'note':'限定巡回の資料候補。資料帰属・内容・金額は未確認。未発見・未実行は非公表を意味しない。'}
    (base/'national-coverage.json').write_text(json.dumps(output,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
