import pandas as pd, json, gzip, os
E=os.path.expanduser('~/.cache/macro-compass/hist/ext/sec_ids/subs')
F='/home/user/macro-compass/claude/SMALL_CAP_MISSING_SECURITIES.csv'; Q='/home/user/macro-compass/claude/EODHD_COVERAGE_CHECK.csv'
O=pd.read_csv(F,dtype={'permanent_id':str}); 
MER={'DEFM14A','DEFM14C','SC 14D9','SC TO-T','SC 13E3','PREM14A','DEFA14A'}
def infer(r):
    if r.delist_type not in('unknown','exchange delisting (Form 25; reason not classified)','deregistration (Form 15)'): return r.delist_type,'delist-detection'
    if not str(r.permanent_id).isdigit() or pd.isna(r.delist_date_est): return r.delist_type,''
    p=f'{E}/{int(r.permanent_id):010d}.json.gz'
    if not os.path.exists(p): return r.delist_type,''
    j=json.load(gzip.open(p,'rt'))['filings']['recent']; d=pd.Timestamp(r.delist_date_est)
    f=pd.DataFrame({'form':j['form'],'date':pd.to_datetime(j['filingDate']),'items':j.get('items',['']*len(j['form']))})
    w=f[(f.date>=d-pd.Timedelta(days=400))&(f.date<=d+pd.Timedelta(days=30))]
    if w['items'].astype(str).str.contains('1.03').any(): return 'bankruptcy (8-K item 1.03)','SEC filings'
    if w.form.isin(MER).any() or w['items'].astype(str).str.contains('2.01').any(): return 'merger/acquisition (merger proxy, tender offer or 8-K 2.01)','SEC filings'
    if w['items'].astype(str).str.contains('3.01').any(): return 'listing-standard failure (8-K item 3.01)','SEC filings'
    return r.delist_type,''
O[['delist_type','delist_type_basis']]=O.apply(lambda r: pd.Series(infer(r)),axis=1)
O.to_csv(F,index=False)
Qd=pd.read_csv(Q,dtype={'permanent_id':str}); Qd=Qd.merge(O[['ticker','delist_type']],on='ticker',how='left'); Qd.to_csv(Q,index=False)
N=O[O.resolution=='needs_data']; print(N.delist_type.value_counts().to_string()); print('eodhd rows',len(Qd))
