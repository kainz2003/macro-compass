import pandas as pd, numpy as np, json, re, difflib
Mb=pd.read_parquet('/tmp/claude-0/s/649389484484/scratchpad/cov/members.parquet'); Mb['list']=pd.to_datetime(Mb['list'])
Mb['Ticker']=Mb.Ticker.str.replace('.','-',regex=False)
X=pd.read_parquet('master.parquet'); X['Ticker']=X.Ticker.str.replace('.','-',regex=False)
E=pd.read_parquet('entities.parquet').set_index('cik')
lists=sorted(Mb['list'].unique())
# holding window per list: from first month-end after list to month before next list (2012 list covers through 2014-06)
win={}
for i,L in enumerate(lists):
    nxt=lists[i+1] if i+1<len(lists) else pd.Timestamp('2024-06-28')
    win[L]=pd.period_range(pd.Timestamp(L).to_period('M')+1, pd.Timestamp(nxt).to_period('M'),freq='M')
rows=[(t,c,L,m) for t,c,L in zip(Mb.Ticker,Mb.Company,Mb['list']) for m in win[L]]
P=pd.DataFrame(rows,columns=['Ticker','company','list','m'])
P=P.merge(X[['Ticker','cik','cik_basis','departed','last_list']],on='Ticker',how='left')
# --- source months
STOP={'INC','CORP','CO','LTD','THE','HLDGS','HOLDINGS','GROUP','PLC','LP','LLC','CL','A','B','COM','CORPORATION','COMPANY','INTL','INTERNATIONAL','TRUST'}
def nk(s): return ' '.join(w for w in re.sub(r'[^A-Z0-9 ]',' ',str(s).upper()).split() if w not in STOP)
def sim(a,b): return difflib.SequenceMatcher(None,nk(a),nk(b)).ratio()
ym=pd.read_parquet('lib/yahoo_meta.parquet').set_index('Ticker')
last23=set(Mb[Mb['list']==lists[-1]].Ticker)
names={}
for t,c,k in zip(X.Ticker,X.company,X.cik):
    ns=[c]
    if isinstance(k,str) and k in E.index: ns+=[E.at[k,'name']]+[x['name'] for x in json.loads(E.at[k,'former'])]
    names[t]=ns
def yok(t):
    if t not in ym.index: return False
    ln=ym.at[t,'longName'] or ym.at[t,'shortName']
    return (t in last23) or max(sim(ln,n) for n in names.get(t,[t]))>=0.5
yvalid={t for t in set(P.Ticker) if yok(t)}
PRI=['yahoo','wiki','tsaustin','ehallmar','qks1lver','ericstanley','polygon','pystock','boris','sina','yahoo_cur','sye3124']
listdates=Mb.groupby('Ticker')['list'].agg(list).to_dict()
parts=[]
for s in PRI:
    src='yahoo' if s=='yahoo_cur' else s
    M=pd.read_parquet(f'mon/{src}.parquet')
    if s=='yahoo': M=M[M.Ticker.isin(yvalid)]
    if s=='yahoo_cur':
        # CIK current tickers (renamed companies), validated against the SEC current name
        cmap=[]
        for k,g in X[X.cik.notna()].groupby('cik'):
            if k not in E.index: continue
            for ct in str(E.at[k,'tickers']).split(';')[:2]:
                ct=ct.upper().replace('.','-')
                if ct and ct in ym.index and sim(ym.at[ct,'longName'] or ym.at[ct,'shortName'],E.at[k,'name'])>=0.5:
                    for t in g.Ticker:
                        if t!=ct: cmap.append((ct,t))
        cm=pd.DataFrame(cmap,columns=['ct','Ticker']); M=M.rename(columns={'Ticker':'ct'}).merge(cm,on='ct')
    else:
        # identity: keep only segments live at one of the ticker's Russell list dates (+-31d)
        seg=M.groupby(['Ticker','seg']).agg(a=('last_date','min'),b=('last_date','max')).reset_index()
        seg['a']=seg.a-pd.Timedelta(days=31)
        ok=[any(a<=L+pd.Timedelta(days=31) and b>=L-pd.Timedelta(days=31) for L in listdates.get(t,[])) for t,a,b in zip(seg.Ticker,seg.a,seg.b)]
        M=M.merge(seg[ok][['Ticker','seg']],on=['Ticker','seg'])
    M['src']=s; M['pri']=PRI.index(s); parts.append(M.drop(columns=['seg']+(['ct'] if 'ct' in M else [])))
S=pd.concat(parts)
S=S[S.Ticker.isin(set(P.Ticker))]
S.to_parquet('srcmonths.parquet')
print('source rows',len(S), S.src.value_counts().to_dict())
