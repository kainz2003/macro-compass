import pandas as pd, numpy as np
P=pd.read_parquet('features.parquet')
P['lmcap']=np.log(P.mcap.where(P.mcap>0)); P['ldv']=np.log(P.dv3.where(P.dv3>0))
# derived size where shares missing: monthly cross-sectional fit log mcap ~ log ADV (flagged)
P['size_derived']=False
for m,g in P.groupby('m'):
    ok=g.lmcap.notna()&g.ldv.notna()
    if ok.sum()>100:
        b=np.polyfit(g.ldv[ok],g.lmcap[ok],1); miss=g.index[g.lmcap.isna()&g.ldv.notna()]
        P.loc[miss,'lsize']=np.polyval(b,P.loc[miss,'ldv']); P.loc[miss,'size_derived']=True
P['lsize']=P.lmcap.fillna(P.get('lsize'))
# Russell-2000 proxy fixed per list window: rank by size at first holding month with data
P=P.sort_values(['Ticker','list','m'])
fs=P.dropna(subset=['lsize']).groupby(['Ticker','list']).lsize.first().rename('size0').reset_index()
fs['rk']=fs.groupby('list').size0.rank(ascending=False)
P=P.merge(fs[['Ticker','list','rk']],on=['Ticker','list'],how='left')
P['SC']=P.rk>1000; P['LC']=P.rk<=1000
# dual-class: keep one line per CIK per month (most liquid)
P=P.sort_values('dv3',ascending=False); dup=P.cik.notna()&P.duplicated(['cik','m']); P=P[~dup]
P=P.sort_values(['Ticker','m']); P['issue']=np.log(P.shares/P.groupby('Ticker').shares.shift(12)); P.loc[P.groupby('Ticker').m.shift(12)!=(pd.PeriodIndex(P.m,freq='M')-12).astype(str),'issue']=np.nan
P['mom_ind']=P.mom12_1-P.groupby(['m','sic2']).mom12_1.transform('median')
def prk(c): return P.groupby('m')[c].rank(pct=True)
for c,s in [('bm',1),('ep',1),('ebitda_ev',1),('fcfp',1),('roa',1),('gpa',1),('accr',-1),('lev',-1),('fscore',1),('mom12_1',1)]:
    P['r_'+c]=prk(c) if s==1 else 1-prk(c)
P['VAL']=P[['r_bm','r_ep','r_ebitda_ev','r_fcfp']].mean(axis=1,skipna=True).where(P[['r_bm','r_ep','r_ebitda_ev','r_fcfp']].notna().sum(axis=1)>=2)
P['QUA']=P[['r_roa','r_gpa','r_accr','r_lev','r_fscore']].mean(axis=1).where(P[['r_roa','r_gpa','r_accr','r_lev','r_fscore']].notna().sum(axis=1)>=3)
P['VQ']=P[['VAL','QUA']].mean(axis=1,skipna=False); P['VM']=(P.VAL+P.r_mom12_1)/2; P['QM']=(P.QUA+P.r_mom12_1)/2; P['VQM']=(P.VAL+P.QUA+P.r_mom12_1)/3
P['pmin']=P.raw>=1.0
P['SC']=P.SC&P.pmin
P=P.reset_index(drop=True); P.to_parquet('prep.parquet')
print(len(P),'SC rows',int(P.SC.sum()),'avg SC names/month',round(P[P.SC].groupby('m').size().mean()),'derived size share in SC',round(P[P.SC].size_derived.mean(),3))
