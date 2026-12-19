import pandas as pd, glob, requests, os
X=pd.read_csv('cont2_scored.csv')
need=X[X.status.isin(['end_not_matching_sec'])].copy()
spans=[]
for f in glob.glob('spans_*.parquet'):
    s=pd.read_parquet(f); s['src']=f[6:-8]; spans.append(s)
S=pd.concat(spans); S=S[S.Ticker.isin(need.new_ticker)]
print(S.groupby('Ticker').agg(last=('last','max'),src=('src',lambda x:','.join(sorted(set(x))))).to_string())
# DoltHub: rows for each new ticker within the SEC window
out=[]
for _,r in need.iterrows():
    f25=pd.to_datetime(r.form25) if pd.notna(r.form25) else None
    if f25 is None: continue
    a,b=(f25-pd.Timedelta(days=40)).date(),(f25+pd.Timedelta(days=25)).date()
    q=f"SELECT date,close,volume FROM ohlcv WHERE act_symbol='{r.new_ticker}' AND date BETWEEN '{a}' AND '{b}' ORDER BY date"
    try: j=requests.get('https://www.dolthub.com/api/v1alpha1/post-no-preference/stocks/master',params={'q':q},timeout=90).json(); rows=j.get('rows',[])
    except Exception as e: rows=None
    out.append(dict(ticker=r.ticker,new_ticker=r.new_ticker,form25=r.form25,n=None if rows is None else len(rows),
        dolt_last=rows[-1]['date'] if rows else None,dolt_last_close=rows[-1]['close'] if rows else None))
D=pd.DataFrame(out); D.to_csv('cont3_dolt.csv',index=False); print(D.to_string())
