import pandas as pd, numpy as np, glob
P=pd.read_parquet('panel_base.parquet'); P['dt']=pd.PeriodIndex(P.m,freq='M').to_timestamp(how='end').normalize()
P=P.drop_duplicates(['Ticker','m'])
X=pd.read_parquet('master.parquet'); X['Ticker']=X.Ticker.str.replace('.','-',regex=False)
P=P.merge(X[['Ticker','sic']],on='Ticker',how='left')
P=P.sort_values(['Ticker','dt']).reset_index(drop=True)
g=P.groupby('Ticker')
# ---- price signals (past data only)
lr=np.log1p(P.ret.clip(lower=-0.99))
P['lr']=lr
P['mom12_1']=g.lr.transform(lambda s: s.shift(1).rolling(11,min_periods=8).sum())
P['rev1']=P.ret
P['vol3']=g.sd.transform(lambda s: s.rolling(3,min_periods=2).mean())
P['dv3']=g.dvol.transform(lambda s: s.rolling(3,min_periods=1).mean())/21
P['ami3']=g.ami.transform(lambda s: s.rolling(3,min_periods=1).mean())
P['fwd']=g.ret.shift(-1); P['fwd_nosye']=g.ret_nosye.shift(-1)
P['m_next']=g.m.shift(-1)
# ---- shares & market cap (PIT)
I=pd.read_parquet('fund_inst.parquet')
sh=I[['cik','end','shares','shares_f']].dropna().rename(columns={'shares_f':'f'}).sort_values('f')
P=P.sort_values('dt')
P=pd.merge_asof(P,sh[['cik','f','shares']].rename(columns={'f':'dt_s'}),left_on='dt',right_on='dt_s',by='cik',direction='backward',tolerance=pd.Timedelta(days=200))
sh2=sh[['cik','f','shares']].rename(columns={'f':'dt_s12','shares':'shares12'}); P['dt12']=P.dt-pd.Timedelta(days=365)
P=pd.merge_asof(P.sort_values('dt12'),sh2,left_on='dt12',right_on='dt_s12',by='cik',direction='backward',tolerance=pd.Timedelta(days=200))
P['mcap']=P.raw*P.shares
P['issue']=np.log(P.shares/P.shares12)
# ---- annual fundamentals (first-reported, item-level filing dates)
A=pd.read_parquet('fund_ann.parquet'); I2=I.drop(columns=['shares','shares_f'])
A=A.merge(I2,on=['cik','end'],how='left')
fc=[c for c in A if c.endswith('_f')]; A['avail']=A[fc].min(axis=1)
A=A.sort_values(['cik','end'])
base=[c[:-2] for c in fc]
prev=A[['cik','end']+base+fc].copy(); prev['end_p']=prev.end; prev['end']=prev.end+pd.Timedelta(days=365)
A=pd.merge_asof(A.sort_values('end'),prev.sort_values('end').rename(columns={c:c+'_p' for c in base+fc}).drop(columns=['end_p']),on='end',by='cik',direction='nearest',tolerance=pd.Timedelta(days=45))
A=A.dropna(subset=['avail']).sort_values('avail')
P=pd.merge_asof(P.sort_values('dt'),A.rename(columns={'end':'fend'}),left_on='dt',right_on='avail',by='cik',direction='backward')
P.loc[(P.dt-P.fend).dt.days>548, base+[b+'_p' for b in base]]=np.nan
for b in base:   # item-level look-ahead guard
    P.loc[P[b+'_f']>P.dt,b]=np.nan; P.loc[P[b+'_f_p']>P.dt,b+'_p']=np.nan
P.drop(columns=[c for c in P if c.endswith('_f') or c.endswith('_f_p')],inplace=True)
debt=P.ltd.fillna(0)+P['std'].fillna(0); debt_p=P.ltd_p.fillna(0)+P.std_p.fillna(0)
gp=P.gp.fillna(P.rev-P.cogs); gp_p=P.gp_p.fillna(P.rev_p-P.cogs_p)
P['bm']=P.equity/P.mcap; P['ep']=P.ni/P.mcap
ev=P.mcap+debt-P.cash.fillna(0); P['ebitda_ev']=(P.oi+P.da.fillna(0))/ev.where(ev>0)
P['fcfp']=(P.cfo-P.capex.fillna(0))/P.mcap
P['roa']=P.ni/P.assets; P['gpa']=gp/P.assets; P['accr']=(P.ni-P.cfo)/P.assets; P['lev']=debt/P.assets
P['ag']=P.assets/P.assets_p-1
roa_p=P.ni_p/P.assets_p; cr=P.ca/P.cl; cr_p=P.ca_p/P.cl_p
gm=gp/P.rev; gm_p=gp_p/P.rev_p; at=P.rev/P.assets; at_p=P.rev_p/P.assets_p
F=pd.DataFrame({'a':P.roa>0,'b':P.cfo>0,'c':P.roa>roa_p,'d':P.cfo>P.ni,'e':(debt/P.assets)<(debt_p/P.assets_p),'f':cr>cr_p,'g':P.issue<=0.005,'h':gm>gm_p,'i':at>at_p})
P['fscore']=F.sum(axis=1).where(P.ni.notna()&P.ni_p.notna()&P.assets_p.notna())
P['dgm']=gm-gm_p; P['buyback']=(P.buyback.fillna(0)-P.issue_c if 'issue_c' in P else P.buyback.fillna(0))/P.mcap
wc=(P.ca-P.cash.fillna(0))-(P.cl-P['std'].fillna(0)); wc_p=(P.ca_p-P.cash_p.fillna(0))-(P.cl_p-P.std_p.fillna(0))
P['dwc']=(wc-wc_p)/P.assets
P['runway']=np.where(P.cfo<0, P.cash/(-P.cfo), np.nan)
P['unprof']=P.ni<0
P['price']=P.raw
# ---- insider open-market buying (Form 4 code P), filed within last 3 months
ins=pd.concat([pd.read_pickle(f) for f in glob.glob('/root/.cache/macro-compass/hist/insider/20*.pkl.gz')])
ins=ins[ins.code=='P']; ins['filed']=pd.to_datetime(ins.filed); ins['cik']=ins.issuer_cik.astype(str).str.zfill(10)
ins['m']=ins.filed.dt.to_period('M').astype(str)
nb=ins.groupby(['cik','m']).owner_cik.nunique().rename('nbuy').reset_index()
P=P.merge(nb,on=['cik','m'],how='left'); P['nbuy']=P.nbuy.fillna(0)
P=P.sort_values(['Ticker','dt']); P['ins3']=P.groupby('Ticker').nbuy.transform(lambda s: s.rolling(3,min_periods=1).sum())
P['sic']=pd.to_numeric(P.sic,errors='coerce')
P['biotech']=P.sic.between(2833,2836)|(P.sic==8731); P['energy']=P.sic.between(1300,1399)|P.sic.between(2900,2999); P['fin']=P.sic.between(6000,6799)
P['sic2']=(P.sic//100)
P.to_parquet('features.parquet'); print(len(P), P[['mcap','bm','roa','fscore','mom12_1','vol3']].notna().mean().round(3).to_dict())
