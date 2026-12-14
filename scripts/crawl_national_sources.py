"""Bounded nationwide crawl. Preserve source candidates and failures, never infer missing amounts."""
import json,re,time,urllib.parse,urllib.robotparser,urllib.request,urllib.error,threading
from collections import deque,Counter
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from discover_national_sources import ROOT,UA,official,classify,Links
import argparse
MAX_PAGES=8
MAX_DOCS=60
LIMIT=4_000_000
DOCUMENT=re.compile(r'\.(pdf|xlsx|xls|csv|ods|zip)(?:$|\?)',re.I)
locks={};guard=threading.Lock();robots_cache={};last_request={}
class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not official(newurl):raise ValueError('redirect outside approved government domains')
        return super().redirect_request(req,fp,code,msg,headers,newurl)
opener=urllib.request.build_opener(SafeRedirect())
def hostlock(host):
    with guard:return locks.setdefault(host,threading.Lock())
def request(url,limit=LIMIT):
    with opener.open(urllib.request.Request(url,headers={'User-Agent':UA}),timeout=10) as r:
        if not official(r.url):raise ValueError('unapproved redirect')
        b=r.read(limit+1)
        if len(b)>limit:raise ValueError('response too large')
        return b,r.url,r.headers.get('Content-Type','')
def paced(url):
    if not official(url):raise ValueError('unapproved source')
    p=urllib.parse.urlsplit(url);host=p.netloc.lower();origin=p.scheme+'://'+host
    with hostlock(host):
        if origin not in robots_cache:
            rp=urllib.robotparser.RobotFileParser()
            try:
                b,_,_=request(origin+'/robots.txt',512000);rp.parse(b.decode('utf-8',errors='replace').splitlines())
            except urllib.error.HTTPError as e:
                if e.code in (404,410):rp.parse([])
                else:raise ValueError('robots unavailable: '+str(e))
            robots_cache[origin]=rp
        rp=robots_cache[origin]
        if not rp.can_fetch(UA,url):raise ValueError('robots disallows')
        delay=max(1.0,float(rp.crawl_delay(UA) or rp.crawl_delay('*') or 0))
        rate=rp.request_rate(UA) or rp.request_rate('*')
        if rate and rate.requests>0:delay=max(delay,rate.seconds/rate.requests)
        if delay>15:raise ValueError('crawl delay exceeds pilot limit')
        time.sleep(max(0,delay-(time.monotonic()-last_request.get(host,0))))
        try:return request(url)
        finally:last_request[host]=time.monotonic()
def normurl(u):return urllib.parse.urldefrag(u)[0]
def links(blob,base):
    try:t=blob.decode('utf-8-sig')
    except UnicodeDecodeError:t=blob.decode('cp932',errors='replace')
    p=Links();p.feed(t)
    return [(normurl(urllib.parse.urljoin(base,u)),' '.join(label.split())) for u,label in p.links if u]
def crawl(a, shared_hosts):
    rec={'code':a['code'],'name':a['name'],'pref':a['pref'],'categories':{k:'not-searched' for k in a['categories']},'pages':[],'documents':[],'errors':[]}
    seeds=[a.get('officialOpenDataPage','')]+[p['url'] for p in a.get('portals',[])]
    seeds=list(dict.fromkeys(u for u in seeds if u and official(u)))
    rec['sharedPortals']=[u for u in seeds if urllib.parse.urlsplit(u).hostname in shared_hosts]
    seeds=[u for u in seeds if urllib.parse.urlsplit(u).hostname not in shared_hosts]
    if not seeds:
        rec['status']='shared-portal-adapter-required' if rec['sharedPortals'] else 'no-approved-url';return rec
    # Shared portals are searched only from the registered page, never by guessing organization ownership.
    homes=set(urllib.parse.urlsplit(u).hostname for u in seeds)
    q=deque((u,0,[]) for u in seeds);seen=set();docs={}
    while q and len(seen)<MAX_PAGES:
        url,depth,inherited=q.popleft()
        if url in seen:continue
        seen.add(url)
        try:
            b,actual,mime=paced(url)
            if not ('html' in mime.lower() or b.lstrip().startswith(b'<!DOCTYPE') or b.lstrip().startswith(b'<html')):raise ValueError('non-HTML entry; adapter required')
            if urllib.parse.urlsplit(actual).hostname not in homes:raise ValueError('redirect to another host; manual review')
            rec['pages'].append({'url':actual,'categories':inherited,'depth':depth})
            for u,label in links(b,actual):
                if not official(u) or urllib.parse.urlsplit(u).hostname not in homes:continue
                cats=classify(label) or inherited
                if DOCUMENT.search(u):
                    if cats and len(docs)<MAX_DOCS:docs.setdefault(u,{'url':u,'label':label,'categories':cats,'index':actual,'status':'candidate','attribution':'registry-entry-context-unverified'})
                elif depth<2 and classify(label) and u not in seen:
                    q.append((u,depth+1,cats))
        except Exception as e:rec['errors'].append({'url':url,'error':str(e)})
    rec['documents']=list(docs.values())
    for cat in rec['categories']:
        rec['categories'][cat]='candidate-found' if any(cat in d['categories'] for d in rec['documents']) else 'searched-no-candidate' if rec['pages'] else 'access-failed'
    rec['status']='searched' if rec['pages'] else 'access-failed'
    return rec
def main():
    p=argparse.ArgumentParser();p.add_argument('--pref',required=True);args=p.parse_args()
    d=json.loads((ROOT/'probe-output/national-directory.json').read_text())
    authorities=[a for a in d['authorities'] if a['code'].startswith(args.pref)]
    assert authorities,args.pref
    owners={}
    for a in d['authorities']:
        for u in a.get('registryUrls',[]):
            if official(u):owners.setdefault(urllib.parse.urlsplit(u).hostname,set()).add(a['code'])
    shared_hosts={h for h,ids in owners.items() if len(ids)>1}
    with ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(lambda a:crawl(a,shared_hosts),authorities))
    out={'prefCode':args.pref,'authorities':rows,'note':'登録公開先から最大8ページを探索。候補発見は帰属・年度・金額の確認を意味しない。未発見は非公表を意味しない。'}
    target=ROOT/'probe-output'/('national-crawl-'+args.pref+'.json')
    target.write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    print(json.dumps({'prefCode':args.pref,'authorities':len(rows),'statuses':dict(Counter(r['status'] for r in rows)),'pages':sum(len(r['pages']) for r in rows),'documentCandidates':sum(len(r['documents']) for r in rows)},ensure_ascii=False))
if __name__=='__main__':main()
