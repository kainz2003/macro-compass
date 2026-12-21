import pandas as pd, numpy as np, json, os, re, time, urllib.request, threading
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/649389484484/scratchpad'; UA=os.environ['SEC_USER_AGENT']
mi=pd.read_parquet('data/sp_membership_intervals.parquet'); mi['end']=mi.end.fillna(pd.Timestamp('2099-01-01'))
L=mi[(mi.end>='1996-01-01')].copy()
L['base']=L.ticker.str.split('-').str[0].str.split('_').str[0].str.split('#').str[0]
L['dl']=pd.to_datetime(L.ticker.str.extract(r'-(\d{6})')[0],format='%Y%m',errors='coerce')
ct=json.load(open(f'{S}/ns3/data/company_tickers.json')); sec={v['ticker'].replace('.','-'):int(v['cik_str']) for v in ct.values()}
w=pd.read_parquet('data/wikidata_cik.parquet').dropna(subset=['tick']); w['tick']=w.tick.str.upper().str.replace('.','-'); w['cik']=w.cik.astype(int)
_l=threading.Lock(); _t=[0.0]
def subs(c):
    f=f'subs/{c}.json'
    if not os.path.exists(f):
        with _l:
            d=0.13-(time.time()-_t[0]); time.sleep(max(d,0)); _t[0]=time.time()
        try: open(f,'wb').write(urllib.request.urlopen(urllib.request.Request(f'https://data.sec.gov/submissions/CIK{c:010d}.json',headers={'User-Agent':UA}),timeout=60).read())
        except Exception: return c,None
    j=json.load(open(f)); r=j['filings']['recent']; fl=j['filings'].get('files',[])
    fd=list(r['filingDate'])+[x['filingFrom'] for x in fl]+[x['filingTo'] for x in fl]
    return c,dict(name=j['name'],sic=j.get('sic'),former=j.get('formerNames',[]),first=min(fd) if fd else None,last=max(fd) if fd else None)
cand=set(sec[t] for t in L.base if t in sec)|set(w[w.tick.isin(L.base)].cik)
with ThreadPoolExecutor(6) as ex: SUB={c:v for c,v in ex.map(subs,sorted(cand)) if v}
json.dump({str(k):v for k,v in SUB.items()},open('data/subs_meta.json','w'))
rows=[]
for r in L.itertuples():
    c=None; how=None
    if pd.isna(r.dl):
        if r.base in sec: c,how=sec[r.base],'sec_current'
    else:
        for cc in w[w.tick==r.base].cik.unique():
            m=SUB.get(cc)
            if m and m['last'] and abs((pd.Timestamp(m['last'])-r.dl).days)<=550 and pd.Timestamp(m['first'])<=max(r.start,pd.Timestamp('1996-06-30')): c,how=cc,'wikidata_validated'; break
        if c is None and r.base in sec:
            m=SUB.get(sec[r.base])
            if m and m['last'] and abs((pd.Timestamp(m['last'])-r.dl).days)<=550: c,how=sec[r.base],'sec_validated'
    rows.append(dict(label=r.ticker,start=r.start,end=r.end,dl=r.dl,cik=c,how=how))
M=pd.DataFrame(rows); M.to_parquet('data/label_cik.parquet')
mm=[]
for r in M.itertuples():
    for p in pd.period_range(max(r.start,pd.Timestamp('1996-01-01')),min(r.end,pd.Timestamp('2026-11-30')),freq='M'): mm.append((p,pd.notna(r.cik),pd.notna(r.dl)))
mm=pd.DataFrame(mm,columns=['m','mapped','dead'])
rit=pd.read_excel('data/IPO-age.xlsx'); perm=pd.concat([pd.read_csv('repos/sp500-data/'+f) for f in ['crsp_permnos.csv','pre1996/members_19960102.csv','pre1996/membership.csv']])[['label','permno']].drop_duplicates('label')
rp=pd.to_numeric(rit['CRSP Perm'],errors='coerce'); hit=M.label.map(perm.set_index('label').permno).isin(rp)
print(json.dumps(dict(labels_1996_2009=len(M),labels_dead=int(M.dl.notna().sum()),mapped=int(M.cik.notna().sum()),mapped_dead=int((M.cik.notna()&M.dl.notna()).sum()),
  by_how=M.how.value_counts().to_dict(),member_month_cov=round(float(mm.mapped.mean()),3),member_month_cov_dead=round(float(mm[mm.dead].mapped.mean()),3),
  cov_by_year={str(y):round(float(g.mapped.mean()),2) for y,g in mm.groupby(mm.m.dt.year)},
  labels_with_permno=int(M.label.isin(perm.label).sum()),ritter_founding_matches=int(hit.sum()))))
