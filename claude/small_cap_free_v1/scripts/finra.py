import pandas as pd, requests, io, os, gzip
from concurrent.futures import ThreadPoolExecutor
OUT=os.path.expanduser('~/.cache/macro-compass/hist/ext/finra_regsho_gap')
B=pd.read_csv('/tmp/claude-0/s/649389484484/scratchpad/cov/baseline_1150.csv')
want=set(B.ticker)|set(B.ticker.str.replace('-','.',regex=False))|set(B.ticker.str.replace('-','',regex=False))
days=pd.bdate_range('2009-08-03','2026-12-18')
def job(d):
    ds=d.strftime('%Y%m%d'); p=f'{OUT}/{ds}.csv.gz'
    if os.path.exists(p): return
    pre=['FNSQ','FNYX','FNQC'] if d<pd.Timestamp('2018-08-01') else ['CNMS']
    rows=[]
    for m in pre:
        try:
            r=requests.get(f'https://cdn.finra.org/equity/regsho/daily/{m}shvol{ds}.txt',timeout=30)
            if r.status_code!=200: continue
            df=pd.read_csv(io.StringIO(r.text),sep='|',dtype=str)
            df=df[df.Symbol.isin(want)]; df['file']=m; rows.append(df)
        except Exception: pass
    if rows: pd.concat(rows).to_csv(p,index=False,compression='gzip')
    else: open(p+'.none','w').close() if False else None
with ThreadPoolExecutor(16) as ex: list(ex.map(job,days))
print('done',len(os.listdir(OUT)))
