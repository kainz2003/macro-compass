import pandas as pd, numpy as np
P=pd.read_parquet('features.parquet')
P=P.drop(columns=[c for c in ['lo','lo_n','wend','term_m','term_m_nosye','exit_type','term_val','obs_last_dt'] if c in P])
# ---- terminal treatment
U=pd.read_parquet('/tmp/claude-0/s/649389484484/scratchpad/cov/universe.parquet'); dep=set(U[U.departed].Ticker.str.replace('.','-',regex=False))
R=pd.read_csv('/home/user/macro-compass/claude/SMALL_CAP_FREE_RECOVERIES.csv',parse_dates=['final_price_date']); fin=dict(zip(R.ticker.str.replace('.','-',regex=False),R.final_price_date))
DF=pd.read_parquet('delist_forms.parquet'); DF['date']=pd.to_datetime(DF.date)
P=P.sort_values(['Ticker','dt']).reset_index(drop=True)
P['wend']=P.groupby(['Ticker','list']).m.transform('max')
def lastobs(col):
    o=P[P[col].notna()].groupby(['Ticker','list']).m.max().rename('_lo')
    return P.join(o,on=['Ticker','list'])['_lo']
P['lo']=lastobs('ret'); P['lo_n']=lastobs('ret_nosye')
P['obs_last_dt']=P.groupby(['Ticker','list']).obs_last.transform('max')
fd=P.Ticker.map(fin)
conf_obs=(~P.missing266)&((fd.isna()&P.Ticker.isin(dep)&(P.list<P.list.max()))|((P.obs_last_dt-fd).dt.days.abs()<=10))
gap=P.lo<P.wend
P['term_m']=np.where(gap&~conf_obs,P.lo,None)
P['term_m_nosye']=np.where((P.lo_n<P.wend)&(~conf_obs|(P.lo_n<P.lo)),P.lo_n,None)
# exit type from SEC forms around the last observation
ev=DF.merge(P[['cik','obs_last_dt']].drop_duplicates().dropna(),on='cik')
ev=ev[(ev.date>=ev.obs_last_dt-pd.Timedelta(days=60))&(ev.date<=ev.obs_last_dt+pd.Timedelta(days=180))]
def typ(fs):
    fs=set(fs)
    if '8K_1.03' in fs: return 'bankruptcy'
    if fs&{'8K_2.01','DEFM14A','SC TO-T','SC 14D9','SC 13E3'}: return 'merger'
    if '8K_3.01' in fs: return 'listing_failure'
    return 'unknown'
et=ev.groupby(['cik','obs_last_dt']).form.agg(typ).rename('exit_type').reset_index()
P=P.merge(et,on=['cik','obs_last_dt'],how='left'); P['exit_type']=P.exit_type.fillna('unknown')
mt=P.exit_type_missing.fillna('').str.lower()
P.loc[mt.str.contains('bankrupt'),'exit_type']='bankruptcy'; P.loc[mt.str.contains('merger'),'exit_type']='merger'; P.loc[mt.str.contains('listing'),'exit_type']='listing_failure'
P['term_val']=P.exit_type.map({'bankruptcy':-1.0,'listing_failure':-1.0,'merger':0.0}).fillna(-0.3)
P.to_parquet('features.parquet')
t=P.drop_duplicates(['Ticker','list'])
print('windows with unobserved exit (P):',int(t.term_m.notna().sum()),'(N):',int(t.term_m_nosye.notna().sum()),'of',len(t)); print(t[t.term_m.notna()].exit_type.value_counts().to_dict())
