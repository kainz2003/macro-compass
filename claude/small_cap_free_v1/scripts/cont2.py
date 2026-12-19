import pandas as pd, json, gzip, os
from engine import B, nk
E=os.path.expanduser('~/.cache/macro-compass/hist/ext/sec_ids/subs')
R=pd.read_csv('all_results.csv',parse_dates=['src_last'])
best=R.sort_values('result').groupby('ticker').result.agg(set)
conf=set(R[(R.result=='confirmed')&~R.source.isin(['rename_then_delist'])].ticker)
F=pd.read_csv('finra_last.csv',parse_dates=['finra_last']).set_index('ticker').finra_last
ND=pd.read_csv('name_dict.csv',parse_dates=['end']); ND['key']=ND.name.map(nk)
out=[]
for _,r in B[(B.permanent_id_type=='SEC CIK')&~B.ticker.isin(conf)].iterrows():
    p=f'{E}/{int(float(r.permanent_id)):010d}.json.gz'
    if not os.path.exists(p): continue
    j=json.load(gzip.open(p,'rt'))
    fl=F.get(r.ticker,pd.NaT)
    sd=pd.to_datetime(r.form25_date) if pd.notna(r.form25_date) else pd.to_datetime(r.delist_date_est)
    if pd.isna(fl) or pd.isna(sd) or (sd-fl).days<60: continue
    names={nk(j.get('name',''))}
    for x in j.get('formerNames',[]):
        try:
            if pd.Timestamp(x['to'][:10])>=fl-pd.Timedelta(days=30): names.add(nk(x['name']))
        except Exception: pass
    names.discard(nk(r.company_russell)); names.discard('')
    m=ND[ND.key.isin(names)&(ND.Ticker!=r.ticker)]
    extra=[(t[:-1],e,'q_strip') for t,e,sr in zip(m.Ticker,m.end,m.src) if t.endswith('Q') and len(t)==5]
    m=pd.concat([m,pd.DataFrame(extra,columns=['Ticker','end','src'])]) if extra else m
    out.append(dict(ticker=r.ticker,cik=r.permanent_id,old_finra_last=fl.date(),sec_date=sd.date(),later_names='|'.join(sorted(names)),
        cand=';'.join(f'{a}:{b.date() if pd.notna(b) else ""}:{c}' for a,b,c in zip(m.Ticker,m.end,m.src)),cur=r.current_sec_tickers))
O=pd.DataFrame(out); O.to_csv('cont2_cands.csv',index=False)
print(len(O),'cases;',(O.cand!='').sum(),'with name-dict candidates')
print(O[['ticker','old_finra_last','sec_date','later_names','cand']].head(40).to_string())
