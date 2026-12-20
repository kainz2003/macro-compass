import pandas as pd, numpy as np
from harness import *
F=pd.read_parquet('prep.parquet'); r=build_returns(F,'P'); F['r']=r
AR=pd.read_parquet('allrets.parquet').set_index(['Ticker','m']).ret
Mb=pd.read_parquet('/tmp/claude-0/s/649389484484/scratchpad/cov/members.parquet'); Mb['Ticker']=Mb.Ticker.str.replace('.','-',regex=False); Mb['list']=pd.to_datetime(Mb['list'])
lists=sorted(Mb['list'].unique()); mem={L:set(Mb[Mb['list']==L].Ticker) for L in lists}
scew=F[F.SC].groupby('m').r.mean(); scew.index=[str(pd.Period(i,'M')+1) for i in scew.index]   # SC EW return in month (index=return month)
res=[]
def ev_series(rows,horizon):
    # rows: list of (Ticker, first return month); equal-weight event portfolio in calendar time minus SC EW
    cal={}
    for t,m0 in rows:
        for h in range(horizon):
            m=str(pd.Period(m0,'M')+h); x=AR.get((t,m))
            if x is not None and x==x: cal.setdefault(m,[]).append(x)
    s=pd.Series({m:np.mean(v) for m,v in cal.items() if len(v)>=10}).sort_index()
    return (s-scew.reindex(s.index)).dropna()
for i in range(1,len(lists)):
    pass
dele=[(t,str(pd.Timestamp(L).to_period('M')+1)) for i,L in enumerate(lists[1:],1) for t in mem[lists[i-1]]-mem[L]]
add=[(t,str(pd.Timestamp(L).to_period('M')+1)) for i,L in enumerate(lists[1:],1) for t in mem[L]-mem[lists[i-1]]]
for nm,rows in [('deletion_drift_6m',dele),('addition_drift_6m',add)]:
    s=ev_series(rows,6); s=s[(s.index>=DEV[0])&(s.index<=DEV[1])]
    x=summarize(s); x.update(test=nm,n_events=len(rows)); res.append(x); log_trial({'id':f'event|{nm}|P',**{k:x[k] for k in ['n','mean','t','sr_ann']}}); s.to_frame('ls').to_parquet(f'series/{nm}.parquet')
# insider net open-market buying (filed in last 3 months) within SC: long-only vs SC EW, and buyers minus non-buyers
F['insb']=(F.ins3>0).astype(float)
d=F[F.SC&F.r.notna()]; g=d.groupby(['m','insb']).r.mean().unstack(); g.index=[str(pd.Period(i,'M')+1) for i in g.index]
for nm,s in [('insider_buy_minus_SC',g[1.0]-scew.reindex(g.index)),('insider_buy_minus_none',g[1.0]-g[0.0])]:
    s=s.dropna(); s=s[(s.index>=DEV[0])&(s.index<=DEV[1])]; x=summarize(s); x.update(test=nm,n_events=int(d.insb.sum())); res.append(x); log_trial({'id':f'event|{nm}|P',**{k:x[k] for k in ['n','mean','t','sr_ann']}}); s.to_frame('ls').to_parquet(f'series/{nm}.parquet')
# January: SC minus LC in January vs other months
sl=pd.read_parquet('series/SCmLC_all.parquet').ls
jan=sl[[i.endswith('-01') for i in sl.index]]; oth=sl[[not i.endswith('-01') for i in sl.index]]
from scipy import stats
x={'test':'january_SC_minus_LC','n':len(jan),'mean':jan.mean(),'t':stats.ttest_1samp(jan,0).statistic,'mean_other':oth.mean(),'diff_t':stats.ttest_ind(jan,oth,equal_var=False).statistic}
res.append(x); log_trial({'id':'event|january_SC_minus_LC|P','n':len(jan),'mean':jan.mean(),'t':x['t'],'sr_ann':np.nan})
# turn-of-year proxy: December losers in SC (tax-loss) -> January rebound; Q1(Dec 12m return) in January minus SC
d=F[F.SC&F.m.str.endswith('-12')].copy(); d['q']=d.groupby('m').mom12_1.rank(pct=True)
tl=d[d.q<=0.2].groupby('m').r.mean()-d.groupby('m').r.mean(); x=summarize(pd.Series(tl.values,index=[str(pd.Period(i,'M')+1) for i in tl.index]))
x.update(test='tax_loss_jan_rebound'); res.append(x); log_trial({'id':'event|tax_loss_jan_rebound|P',**{k:x[k] for k in ['n','mean','t','sr_ann']}})
R=pd.DataFrame(res); R.to_csv('res4.csv',index=False); print(R[['test','n','mean','t','S1','S2','S3','n_events','mean_other','diff_t']].round(4).to_string())
