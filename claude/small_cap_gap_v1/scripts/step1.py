import pandas as pd, glob, os, duckdb, re
E=os.path.expanduser('~/.cache/macro-compass/hist/ext')
rows=[]
for f in sorted(glob.glob(f'{E}/sc/Russell3000Components/*.csv')):
    d=pd.read_csv(f); d['list']=pd.Timestamp(os.path.basename(f)[:8]); rows.append(d)
L=pd.concat(rows); L['Ticker']=L.Ticker.astype(str).str.strip().str.upper().str.replace('.','-',regex=False).str.replace('/','-',regex=False)
lists=sorted(L.list.unique()); last=lists[-1]
U=L.groupby('Ticker').agg(first_list=('list','min'),last_list=('list','max'),n_lists=('list','nunique'),company=('Company','last')).reset_index()
nxt={a:b for a,b in zip(lists,lists[1:])}
U['departed']=U.last_list<last
U['left_by']=U.last_list.map(nxt)
U.to_parquet('universe.parquet'); L.to_parquet('members.parquet')
print('tickers',len(U),'departed',U.departed.sum(),'member-rows',len(L))
c=duckdb.connect()
def spans(sql,name):
    s=c.execute(sql).df(); s.columns=['Ticker','first','last']; s['src']=name
    s['Ticker']=s.Ticker.astype(str).str.upper().str.replace('.','-',regex=False).str.replace('_','-',regex=False); return s
S=[spans(f"select ticker,min(date),max(date) from '{E}/wiki_kaggle/wiki_prices.parquet' group by 1",'wiki'),
   spans(f"select symbol,min(date),max(date) from read_csv_auto('{E}/finsaber/all_sp500_prices_2000_2024_delisted_include.csv') group by 1",'finsaber')]
cols=[x[0] for x in c.execute(f"describe select * from '{E}/defeatbeta/stock_prices.parquet'").fetchall()]
print('defeatbeta cols',cols)
sym=[x for x in cols if x in('symbol','ticker')][0]; dt=[x for x in cols if 'date' in x][0]
S.append(spans(f"select {sym},min({dt}),max({dt}) from '{E}/defeatbeta/stock_prices.parquet' group by 1",'defeatbeta'))
S=pd.concat(S); S['first']=pd.to_datetime(S['first']); S['last']=pd.to_datetime(S['last'])
S.to_parquet('spans_local.parquet'); print(S.groupby('src').size().to_dict())
