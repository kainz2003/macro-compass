import pandas as pd, json, gzip, os
E=os.path.expanduser('~/.cache/macro-compass/hist/ext/sec_ids/subs')
B=pd.read_csv('/tmp/claude-0/s/649389484484/scratchpad/cov/baseline_1150.csv',parse_dates=['last_list'])
C=pd.concat([pd.read_csv(f,dtype={'cik':str}) for f in ['cikfix.csv','cikfix2.csv']]).dropna(subset=['cik']).drop_duplicates('ticker',keep='last')
rows=[]
for _,c in C.iterrows():
    j=json.load(gzip.open(f'{E}/{c.cik}.json.gz','rt')); rc=j['filings']['recent']
    f=pd.DataFrame({'form':rc['form'],'date':pd.to_datetime(rc['filingDate'])})
    ll=B.set_index('ticker').last_list[c.ticker]
    aft=f[f.date>=ll-pd.Timedelta(days=30)]
    f25=aft[aft.form.isin(['25-NSE','25'])].date.min(); f15=aft[aft.form.str.startswith('15')].date.min()
    rows.append(dict(ticker=c.ticker,permanent_id=int(c.cik),permanent_id_type='SEC CIK',cik_basis='Phase D: prefix-token name match + periodic filings active at last Russell list',
        sec_name=j.get('name'),form25_date=f25,form15_date=f15,last_sec_filing=f.date.max(),current_sec_tickers=';'.join(j.get('tickers',[])),
        delist_date_est=f25 if pd.notna(f25) else (f15 if pd.notna(f15) else pd.NaT),delist_date_basis='form25' if pd.notna(f25) else ('form15' if pd.notna(f15) else '')))
O=pd.DataFrame(rows); O.to_csv('cik_overrides.csv',index=False); print(len(O), O.delist_date_basis.value_counts().to_dict())
