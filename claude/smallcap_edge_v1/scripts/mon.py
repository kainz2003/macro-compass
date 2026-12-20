import pandas as pd, numpy as np, sys, glob
def mon(src):
    d=pd.read_parquet(f'lib/{src}.parquet')
    d=d[(d.date>='2009-06-01')&(d.date<='2026-12-31')&(d.close>0)].sort_values(['Ticker','date']).drop_duplicates(['Ticker','date'],keep='last')
    if 'adj' not in d or d['adj'].isna().all(): d['adj']=d['close']
    d['adj']=d['adj'].where(d['adj']>0, np.nan)
    d['adjf']=d['adj'].fillna(d['close'])
    gap=d.date.diff().dt.days.gt(30)|d.Ticker.ne(d.Ticker.shift())
    d['seg']=gap.cumsum()
    d['r']=d.groupby('seg').adjf.pct_change()
    pxc=d['raw'] if 'raw' in d else d['close']
    d['px']=pxc
    d['dv']=d.px*d.volume.fillna(0)
    d['ami']=(d.r.abs()/d.dv.replace(0,np.nan))
    d['m']=d.date.dt.to_period('M')
    g=d.groupby(['Ticker','seg','m'])
    M=g.agg(last_date=('date','max'),raw=('px','last'),adj=('adjf','last'),nd=('date','size'),dvol=('dv','sum'),sd=('r','std'),ami=('ami','mean'),
            maxr=('r','max')).reset_index()
    if 'high' in d:
        d['hl']=(d.high/d.low-1).where(d.low>0); M=M.merge(d.groupby(['Ticker','seg','m']).hl.mean().rename('hl').reset_index(),how='left')
    M['ret']=M.groupby('seg').adj.pct_change()
    first=M.groupby('seg').m.transform('min'); M.loc[M.m==first,'ret']=np.nan
    M['src']=src; M.to_parquet(f'mon/{src}.parquet'); print(src,len(M),flush=True)
import os; os.makedirs('mon',exist_ok=True)
for s in sys.argv[1:]: mon(s)
