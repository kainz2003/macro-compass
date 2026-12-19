import pandas as pd, glob, os
from engine import B
Bi=B.set_index('ticker')
O=pd.read_csv('cont2_cands.csv',parse_dates=['old_finra_last']).fillna({'cand':''})
O=O[O.cand!='']
pairs=[(r.ticker,c.split(':')[0],r.old_finra_last) for _,r in O.iterrows() for c in dict.fromkeys(x for x in r.cand.split(';'))]
pairs=list(dict.fromkeys(pairs))
spans=[]
for f in glob.glob('spans_*.parquet'):
    s=pd.read_parquet(f); s['src']=f[6:-8]; spans.append(s[['Ticker','first','last','src']])
SA=pd.read_parquet('/tmp/claude-0/s/649389484484/scratchpad/cov/spans_all.parquet'); spans.append(SA[['Ticker','first','last','src']])
D=os.path.expanduser('~/.cache/macro-compass/hist/ext/gh2/sye3124_lfs')
for t in {p[1] for p in pairs}:
    if os.path.exists(f'{D}/{t}.csv'):
        s=pd.read_csv(f'{D}/{t}.csv',parse_dates=['date']); s=s[s.close.notna()]
        if len(s): spans.append(pd.DataFrame([dict(Ticker=t,first=s.date.min(),last=s.date.max(),src='sye3124')]))
if os.path.exists('cont3_dolt.csv'):
    d=pd.read_csv('cont3_dolt.csv').dropna(subset=['dolt_last'])
    spans.append(pd.DataFrame(dict(Ticker=d.new_ticker,first=pd.NaT,last=pd.to_datetime(d.dolt_last),src='dolthub_window')))
S=pd.concat(spans); S['first']=pd.to_datetime(S['first'],errors='coerce'); S['last']=pd.to_datetime(S['last'],errors='coerce'); S=S[S['last'].notna()]
def inwin(b,last):
    f25=pd.to_datetime(b.form25_date); f15=pd.to_datetime(b.form15_date); de=pd.to_datetime(b.delist_date_est)
    if pd.notna(f25): return 'form25' if -10<=(last-f25).days<=20 else None
    if pd.notna(f15) and -60<=(last-f15).days<=10: return 'form15'
    if pd.notna(de) and abs((last-de).days)<=10: return 'delist_detect'
rows=[]
for old,new,fl in pairs:
    b=Bi.loc[old]; s=S[S.Ticker==new]
    cont=s[(s['first']<=fl+pd.Timedelta(days=7))&(s['last']>=fl)]
    end=[(x.src,x['last'],inwin(b,x['last'])) for _,x in s.iterrows()]
    endok=[e for e in end if e[2]]
    rows.append(dict(ticker=old,new_ticker=new,old_finra_last=fl.date(),form25=b.form25_date,form15=b.form15_date,
        continuity_sources=';'.join(sorted(set(cont.src))),end_sources=';'.join(sorted({e[0] for e in endok})),
        end_date=max(e[1] for e in endok).date() if endok else None,evidence=endok[0][2] if endok else None,
        latest_any=s['last'].max().date() if len(s) else None,
        status='confirmed' if (len(cont) and endok) else ('no_continuity' if endok else ('no_series' if not len(s) else 'end_not_matching_sec'))))
X=pd.DataFrame(rows); X.to_csv('cont4.csv',index=False)
bt=X.assign(o=X.status.map({'confirmed':0,'no_continuity':1,'end_not_matching_sec':2,'no_series':3})).sort_values('o').groupby('ticker').first()
print(bt.status.value_counts().to_dict())
print(bt[bt.status!='confirmed'][['new_ticker','old_finra_last','form25','latest_any','status']].to_string())
