import pandas as pd, glob, os
D=os.path.expanduser('~/.cache/macro-compass/hist/ext/finra_regsho_gap')
B=pd.read_csv('/tmp/claude-0/s/649389484484/scratchpad/cov/baseline_1150.csv',parse_dates=['last_list'])
rows=[]
for f in sorted(glob.glob(f'{D}/*.csv.gz')):
    d=pd.read_csv(f,usecols=['Date','Symbol','TotalVolume'],dtype=str); rows.append(d)
F=pd.concat(rows); F['Date']=pd.to_datetime(F.Date,format='%Y%m%d',errors='coerce'); F=F.dropna(subset=['Date'])
F['TotalVolume']=pd.to_numeric(F.TotalVolume,errors='coerce'); F=F[F.TotalVolume>0]
F['T']=F.Symbol.str.replace('.','-',regex=False)
days=pd.Series(sorted(F.Date.unique()))
out=[]
for _,r in B.iterrows():
    s=F[F['T']==r.ticker].Date.drop_duplicates().sort_values()
    s=s[s>=r.last_list-pd.Timedelta(days=30)]
    if not len(s): out.append(dict(ticker=r.ticker,finra_first=None,finra_last=None,finra_note='not in FINRA files after membership')); continue
    pos=days.searchsorted(s.values); gaps=pd.Series(pos).diff().fillna(1).values
    brk=[i for i,g in enumerate(gaps) if g>20]
    run_end=s.iloc[brk[0]-1] if brk else s.iloc[-1]
    present_at_list=(s.iloc[0]<=r.last_list+pd.Timedelta(days=10))
    out.append(dict(ticker=r.ticker,finra_first=s.iloc[0].date(),finra_last=run_end.date(),finra_note=('ok' if present_at_list else 'first FINRA print after membership')+('; ticker reappears later' if brk else ''),finra_present_at_list=present_at_list))
O=pd.DataFrame(out); O.to_csv('finra_last.csv',index=False)
print(O.finra_note.value_counts().to_dict()); print('max finra day',days.max())
