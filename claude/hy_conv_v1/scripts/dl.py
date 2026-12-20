import urllib.request, json, os, time, pandas as pd, io
D='data'
F=['BAMLH0A0HYM2','BAMLH0A1HYBB','BAMLH0A3HYC','DGS10','DGS2','VIXCLS','DTB3','BAMLHYH0A0HYM2TRIV','BAMLHYH0A1BBTRIV','BAMLHYH0A3CMTRIV']
for s in F:
    p=f'{D}/fred_{s}.csv'
    if os.path.exists(p): continue
    try:
        r=urllib.request.urlopen(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}',timeout=60).read(); open(p,'wb').write(r)
    except Exception as e: print('FAIL',s,e)
T=['HYG','JNK','USHY','CWB','ICVT','AGG','TLT','BIL','SPY','IWM','XLE','XLF','XLK','XLV','XLY','XLP','XLI','XLB','XLU','XLRE','XLC']
H={'User-Agent':'Mozilla/5.0'}
for t in T:
    p=f'{D}/y_{t}.json'
    if os.path.exists(p): continue
    u=f'https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1=946684800&period2=1798761600&interval=1d&events=div%7Csplit&includeAdjustedClose=true'
    try: open(p,'w').write(urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=60).read().decode()); time.sleep(0.5)
    except Exception as e: print('FAIL',t,e)
rows=[]
for s in F:
    p=f'{D}/fred_{s}.csv'
    if os.path.exists(p):
        d=pd.read_csv(p); d.iloc[:,1]=pd.to_numeric(d.iloc[:,1],errors='coerce'); d=d.dropna(); rows.append((s,d.iloc[0,0],d.iloc[-1,0],len(d)))
for t in T:
    p=f'{D}/y_{t}.json'
    if os.path.exists(p):
        j=json.load(open(p))['chart']['result'][0]; ts=j['timestamp']; rows.append((t,pd.to_datetime(ts[0],unit='s').date(),pd.to_datetime(ts[-1],unit='s').date(),len(ts)))
print(pd.DataFrame(rows,columns=['series','first','last','n']).to_string(index=False))
