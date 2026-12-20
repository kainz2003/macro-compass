import pandas as pd, numpy as np
exec(open('panel.py').read().split('# --- source months')[0])
S=pd.read_parquet('srcmonths.parquet')
# split sanity for raw-only sources
raw_only=S.src.isin(['sina','boris'])
rat=1+S.ret
near=lambda x: any(abs(x-k)/k<0.03 for k in [2,3,4,5,8,10,15,20,25,30,50,0.5,1/3,0.25,0.2,0.1,0.05,1/15,0.04,1/30,0.02])
bad=raw_only & ((rat>2.5)|(rat<0.4)) & rat.apply(lambda x: near(x) if x==x else False)
S.loc[bad,'ret']=np.nan; print('split-suspect months nulled',int(bad.sum()))
S=S.dropna(subset=['ret'])
# raw-price return within source (prior month raw), to verify extreme moves
S=S.sort_values(['src','Ticker','m']); pr=S.groupby(['src','Ticker']).raw.shift(1); pm=S.groupby(['src','Ticker']).m.shift(1)
S['rawret']=np.where(pm==(S.m-1),S.raw/pr-1,np.nan)
def pick(S):
    S=S.copy(); med=S.groupby(['Ticker','m']).ret.transform('median'); ns=S.groupby(['Ticker','m']).ret.transform('size')
    S['dev']=(S.ret-med).abs()
    ext=(S.ret>1.0)|(S.ret<-0.75)
    ok_single=(ns==1)&(~ext|((S.rawret-S.ret).abs()<0.1))
    ok_multi=(ns>1)&(S.dev<=0.1+0.1*med.abs())
    S['ok']=(ok_single|ok_multi)&(S.ret<10)
    return S
A=pick(S); print('rejected source-months',int((~A.ok).sum()),'of',len(A))
best=A[A.ok].sort_values('pri').drop_duplicates(['Ticker','m'])
best[['Ticker','m','ret','src','raw','dvol']].assign(m=best.m.astype(str)).to_parquet('allrets.parquet')
B=pick(S[S.src!='sye3124'])
nos=B[B.ok].sort_values('pri').drop_duplicates(['Ticker','m'])[['Ticker','m','ret','src']].rename(columns={'ret':'ret_nosye','src':'src_nosye'})
liq=S[S.src.isin(['yahoo','yahoo_cur','wiki','tsaustin','ehallmar','qks1lver','ericstanley','pystock','polygon'])].sort_values('pri').drop_duplicates(['Ticker','m'])[['Ticker','m','raw','dvol','sd','ami','hl','nd','last_date']]
P=P.merge(best[['Ticker','m','ret','src','last_date']].rename(columns={'last_date':'obs_last'}),on=['Ticker','m'],how='left').merge(nos,on=['Ticker','m'],how='left').merge(liq.drop(columns='last_date'),on=['Ticker','m'],how='left')
# fall back to sye3124 for price/liquidity when nothing else
sy=S[S.src=='sye3124'][['Ticker','m','raw','dvol','sd','ami']].rename(columns=lambda c: c if c in('Ticker','m') else c+'_s')
P=P.merge(sy,on=['Ticker','m'],how='left')
for c in ['raw','dvol','sd','ami']: P[c]=P[c].fillna(P[c+'_s'])
P=P.drop(columns=[c for c in P if c.endswith('_s')])
# terminal truncation for recovered names
R=pd.read_csv('/home/user/macro-compass/claude/SMALL_CAP_FREE_RECOVERIES.csv',parse_dates=['final_price_date'])
fin=dict(zip(R.ticker.str.replace('.','-',regex=False),R.final_price_date.dt.to_period('M')))
SM=pd.read_csv('/home/user/macro-compass/claude/SMALL_CAP_STILL_MISSING.csv',parse_dates=['last_price_date'])
SM['Ticker']=SM.ticker.str.replace('.','-',regex=False)
lp=dict(zip(SM.Ticker,SM.last_price_date.dt.to_period('M')))
cut=P.Ticker.map(fin); P.loc[cut.notna()&(P.m>cut),['ret','ret_nosye']]=np.nan
cut2=P.Ticker.map(lp); P.loc[P.Ticker.isin(lp)&((P.m>cut2)|cut2.isna()),['ret','ret_nosye']]=np.nan
P['missing266']=P.Ticker.isin(set(SM.Ticker))
P['exit_type_missing']=P.Ticker.map(dict(zip(SM.Ticker,SM.delist_type)))
C=pd.read_csv('/tmp/claude-0/s/649389484484/scratchpad/rec/continuation.csv'); c4=pd.read_csv('/tmp/claude-0/s/649389484484/scratchpad/rec/cont4.csv')
P['cont181']=P.Ticker.isin(set(C[C.resolved].ticker.str.replace('.','-',regex=False)))
P['rename21']=P.Ticker.isin(set(c4[c4.status=='confirmed'].ticker.str.replace('.','-',regex=False)))
P['m']=P.m.astype(str)
P.to_parquet('panel_base.parquet')
print(len(P),'rows; ret coverage',P.ret.notna().mean().round(3),'no-sye coverage',P.ret_nosye.notna().mean().round(3))
print(P.groupby(P.m.str[:4]).ret.apply(lambda x:x.notna().mean()).round(3).to_dict())
print(P.src.value_counts(normalize=True).round(3).to_dict())
