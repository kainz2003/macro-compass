import pandas as pd, difflib, re, json
STOP={'INC','CORP','CO','LTD','THE','HLDGS','HLDG','HOLDINGS','HOLDING','GROUP','GRP','CP','COS','PLC','LP','LLC','&','OF','NEW','DEL','CL','A','B','SA','NV','TR','COM','DE','CORPORATION','COMPANY','LIMITED','INTL','INTERNATIONAL','TRUST','SHS','ORD','REIT','MD','N','V'}
def toks(s): return [t for t in re.sub(r'[^A-Z0-9 ]',' ',str(s).upper().replace('&',' ')).split() if t not in STOP]
def sim(a,b): return difflib.SequenceMatcher(None,' '.join(toks(a)),' '.join(toks(b))).ratio()
X=pd.read_parquet('master.parquet')
E=pd.read_parquet('entities.parquet').set_index('cik')
def best(c,k):
    if not isinstance(k,str) or k not in E.index: return None
    return max(sim(c,n) for n in [E.at[k,'name']]+[x['name'] for x in json.loads(E.at[k,'former'])])
X['sim']=[best(c,k) for c,k in zip(X.company,X.cik)]
drop=set()
for cik,g in X[X.cik.notna()].groupby('cik'):
    if len(g)<2: continue
    g=g.sort_values('sim',ascending=False)
    keep=[]
    for i,a in g.iterrows():
        bad=any(a.first_list<=b.last_list and b.first_list<=a.last_list and sim(a.company,b.company)<0.8 for b in keep)
        if bad: drop.add(i)
        else: keep.append(a)
X.loc[list(drop),'cik_basis']='conflict_dropped'; X.loc[list(drop),'cik']=None
X.to_parquet('master.parquet')
print('dropped',len(drop), X.loc[list(drop),['Ticker','company']].head(12).values.tolist())
print('mapped',X.cik.notna().mean().round(3), 'low-sim mapped (<0.5):',int((X.sim<0.5).sum()))
