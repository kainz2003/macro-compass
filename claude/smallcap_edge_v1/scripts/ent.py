# entity table from SEC submissions bulk: periodic filers only
import zipfile, json, os, pandas as pd, collections
Z=zipfile.ZipFile(os.path.expanduser('~/.cache/macro-compass/hist/ext/sec_bulk/submissions.zip'))
P={'10-K','10-Q','20-F','40-F','10-K405','10-KSB','10-QSB','N-CSR','N-CSRS','10-KT','10-QT'}
names=Z.namelist(); main=[n for n in names if '-submissions-' not in n]; extra=collections.defaultdict(list)
for n in names:
    if '-submissions-' in n: extra[n.split('-')[0]].append(n)
rows=[]; filings=[]
for i,n in enumerate(main):
    try: j=json.loads(Z.read(n))
    except Exception: continue
    cik=n[3:13]
    fl=[j['filings']['recent']]
    for e in extra.get(n[:-5],[]):
        try: fl.append(json.loads(Z.read(e)))
        except Exception: pass
    d=[];f=[];it=[]
    for x in fl: d+=x.get('filingDate',[]); f+=x.get('form',[]); it+=x.get('items',['']*len(x.get('form',[])))
    per=[a for a,b in zip(d,f) if b in P]
    if not per: continue
    sig=[(a,b) for a,b in zip(d,f) if b in ('25-NSE','25','15-12B','15-12G','15-15D','15F-12B','8-K') ]
    rows.append(dict(cik=cik,name=j.get('name'),former=json.dumps(j.get('formerNames',[])),tickers=';'.join(j.get('tickers',[])),exch=';'.join(str(x) for x in j.get('exchanges',[])),
        sic=j.get('sic'),sicd=j.get('sicDescription'),per_first=min(per),per_last=max(per),last_filing=max(d) if d else None))
    for a,b,c in zip(d,f,it):
        if b in ('25-NSE','25','15-12B','15-12G','15-15D','15F-12B','DEFM14A','SC TO-T','SC 14D9','SC 13E3'): filings.append((cik,a,b))
        elif b=='8-K' and c:
            for k in ('1.03','2.01','3.01','5.01'):
                if k in c: filings.append((cik,a,'8K_'+k))
E=pd.DataFrame(rows); E.to_parquet('entities.parquet'); pd.DataFrame(filings,columns=['cik','date','form']).to_parquet('delist_forms.parquet')
print(len(main),len(E))
