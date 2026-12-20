import zipfile, re, os, sys, glob, json, tarfile, pandas as pd
H=os.path.expanduser('~/.cache/macro-compass/hist/ext'); K=f'{H}/kaggle2'; L='lib'; os.makedirs(L,exist_ok=True)
U=pd.read_parquet('/tmp/claude-0/s/649389484484/scratchpad/cov/universe.parquet')
C=pd.read_csv('/tmp/claude-0/s/649389484484/scratchpad/rec/continuation.csv')
T=set(U.Ticker.str.replace('.','-',regex=False))|set(C.continuation_ticker.dropna())
def norm(df,tc,dc,cc,ac,vc,src):
    d=pd.DataFrame({'Ticker':df[tc].astype(str).str.upper().str.replace('.','-',regex=False),'date':pd.to_datetime(df[dc].astype(str).str[:10],errors='coerce'),
        'close':pd.to_numeric(df[cc],errors='coerce'),'adj':pd.to_numeric(df[ac],errors='coerce') if ac else float('nan'),'volume':pd.to_numeric(df[vc],errors='coerce') if vc else float('nan')})
    return d[d.Ticker.isin(T)&(d.date>='2009-06-01')]
def big(z,m,tc,dc,cc,ac,vc,src):
    out=[]
    for ch in pd.read_csv(zipfile.ZipFile(f'{K}/{z}').open(m),chunksize=3_000_000,dtype=str):
        out.append(norm(ch,tc,dc,cc,ac,vc,src))
    pd.concat(out).to_parquet(f'{L}/{src}.parquet'); print(src,'done',flush=True)
def per(z,pat,tf,dc,cc,ac,vc,src):
    Z=zipfile.ZipFile(f'{K}/{z}'); out=[]
    for n in Z.namelist():
        if not re.search(pat,n): continue
        t=tf(n).upper().replace('.','-')
        if t not in T: continue
        try: d=pd.read_csv(Z.open(n),dtype=str); d['T']=t; out.append(norm(d,'T',dc,cc,ac,vc,src))
        except Exception: pass
    pd.concat(out).to_parquet(f'{L}/{src}.parquet'); print(src,'done',flush=True)
s=sys.argv[1]
if s=='wiki':
    w=pd.read_parquet(f'{H}/wiki_kaggle/wiki_prices.parquet'); print(w.columns.tolist()[:14])
    norm(w,'ticker','date','close','adj_close','volume','wiki').to_parquet(f'{L}/wiki.parquet')
elif s=='ehallmar': big('ehallmar_daily-historical-stock-prices-1970-2018.zip','historical_stock_prices.csv','ticker','date','close','adj_close','volume',s)
elif s=='tsaustin': big('tsaustin_us-historical-stock-prices-with-earnings-data.zip','stocks_latest/stock_prices_latest.csv','symbol','date','close','close_adjusted','volume',s)
elif s=='ericstanley': big('ericstanley_us-stock-market-history-data-csv.zip','history.csv','Symbol','Date','Close','Adj Close','Volume',s)
elif s=='boris': per('borismarjanovic_price-volume-data-for-all-us-stocks-etfs.zip',r'^Data/Stocks/.*\.us\.txt$',lambda n:n.split('/')[-1][:-7],'Date','Close',None,'Volume',s)
elif s=='qks1lver': per('qks1lver_amex-nyse-nasdaq-stock-histories.zip',r'^full_history/.*\.csv$',lambda n:n.split('/')[-1][:-4],'date','close','adjclose','volume',s)
elif s=='sye3124':
    out=[]
    for f in glob.glob(f'{H}/gh2/sye3124_lfs/*.csv'):
        t=os.path.basename(f)[:-4]
        if t in T: d=pd.read_csv(f); d['T']=t; out.append(norm(d,'T','date','open','close','volume',s))   # open = unadjusted close (validated)
    pd.concat(out).to_parquet(f'{L}/sye3124.parquet')
elif s=='polygon':
    import ijson
    z=zipfile.ZipFile(f'{K}/sbgonenc96_2000-2024-stocks-data.zip'); out=[]
    for n in z.namelist():
        if not n.endswith('.json'): continue
        for obj in ijson.items(z.open(n),'item'):
            t=str(obj.get('ticker','')).upper().replace('.','-')
            if t not in T: continue
            rs=obj.get('results') or []
            if rs: out.append(pd.DataFrame({'Ticker':t,'date':pd.to_datetime([r['t'] for r in rs],unit='ms').normalize(),'close':[float(r.get('c',float('nan'))) for r in rs],'adj':float('nan'),'volume':[float(r.get('v',0)) for r in rs]}))
    pd.concat(out).to_parquet(f'{L}/polygon.parquet')
elif s=='sina':
    out=[]
    for f in glob.glob(f'{H}/sina/*.parquet'):
        t=os.path.basename(f)[:-8]
        if t in T: d=pd.read_parquet(f); d['T']=t; out.append(norm(d,'T','date','close',None,'volume',s))
    pd.concat(out).to_parquet(f'{L}/sina.parquet')
elif s=='pystock':
    out=[]
    for f in sorted(glob.glob(f'{H}/gh2/eliangcs__pystock-data/201[567]/*.tar.gz')):
        try:
            with tarfile.open(f) as tf: d=pd.read_csv(tf.extractfile('prices.csv'),dtype=str)
        except Exception: continue
        out.append(norm(d,'symbol','date','close','adj_close','volume',s))
    pd.concat(out).drop_duplicates(['Ticker','date'],keep='last').to_parquet(f'{L}/pystock.parquet')
print(s,'ok')
