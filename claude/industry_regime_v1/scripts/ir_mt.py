import pandas as pd, numpy as np, json
from harness import dsr
R=pd.read_csv('ir_raw.csv'); NT=903
prev=pd.read_csv('trials_adj.csv').p.fillna(1).tolist()
p_new=R.p.where(~R.insufficient).fillna(1).values
allp=np.array(list(p_new)+prev+[1.0]*(NT-len(p_new)-len(prev)))
o=np.argsort(allp); q=np.empty(NT); ranked=allp[o]*NT/np.arange(1,NT+1); q[o]=np.minimum.accumulate(ranked[::-1])[::-1]
R['q_bh']=np.minimum(q[:len(R)],1); R['bonf']=np.minimum(R.p*NT,1)
var_sr=max(R.sr_m.var(),0.022090118909078936)
R['dsr']=[dsr(r.sr_m,r.f_n,r.skew,r.kurt,NT,var_sr) if r.sr_m==r.sr_m and not r.insufficient else np.nan for r in R.itertuples()]
# James-Stein shrinkage within groups (EW-P headline, per window)
E=R[(R.w=='EW')&(R['var']=='P')].copy()
for nm in 'dcf':
    E[f'{nm}_se']=E[f'{nm}_mean']/E[f'{nm}_t']; E[f'{nm}_shr']=np.nan
    for g,G in E[~E.insufficient].groupby('group'):
        x,se2=G[f'{nm}_mean'],G[f'{nm}_se']**2; tau2=max(0,x.var()-se2.mean()) if len(G)>1 else 0; mu=x.mean()
        E.loc[G.index,f'{nm}_shr']=mu+(tau2/(tau2+se2))*(x-mu)
R=R.merge(E[['id','d_shr','c_shr','f_shr']],on='id',how='left')
piv=lambda c: R.pivot_table(index='h',columns=['w','var'],values=c)
fm=piv('f_mean')
H=R[(R.w=='EW')&(R['var']=='P')].set_index('h')
H['N_sign']=fm[('EW','N')]>0; H['D_sign']=fm[('EW','D')]>0; H['LC_sign']=fm[('LC','P')]>0; H['LC_c_t']=piv('c_t')[('LC','P')]
H['pass']=(~H.insufficient)&(H.d_mean>0)&(H.c_mean>0)&(H.q_bh<0.10)&(H.dsr>0.95)&(H.f_net_mid>0)&H.N_sign&H.D_sign
H['sign_both']=(~H.insufficient)&(H.d_mean>0)&(H.c_mean>0)
R.to_csv('ir_all.csv',index=False); H.to_csv('ir_head.csv')
pct=lambda x: x*100
T=H[['regime','insufficient','ng','nb','d_n','d_mean','d_shr','d_t','c_n','c_mean','c_shr','c_t','f_mean','f_shr','f_t','f_off','diff_onoff','p','q_bh','bonf','dsr','f_net_low','f_net_mid','f_net_high','brw','turn','cap_usd','N_sign','D_sign','LC_sign','LC_c_t','sign_both','pass']].copy()
for c in ['d_mean','d_shr','c_mean','c_shr','f_mean','f_shr','f_off','diff_onoff','f_net_low','f_net_mid','f_net_high','brw']: T[c]=T[c]*100
print(T.round(3).to_string()); T.to_csv('ir_table.csv')
print('var_sr',var_sr,'pass',int(H['pass'].sum()),'sign_both',int(H.sign_both.sum()),'ins',list(H.index[H.insufficient]))
