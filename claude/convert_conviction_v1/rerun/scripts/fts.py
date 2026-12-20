import os, json, time, urllib.request, urllib.parse, pandas as pd, gzip, hashlib
UA=os.environ.get('SEC_USER_AGENT'); H={'User-Agent':UA}
def get(u,tries=4):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=60).read()
        except Exception as e:
            time.sleep(2*(k+1))
    return None
hp='data/fts_hits.parquet'
if not os.path.exists(hp):
    rows=[]
    for qq,fm in [(a,f) for a in ['"convertible senior notes" "conversion rate"','"convertible senior notes" "conversion price"'] for f in ['8-K','8-K/A']]:
     q=urllib.parse.quote(qq)
     for y in range(2001,2025):
        for a,b in [('01-01','03-31'),('04-01','06-30'),('07-01','09-30'),('10-01','12-31')]:
            fr=0
            while True:
                u=f'https://efts.sec.gov/LATEST/search-index?q={q}&forms={fm}&dateRange=custom&startdt={y}-{a}&enddt={y}-{b}&from={fr}'
                b_=get(u); time.sleep(0.15)
                if not b_: break
                j=json.loads(b_)
                if 'hits' not in j:
                    time.sleep(5); b_=get(u); j=json.loads(b_) if b_ else {}
                    if 'hits' not in j: print('skip',y,a,fr,str(j)[:80],flush=True); break
                hs=j['hits']['hits']
                for h in hs:
                    s=h['_source']; rows.append((h['_id'],s.get('adsh'),(s.get('ciks') or [''])[0],s.get('file_date'),s.get('form'),(s.get('display_names') or [''])[0],(s.get('sics') or [''])[0],s.get('root_forms')))
                fr+=100
                if fr>=j['hits']['total']['value'] or not hs or fr>=10000: break
    pd.DataFrame(rows,columns=['id','adsh','cik','file_date','form','name','sic','root']).drop_duplicates('id').to_parquet(hp)
Hh=pd.read_parquet(hp); print('hits',len(Hh),flush=True)
n=0
for r in Hh.itertuples():
    adsh,fn=r.id.split(':',1); p=f'data/docs/{adsh}_{hashlib.md5(fn.encode()).hexdigest()[:8]}.gz'
    if os.path.exists(p): continue
    u=f'https://www.sec.gov/Archives/edgar/data/{int(r.cik)}/{adsh.replace("-","")}/{fn}'
    b=get(u); time.sleep(0.12)
    if b: gzip.open(p,'wb').write(b)
    n+=1
print('fetched',n)
