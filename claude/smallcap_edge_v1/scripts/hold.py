# HOLDOUT 2022-07..2024-06 -- opened once, for pre-ranked near-miss candidates only (informational)
import pandas as pd, numpy as np, json
from harness import *
F=pd.read_parquet('prep.parquet'); RV={v:build_returns(F,v) for v in 'PXN'}
F['liq']=-np.log(F.ami3.clip(lower=1e-12))
Mb=pd.read_parquet('/tmp/claude-0/s/649389484484/scratchpad/cov/members.parquet'); Mb['Ticker']=Mb.Ticker.str.replace('.','-',regex=False); Mb['list']=pd.to_datetime(Mb['list'])
lists=sorted(Mb['list'].unique()); prevmem={L:set(Mb[Mb['list']==lists[i-1]].Ticker) if i else set() for i,L in enumerate(lists)}
F['add6']=[(t not in prevmem[pd.Timestamp(L)]) and pd.Timestamp(L)!=lists[0] for t,L in zip(F.Ticker,F['list'])]
F['add6']=F.add6&((pd.PeriodIndex(F.m,freq='M')-pd.PeriodIndex(pd.to_datetime(F['list']),freq='M')).map(lambda x:x.n)<=6)
out=[]
for v in 'PXN':
    for sig,d,nm in [('liq',1,'liquid_minus_illiquid'),('gpa',1,'gpa')]:
        o=sort_ls(F,sig,RV[v],F.SC.values,direction=d,period=HOLD,cost_sc='mid')
        net=o['ls']-o['cost_mid']
        out.append(dict(cand=nm,run=v,n=int(o['ls'].notna().sum()),ls=o['ls'].mean(),ls_t=nw_t(o['ls']),net_mid=net.mean(),lo=o['lo'].mean(),lo_t=nw_t(o['lo'])))
    d=F[F.SC].assign(r=RV[v]); b=d[d.add6].groupby('m').r.mean()-d[~d.add6].groupby('m').r.mean(); a=d[~d.add6].groupby('m').r.mean()-d.groupby('m').r.mean()
    for nm,s in [('SC_additions_minus_rest',b),('SC_ex_additions_minus_SC',a)]:
        s.index=[str(pd.Period(i,'M')+1) for i in s.index]; s=s[(s.index>=HOLD[0])&(s.index<=HOLD[1])].dropna()
        out.append(dict(cand=nm,run=v,n=len(s),ls=s.mean(),ls_t=nw_t(s) if len(s)>=12 else np.nan))
R=pd.DataFrame(out); R.to_csv('holdout.csv',index=False); print(R.round(4).to_string())
for _,r in R.iterrows(): log_trial({'id':f"holdout|{r.cand}|{r.run}",'n':r.n,'mean':r.ls,'t':r.ls_t,'sr_ann':np.nan})
