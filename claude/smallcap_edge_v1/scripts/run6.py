import pandas as pd, numpy as np
from harness import *
F=pd.read_parquet('prep.parquet'); RV={v:build_returns(F,v) for v in 'PXN'}
F['liq']=-np.log(F.ami3.clip(lower=1e-12))      # high = liquid (reversed direction, discovered two-sided)
F['ldv3']=np.log(F.dv3.clip(lower=1))
Mb=pd.read_parquet('/tmp/claude-0/s/649389484484/scratchpad/cov/members.parquet'); Mb['Ticker']=Mb.Ticker.str.replace('.','-',regex=False); Mb['list']=pd.to_datetime(Mb['list'])
lists=sorted(Mb['list'].unique()); prevmem={L:set(Mb[Mb['list']==lists[i-1]].Ticker) if i else set() for i,L in enumerate(lists)}
F['new_add']=[ (t not in prevmem[pd.Timestamp(L)]) and pd.Timestamp(L)!=lists[0] for t,L in zip(F.Ticker,F['list'])]
F['mon_in']=(pd.PeriodIndex(F.m,freq='M')-pd.PeriodIndex(pd.to_datetime(F['list']),freq='M')).map(lambda x:x.n)
F['add6']=F.new_add&(F.mon_in<=6)
F['notadd']=(~F.add6).astype(float)   # long-only rule: hold SC excluding fresh additions
def capacity(o,F,univ,sig,direction,v='P'):
    # square-root impact on top of mid half-spread; find AUM where mean net LS return = 0
    d=F.loc[univ,['Ticker','m',sig,'dv3','vol3']].copy(); d['s']=d[sig]*direction; d['r']=RV[v][univ]
    d=d[(d.m>=str(pd.Period(DEV[0],'M')-1))&(d.m<=str(pd.Period(DEV[1],'M')-1))].dropna(subset=['s','r'])
    n=d.groupby('m').s.transform('size'); rk=d.groupby('m').s.rank(method='first'); d['qq']=np.minimum(((rk-1)/n*5).astype(int),4)
    L=d[d.qq.isin([0,4])].copy(); L['w']=np.where(L.qq==4,1,-1)/L.groupby(['m','qq']).Ticker.transform('size')
    W=L.pivot_table(index='m',columns='Ticker',values='w',fill_value=0); dW=W.diff().abs(); dW.iloc[0]=W.iloc[0].abs()
    ADV=L.pivot_table(index='m',columns='Ticker',values='dv3').reindex_like(dW).ffill().bfill(); SD=L.pivot_table(index='m',columns='Ticker',values='vol3').reindex_like(dW).ffill().bfill().fillna(0.03)
    hs=pd.DataFrame(cost_bps(ADV.values,'mid'),index=dW.index,columns=dW.columns)/1e4
    gross=o['ls'].mean()
    def net(aum):
        imp=SD*np.sqrt((aum*dW)/ADV.clip(lower=1e4))
        return gross-((dW*(hs+imp)).sum(axis=1)).mean()
    if net(1e5)<=0: return 0.0
    lo,hi=1e5,1e11
    for _ in range(50):
        mid=np.sqrt(lo*hi); (lo,hi)=(mid,hi) if net(mid)>0 else (lo,mid)
    return lo
res=[]
CANDS=[('liq',1,'liquid_minus_illiquid'),('ldv3',1,'highDV_minus_lowDV')]
for sig,d,nm in CANDS:
    for v in 'PXN':
        o=sort_ls(F,sig,RV[v],F.SC.values,direction=d,cost_sc='all')
        s=summarize(o['ls']); s.update(cand=nm,run=v,lo=o['lo'].mean(),lo_t=nw_t(o['lo']),turn=o['turn'].mean())
        for sc in ['low','mid','high']:
            net=o['ls']-o['cost_'+sc]; s['net_'+sc]=net.mean(); s['net_t_'+sc]=nw_t(net)
        if v=='P':
            s['capacity_usd']=capacity(o,F,F.SC.values,sig,d); o['ls'].to_frame('ls').assign(lo=o['lo']).to_parquet(f'series/cand_{nm}.parquet')
            r=o['ls'].dropna(); s['skew']=float(r.skew()); s['kurt']=float(r.kurt()+3)
        res.append(s); log_trial({'id':f'cand|{nm}|{v}',**{k:s[k] for k in ['n','mean','t','sr_ann']}})
    # robustness: sector exclusions, ex-2020-21, ex ticker-change cases (P)
    for rn,mask in [('ex_biotech',~F.biotech.astype(bool)),('ex_energy',~F.energy.astype(bool)),('ex_fin',~F.fin.astype(bool)),('ex_cont_rename',~(F.cont181|F.rename21)),('ex_derived_size',~F.size_derived.astype(bool))]:
        o=sort_ls(F,sig,RV['P'],F.SC.values&mask.values,direction=d); s=summarize(o['ls']); s.update(cand=nm,run=rn); res.append(s); log_trial({'id':f'cand|{nm}|{rn}',**{k:s[k] for k in ['n','mean','t','sr_ann']}})
    o=sort_ls(F,sig,RV['P'],F.SC.values,direction=d); x=o['ls'][~o['ls'].index.str[:4].isin(['2020','2021'])]; s=summarize(x); s.update(cand=nm,run='ex_2020_21'); res.append(s); log_trial({'id':f'cand|{nm}|ex_2020_21',**{k:s[k] for k in ['n','mean','t','sr_ann']}})
    # value-weighted check within SC: long-only liquid quintile vs SC EW already in lo
# additions-avoidance: SC excluding fresh additions minus SC EW (long-only, P/X/N), and short leg view
for v in 'PXN':
    r=RV[v]; d=F[F.SC].assign(r=r); a=d[~d.add6].groupby('m').r.mean()-d.groupby('m').r.mean(); b=d[d.add6].groupby('m').r.mean()-d[~d.add6].groupby('m').r.mean()
    for nm,s0 in [('SC_ex_additions_minus_SC',a),('SC_additions_minus_rest',b)]:
        s0.index=[str(pd.Period(i,'M')+1) for i in s0.index]; s0=s0[(s0.index>=DEV[0])&(s0.index<=DEV[1])].dropna()
        s=summarize(s0); s.update(cand=nm,run=v,n_add_avg=float(d[d.add6].groupby('m').size().mean())); res.append(s); log_trial({'id':f'cand|{nm}|{v}',**{k:s[k] for k in ['n','mean','t','sr_ann']}})
        if v=='P': s0.to_frame('ls').to_parquet(f'series/cand_{nm}.parquet')
for rn,mask in [('ex_biotech',~F.biotech.astype(bool)),('ex_energy',~F.energy.astype(bool)),('ex_fin',~F.fin.astype(bool))]:
    d=F[F.SC&mask].assign(r=RV['P']); b=d[d.add6].groupby('m').r.mean()-d[~d.add6].groupby('m').r.mean(); b.index=[str(pd.Period(i,'M')+1) for i in b.index]; b=b[(b.index>=DEV[0])&(b.index<=DEV[1])].dropna()
    s=summarize(b); s.update(cand='SC_additions_minus_rest',run=rn); res.append(s); log_trial({'id':f'cand|SC_additions_minus_rest|{rn}',**{k:s[k] for k in ['n','mean','t','sr_ann']}})
R=pd.DataFrame(res); R.to_csv('res6.csv',index=False)
pd.set_option('display.width',250)
print(R[['cand','run','n','mean','t','S1','S2','S3','lo','lo_t','turn','net_low','net_mid','net_high','net_t_mid','capacity_usd']].round(4).to_string())
