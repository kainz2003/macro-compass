import pandas as pd, numpy as np
from harness import *
F=pd.read_parquet('prep.parquet'); RV={v:build_returns(F,v) for v in 'PXN'}
F['nsize']=-F.lsize
fq=F.groupby('m').lev.rank(pct=True)
FILT={'all':np.ones(len(F),bool),'profitable':(F.ni>0).values,'ex_highlev':(fq<=0.8).fillna(False).values,'ex_lowF':(F.fscore>3).values,
      'quality_all3':((F.ni>0)&(fq<=0.8)&(F.fscore>3)).values}
res=[]
for fn,mask in FILT.items():
    for v in 'PXN':
        o=sort_ls(F,'nsize',RV[v],F.SC.values&mask,direction=1)
        s=summarize(o['ls']); s.update(test='size_within_SC',filter=fn,variant=v); res.append(s); log_trial({'id':f'size_within_SC|{fn}|{v}',**{k:s[k] for k in ['n','mean','t','sr_ann']}})
        # SC (filtered) EW minus large-cap EW
        r=RV[v]; sc=F[F.SC.values&mask].assign(r=r).groupby('m').r.mean(); lc=F[F.LC.values&F.pmin.values].assign(r=r).groupby('m').r.mean()
        d=(sc-lc); d.index=[str(pd.Period(i,'M')+1) for i in d.index]; d=d[(d.index>=DEV[0])&(d.index<=DEV[1])]
        s=summarize(d); s.update(test='SC_minus_LC',filter=fn,variant=v); res.append(s); log_trial({'id':f'SC_minus_LC|{fn}|{v}',**{k:s[k] for k in ['n','mean','t','sr_ann']}})
        if v=='P': d.to_frame('ls').to_parquet(f'series/SCmLC_{fn}.parquet')
R=pd.DataFrame(res); R.to_csv('res2.csv',index=False)
print(R[R.variant=='P'][['test','filter','n','mean','t','S1','S2','S3']].round(4).to_string())
print(R.pivot_table(index=['test','filter'],columns='variant',values='t').round(2).to_string())
