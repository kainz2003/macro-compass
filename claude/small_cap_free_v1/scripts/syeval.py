import tarfile, glob, os, pandas as pd
D=os.path.expanduser('~/.cache/macro-compass/hist/ext/gh2/sye3124_lfs')
R=os.path.expanduser('~/.cache/macro-compass/hist/ext/gh2/eliangcs__pystock-data')
S=pd.read_csv('results/sye3124_nasdaq.csv'); conf=S[S.result=='confirmed']
rows={}
for t,flag in zip(conf.ticker,conf.data_flag.notna()):
    s=pd.read_csv(f'{D}/{t}.csv').dropna(subset=['close']); s=s[(s.date>='2015-03-23')&(s.date<='2017-03-24')]
    for _,x in s.tail(3).iterrows(): rows[(t.upper(),x.date)]=(x.open,x.close,flag)
need={d.replace('-','') for _,d in rows}; out=[]
for f in sorted(glob.glob(f'{R}/201[567]/*.tar.gz')):
    if os.path.basename(f)[:8] not in need: continue
    with tarfile.open(f) as tf:
        try: d=pd.read_csv(tf.extractfile('prices.csv'),usecols=['symbol','date','close','adj_close'])
        except Exception: continue
    d['symbol']=d.symbol.astype(str).str.upper().str.replace('.','-',regex=False)
    for x in d.itertuples():
        k=(x.symbol,x.date)
        if k in rows: o,c,fl=rows[k]; out.append(dict(t=k[0],date=k[1],flag=fl,sye_open=o,sye_close=c,py_close=x.close))
X=pd.DataFrame(out).drop_duplicates(['t','date']); print(len(X),'overlap rows',X.t.nunique(),'tickers')
X['open_match']=(abs(X.sye_open/X.py_close-1)<0.01); X['close_match']=(abs(X.sye_close/X.py_close-1)<0.01)
print(X.groupby('flag')[['open_match','close_match']].mean().round(3).to_string()); print(X.groupby('flag').size().to_dict())
X.to_csv('syeval.csv',index=False)
