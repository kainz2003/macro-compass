import pandas as pd, numpy as np, json, sys
from harness import *
F=pd.read_parquet('prep.parquet')
RV={v:build_returns(F,v) for v in 'PXN'}
F['nsize']=-F.lsize
SIG=[('bm',1,'value'),('ep',1,'value'),('ebitda_ev',1,'value'),('fcfp',1,'value'),('roa',1,'quality'),('gpa',1,'quality'),('accr',-1,'quality'),('lev',-1,'quality'),('fscore',1,'quality'),
 ('mom12_1',1,'momentum'),('mom_ind',1,'momentum'),('vol3',-1,'lowvol'),('ag',-1,'investment'),('nsize',1,'size'),
 ('VQ',1,'combo'),('VM',1,'combo'),('QM',1,'combo'),('VQM',1,'combo'),('VAL',1,'combo'),('QUA',1,'combo'),
 ('issue',-1,'statements'),('buyback',1,'statements'),('dgm',1,'statements'),('dwc',-1,'statements'),('ami3',1,'liquidity'),('dv3',-1,'liquidity')]
res=[]
for sig,d,fam in SIG:
    for v in 'PXN':
        o=sort_ls(F,sig,RV[v],F.SC.values,direction=d,cost_sc='all' if v=='P' else None)
        s=summarize(o['ls']); s.update(sig=sig,fam=fam,variant=v,universe='SC',lo_mean=o['lo'].mean(),lo_t=nw_t(o['lo']))
        if v=='P':
            s['turn']=o['turn'].mean()
            for sc in ['low','mid','high']:
                net=(o['ls']-o['cost_'+sc].reindex(o['ls'].index).fillna(0)); s['net_'+sc]=net.mean(); s['net_t_'+sc]=nw_t(net)
            r=o['ls'].dropna(); s['skew']=float(r.skew()); s['kurt']=float(r.kurt()+3)
            o['ls'].to_frame('ls').assign(lo=o['lo']).to_parquet(f'series/{sig}_SC.parquet')
        log_trial({'id':f'{sig}|SC|{v}',**{k:s[k] for k in ['n','mean','t','sr_ann']}}); res.append(s)
# runway: within unprofitable SC names only
for v in 'PXN':
    o=sort_ls(F,'runway',RV[v],(F.SC&F.unprof.astype(bool)).values,direction=1,minleg=15)
    s=summarize(o['ls']); s.update(sig='runway',fam='statements',variant=v,universe='SC_unprof'); log_trial({'id':f'runway|SC_unprof|{v}',**{k:s[k] for k in ['n','mean','t','sr_ann']}}); res.append(s)
pd.DataFrame(res).to_csv('res1.csv',index=False)
R=pd.DataFrame(res); print(R[R.variant=='P'][['sig','n','mean','t','sr_ann','S1','S2','S3','net_mid','net_t_mid','turn']].round(4).to_string())
print(R.pivot(index='sig',columns='variant',values='t').round(2).to_string())
