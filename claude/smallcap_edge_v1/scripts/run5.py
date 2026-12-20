import pandas as pd, numpy as np
from harness import *
from sklearn.linear_model import LogisticRegression
F=pd.read_parquet('prep.parquet'); F['r']=build_returns(F,'P')
# exit event per ticker: last observed month (if before panel end) + type at that window
lo=F[F.ret.notna()].groupby('Ticker').m.max()
last=F.sort_values('m').groupby('Ticker').tail(1).set_index('Ticker')
ex=pd.DataFrame({'exit_m':lo,'etype':last.exit_type.reindex(lo.index)})
ex=ex[ex.exit_m<'2024-06']
F=F.join(ex,on='Ticker')
mm=pd.PeriodIndex(F.m,freq='M'); em=pd.PeriodIndex(F.exit_m.fillna('2099-01'),freq='M')
h=(em-mm).map(lambda x: x.n if hasattr(x,'n') else 9999) if False else np.array([(e-m).n for e,m in zip(em,mm)])
F['fail12']=((h>=1)&(h<=12)&F.etype.isin(['bankruptcy','listing_failure'])).astype(int)
F['acq12']=((h>=1)&(h<=12)&(F.etype=='merger')).astype(int)
F['lprice']=np.log(F.raw.clip(lower=0.01)); F['cash_a']=F.cash/F.assets
F['ami3']=np.log(F.ami3.clip(lower=1e-12))
X=['lsize','mom12_1','vol3','roa','lev','cash_a','lprice','ami3','unprof']
D=F[F.SC].copy()
import warnings; warnings.filterwarnings('ignore')
for c in X: D[c]=D[c].astype(float).replace([np.inf,-np.inf],np.nan); D[c]=D[c].clip(D[c].quantile(.01),D[c].quantile(.99)); D[c+'_na']=D[c].isna().astype(float); D[c]=D[c].fillna(D.groupby('m')[c].transform('median')).fillna(0)

XX=X+[c+'_na' for c in X]
years=range(2013,2023); preds=[]
for y in years:
    tr=D[D.m<=f'{y-2}-06']; te=D[(D.m>=f'{y-1}-07')&(D.m<=f'{y}-06')]   # 12-month purge between label horizon and test
    for tgt in ['fail12','acq12']:
        mdl=LogisticRegression(max_iter=2000,C=1.0).fit((tr[XX]-tr[XX].mean())/tr[XX].std().replace(0,1),tr[tgt])
        te=te.assign(**{'p_'+tgt:mdl.predict_proba((te[XX]-tr[XX].mean())/tr[XX].std().replace(0,1))[:,1]})
    preds.append(te[['Ticker','m','r','p_fail12','p_acq12','fail12','acq12','dv3']])
Pp=pd.concat(preds)
from sklearn.metrics import roc_auc_score
print('OOS AUC fail',round(roc_auc_score(Pp.fail12,Pp.p_fail12),3),'acq',round(roc_auc_score(Pp.acq12,Pp.p_acq12),3),'base rates',Pp.fail12.mean().round(4),Pp.acq12.mean().round(4))
res=[]
def rec(nm,s):
    s.index=[str(pd.Period(i,'M')+1) for i in s.index]; s=s[(s.index>=DEV[0])&(s.index<=DEV[1])]
    x=summarize(s); x['test']=nm; res.append(x); log_trial({'id':f'hazard|{nm}|P',**{k:x[k] for k in ['n','mean','t','sr_ann']}}); s.to_frame('ls').to_parquet(f'series/{nm}.parquet')
Pp['qf']=Pp.groupby('m').p_fail12.rank(pct=True); Pp['qa']=Pp.groupby('m').p_acq12.rank(pct=True)
ew=Pp.groupby('m').r.mean()
rec('avoid_top10_fail_hazard',Pp[Pp.qf<=0.9].groupby('m').r.mean()-ew)
rec('top10_fail_minus_rest',Pp[Pp.qf>0.9].groupby('m').r.mean()-Pp[Pp.qf<=0.9].groupby('m').r.mean())
rec('long_top10_acq_hazard',Pp[Pp.qa>0.9].groupby('m').r.mean()-ew)
for v in 'XN':   # data-caveat runs for the avoid-failure rule
    rv=build_returns(F,v); Pv=Pp.drop(columns='r').merge(F[['Ticker','m']].assign(rr=rv.values),on=['Ticker','m'])
    rec(f'avoid_top10_fail_hazard_{v}',Pv[Pv.qf<=0.9].groupby('m').rr.mean()-Pv.groupby('m').rr.mean())
R=pd.DataFrame(res); R.to_csv('res5.csv',index=False); print(R[['test','n','mean','t','sr_ann','S1','S2','S3']].round(4).to_string())
