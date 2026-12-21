import pandas as pd, numpy as np, json, os, re, urllib.request, io, time, threading
from concurrent.futures import ThreadPoolExecutor
UA=os.environ['SEC_USER_AGENT']
def get(u,f,ua='research-script/1.0 (academic)'):
    if not os.path.exists(f): open(f,'wb').write(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':ua}),timeout=300).read())
    return open(f,'rb').read()
# Wikipedia S&P 500 changes table (removed ticker + name + date)
h=get('https://en.wikipedia.org/w/index.php?title=List_of_S%26P_500_companies&action=raw','data/wiki_sp500.txt').decode()
tabs=pd.read_html(io.StringIO(get('https://en.wikipedia.org/wiki/Historical_components_of_the_S%26P_500','data/wiki_hist.html').decode()))
ch=tabs[0].copy(); ch.columns=['date','add_t','add_n','rem_t','rem_n','reason','refs']
ch['date']=pd.to_datetime(ch.date,errors='coerce'); rem=ch.dropna(subset=['rem_t','rem_n'])[['date','rem_t','rem_n']]
# SEC name index (includes former names)
cl=get('https://www.sec.gov/Archives/edgar/cik-lookup-data.txt','data/cik-lookup-data.txt',UA).decode('latin1').splitlines()
norm=lambda s: re.sub(r'\b(inc|corp|corporation|co|company|ltd|the|plc|llc|lp|holdings?|group|incorporated)\b','',re.sub(r'[^a-z0-9 ]',' ',str(s).lower().replace('&','and'))).split()
idx={}
for l in cl:
    p=l.rsplit(':',2)
    if len(p)>=2 and p[-2].isdigit(): idx.setdefault(' '.join(norm(p[0])),set()).add(int(p[-2]))
M=pd.read_parquet('data/label_cik.parquet'); SUB={int(k):v for k,v in json.load(open('data/subs_meta.json')).items()}
_l=threading.Lock(); _t=[0.0]
def subs(c):
    f=f'subs/{c}.json'
    if not os.path.exists(f):
        with _l:
            time.sleep(max(0.13-(time.time()-_t[0]),0)); _t[0]=time.time()
        try: open(f,'wb').write(urllib.request.urlopen(urllib.request.Request(f'https://data.sec.gov/submissions/CIK{c:010d}.json',headers={'User-Agent':UA}),timeout=60).read())
        except Exception: return c,None
    j=json.load(open(f)); r=j['filings']['recent']; fl=j['filings'].get('files',[])
    fd=list(r['filingDate'])+[x['filingFrom'] for x in fl]+[x['filingTo'] for x in fl]
    return c,dict(name=j['name'],sic=j.get('sic'),former=j.get('formerNames',[]),first=min(fd) if fd else None,last=max(fd) if fd else None)
dead=M[M.cik.isna()&M.dl.notna()].copy(); dead['base']=dead.label.str.split('-').str[0]
cand={}
for r in dead.itertuples():
    rr=rem[(rem.rem_t.str.upper()==r.base)&((rem.date-r.dl).abs().dt.days<=120)]
    if len(rr): cand[r.label]=(rr.rem_n.iloc[0],idx.get(' '.join(norm(rr.rem_n.iloc[0])),set()))
need=sorted(set().union(*[v[1] for v in cand.values()])-set(SUB))
with ThreadPoolExecutor(6) as ex:
    for c,v in ex.map(subs,need):
        if v: SUB[c]=v
json.dump({str(k):v for k,v in SUB.items()},open('data/subs_meta.json','w'))
hit=0
for lab,(nm,cs) in cand.items():
    r=M[M.label==lab].iloc[0]; ok=[c for c in cs if c in SUB and SUB[c]['last'] and abs((pd.Timestamp(SUB[c]['last'])-r.dl).days)<=550]
    if len(ok)==1: M.loc[M.label==lab,['cik','how']]=[ok[0],'wikipedia_name_validated']; hit+=1
M.to_parquet('data/label_cik.parquet')
mm=[]
for r in M.itertuples():
    for p in pd.period_range(max(r.start,pd.Timestamp('1996-01-01')),min(r.end,pd.Timestamp('2026-11-30')),freq='M'): mm.append((p,pd.notna(r.cik),pd.notna(r.dl)))
mm=pd.DataFrame(mm,columns=['m','mapped','dead'])
print(json.dumps(dict(wiki_removals=len(rem),wiki_removal_min=str(rem.date.min().date()),dead_unmapped=len(dead),dead_with_wiki_name=len(cand),new_validated=hit,
 by_how=M.how.value_counts().to_dict(),member_month_cov=round(float(mm.mapped.mean()),3),cov_dead=round(float(mm[mm.dead].mapped.mean()),3),
 cov_by_year={str(y):round(float(g.mapped.mean()),2) for y,g in mm.groupby(mm.m.dt.year)})))
