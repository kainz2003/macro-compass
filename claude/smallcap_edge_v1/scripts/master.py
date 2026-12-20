import pandas as pd, json, re, difflib, collections
U=pd.read_parquet('/tmp/claude-0/s/649389484484/scratchpad/cov/universe.parquet')
E=pd.read_parquet('entities.parquet')
STOP={'INC','CORP','CO','LTD','THE','HLDGS','HLDG','HOLDINGS','HOLDING','GROUP','GRP','CP','COS','PLC','LP','LLC','&','OF','NEW','DEL','CL','A','B','SA','NV','TR','COM','DE','CORPORATION','COMPANY','LIMITED','INTL','INTERNATIONAL','TRUST','SHS','ORD','REIT','/DE/','DE/','MD','N','V'}
def toks(s): return [t for t in re.sub(r'[^A-Z0-9 ]',' ',str(s).upper().replace('&',' ')).split() if t not in STOP]
def sub(r,s):
    if s.startswith(r) or (len(r)>=3 and r in s): return True
    if len(r)>=3 and r[0]==s[0]:
        it=iter(s); return all(ch in it for ch in r)
    return False
def namematch(rn,sn):
    rt=toks(rn); st=toks(sn)
    while len(rt)>1 and len(rt[-1])<=2: rt=rt[:-1]
    return bool(rt) and len(st)>=len(rt) and all(sub(a,b) for a,b in zip(rt,st))
def sim(a,b): return difflib.SequenceMatcher(None,' '.join(toks(a)),' '.join(toks(b))).ratio()
E['allnames']=[[n]+[x['name'] for x in json.loads(f)] for n,f in zip(E.name,E.former)]
idx=collections.defaultdict(set)
for i,ns in zip(E.index,E.allnames):
    for n in ns:
        t=toks(n)
        if t: idx[t[0][:3]].add(i)
tick=collections.defaultdict(set)
for i,ts in zip(E.index,E.tickers):
    for t in str(ts).split(';'):
        if t: tick[t.upper().replace('.','-')].add(i)
known={}
B=pd.read_csv('/tmp/claude-0/s/649389484484/scratchpad/cov/baseline_1150.csv')
for t,p,ty in zip(B.ticker,B.permanent_id,B.permanent_id_type):
    if ty=='SEC CIK': known[t]=f'{int(float(p)):010d}'
for f in ['/tmp/claude-0/s/649389484484/scratchpad/rec/cik_overrides.csv']:
    o=pd.read_csv(f); known.update({t:f'{int(p):010d}' for t,p in zip(o.ticker,o.permanent_id)})
M=pd.read_csv('/home/user/macro-compass/claude/SMALL_CAP_MISSING_SECURITIES.csv')
for t,p,ty in zip(M.ticker,M.permanent_id,M.permanent_id_type):
    if ty=='SEC CIK' and t not in known: known[t]=f'{int(float(p)):010d}'
Ei=E.set_index('cik')
rows=[]
for r in U.itertuples():
    t=r.Ticker.replace('.','-'); ff,ll=str(r.first_list.date()),str(r.last_list.date())
    def active(i): return E.at[i,'per_first']<=ll and E.at[i,'per_last']>=str((r.first_list-pd.Timedelta(days=200)).date())
    cik=None; basis=None
    if t in known: cik,basis=known[t],'recovery_files'
    if not cik:
        c=[i for i in tick.get(t,()) if active(i) and max(sim(r.company,n) for n in E.at[i,'allnames'])>=0.45]
        if len(c)==1: cik,basis=E.at[c[0],'cik'],'current_ticker+name'
    if not cik:
        rt=toks(r.company)
        c=[i for i in idx.get(rt[0][:3] if rt else '',()) if any(namematch(r.company,n) for n in E.at[i,'allnames']) and active(i)]
        if len(c)>1:
            sc=sorted(((max(sim(r.company,n) for n in E.at[i,'allnames'])+(0.3 if i in tick.get(t,()) else 0),i) for i in c),reverse=True)
            if sc[0][0]-sc[1][0]>=0.15: c=[sc[0][1]]
        if len(c)==1: cik,basis=E.at[c[0],'cik'],'name_prefix+active'
        elif len(c)>1: basis=f'ambiguous:{len(c)}'
    rows.append(dict(Ticker=r.Ticker,company=r.company,first_list=r.first_list,last_list=r.last_list,departed=r.departed,cik=cik,cik_basis=basis,
        sec_name=Ei.at[cik,'name'] if cik in Ei.index else None,sic=Ei.at[cik,'sic'] if cik in Ei.index else None))
X=pd.DataFrame(rows); X.to_parquet('master.parquet')
print(X.cik_basis.fillna('none').str.split(':').str[0].value_counts().to_dict(), 'mapped',X.cik.notna().mean().round(3))
d=X[X.cik.notna()].groupby('cik').Ticker.nunique(); print('CIKs',len(d),'multi-ticker CIKs',(d>1).sum())
