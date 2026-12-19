import tarfile, glob, os, pandas as pd, io
R=os.path.expanduser('~/.cache/macro-compass/hist/ext/gh2/eliangcs__pystock-data')
mins={}; maxs={}; names={}
for f in sorted(glob.glob(f'{R}/201[567]/*.tar.gz')):
    with tarfile.open(f) as t:
        m={x.name:x for x in t.getmembers()}
        if 'prices.csv' in m:
            try: d=pd.read_csv(t.extractfile(m['prices.csv']),usecols=['symbol','date'],dtype=str)
            except Exception: d=pd.DataFrame(columns=['symbol','date'])
            g=d.groupby('symbol').date.agg(['min','max'])
            for s,(a,b) in g.iterrows():
                if s not in mins or a<mins[s]: mins[s]=a
                if s not in maxs or b>maxs[s]: maxs[s]=b
        if 'symbols.txt' in m:
            for line in t.extractfile(m['symbols.txt']).read().decode('utf-8','replace').splitlines():
                p=line.split('\t')
                if len(p)>=2: names[p[0]]=p[1]
S=pd.DataFrame({'Ticker':list(mins),'first':[mins[s] for s in mins],'last':[maxs[s] for s in mins]})
S['name']=S.Ticker.map(names); S['Ticker']=S.Ticker.str.upper().str.replace('.','-',regex=False)
S['src']='pystock'; S.to_parquet('spans_pystock.parquet'); print(len(S),S['first'].min(),S['last'].max())
print(S['last'].value_counts().head(4).to_dict())
