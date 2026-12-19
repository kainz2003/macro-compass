import zipfile, sys, os, io, pandas as pd, re
K=os.path.expanduser('~/.cache/macro-compass/hist/ext/kaggle2')
src=sys.argv[1]
def perfile(zipname, pattern, tick_from):
    z=zipfile.ZipFile(f'{K}/{zipname}'); rows=[]
    for n in z.namelist():
        if not re.search(pattern,n): continue
        try:
            d=pd.read_csv(z.open(n),usecols=[0],dtype=str).iloc[:,0].dropna()
            d=d[d.str.match(r'^\d{4}-\d{2}-\d{2}')]
            if len(d): rows.append((tick_from(n),d.min()[:10],d.max()[:10]))
        except Exception: pass
    return pd.DataFrame(rows,columns=['Ticker','first','last'])
def bigcsv(zipname, member, tcol, dcol):
    z=zipfile.ZipFile(f'{K}/{zipname}'); mn={}; mx={}
    for ch in pd.read_csv(z.open(member),usecols=[tcol,dcol],dtype=str,chunksize=2_000_000):
        ch[dcol]=ch[dcol].str[:10]; g=ch.groupby(tcol)[dcol].agg(['min','max'])
        for t,(a,b) in g.iterrows():
            if t not in mn or a<mn[t]: mn[t]=a
            if t not in mx or b>mx[t]: mx[t]=b
    return pd.DataFrame({'Ticker':list(mn),'first':[mn[t] for t in mn],'last':[mx[t] for t in mn]})
if src=='aceofit': S=perfile('aceofit_stockmarketdatafrom1996to2020.zip',r'^Data/Data/[^/.]+/[^/]+\.csv$',lambda n:n.split('/')[2])
elif src=='boris': S=perfile('borismarjanovic_price-volume-data-for-all-us-stocks-etfs.zip',r'^Data/Stocks/.*\.us\.txt$',lambda n:n.split('/')[-1][:-7].upper())
elif src=='jacksoncrow': S=perfile('jacksoncrow_stock-market-dataset.zip',r'^stocks/.*\.csv$',lambda n:n.split('/')[-1][:-4])
elif src=='qks1lver': S=perfile('qks1lver_amex-nyse-nasdaq-stock-histories.zip',r'^full_history/.*\.csv$',lambda n:n.split('/')[-1][:-4])
elif src=='thehss': S=perfile('thehss_us-market-stock-datasp500-nasdaq-russell-dow.zip',r'^Stock Data/Russell 3000/.*\.csv$',lambda n:n.split('/')[-1][:-4])
elif src=='ehallmar':
    S=bigcsv('ehallmar_daily-historical-stock-prices-1970-2018.zip','historical_stock_prices.csv','ticker','date')
    nm=pd.read_csv(zipfile.ZipFile(f'{K}/ehallmar_daily-historical-stock-prices-1970-2018.zip').open('historical_stocks.csv'))
    S['name']=S.Ticker.map(dict(zip(nm.ticker,nm.name)))
elif src=='ericstanley': S=bigcsv('ericstanley_us-stock-market-history-data-csv.zip','history.csv','Symbol','Date')
elif src=='raymond':
    S=bigcsv('raymondsunartio_6000-nasdaq-stocks-historical-daily-prices.zip','nasdaq_historical_prices_daily/nasdaq_historical_prices_daily.csv','ticker','date')
elif src=='tsaustin': S=bigcsv('tsaustin_us-historical-stock-prices-with-earnings-data.zip','stocks_latest/stock_prices_latest.csv','symbol','date')
elif src=='polygon_sbg':
    import ijson, datetime; z=zipfile.ZipFile(f'{K}/sbgonenc96_2000-2024-stocks-data.zip'); rows=[]
    for n in z.namelist():
        if not n.endswith('.json'): continue
        for obj in ijson.items(z.open(n),'item'):
            ts=[r['t'] for r in obj.get('results') or [] if 't' in r]
            if ts: rows.append((obj['ticker'],datetime.datetime.utcfromtimestamp(min(ts)/1000).date().isoformat(),datetime.datetime.utcfromtimestamp(max(ts)/1000).date().isoformat()))
    S=pd.DataFrame(rows,columns=['Ticker','first','last'])
S['Ticker']=S.Ticker.astype(str).str.upper().str.replace('.','-',regex=False)
S.to_parquet(f'spans_{src}.parquet'); print(src,len(S),S['first'].min(),S['last'].max(),S['last'].value_counts().head(2).to_dict())
