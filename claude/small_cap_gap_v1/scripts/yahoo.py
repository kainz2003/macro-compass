import pandas as pd, requests, os, json, gzip, time
from concurrent.futures import ThreadPoolExecutor
E=os.path.expanduser('~/.cache/macro-compass/hist/ext/yahoo_cov'); os.makedirs(E,exist_ok=True)
U=pd.read_parquet('universe.parquet')
H={'User-Agent':'Mozilla/5.0'}
def get(t):
    p=f'{E}/{t}.json.gz'
    if os.path.exists(p): return
    for k in range(4):
        try:
            r=requests.get(f'https://query1.finance.yahoo.com/v8/finance/chart/{t}',params={'range':'max','interval':'1wk'},headers=H,timeout=30)
            if r.status_code==429: time.sleep(10*(k+1)); continue
            with gzip.open(p,'wt') as f: f.write(json.dumps({'status':r.status_code,'body':r.text[:400000]}))
            return
        except Exception: time.sleep(5)
with ThreadPoolExecutor(4) as ex: list(ex.map(get,U.Ticker))
print('yahoo done',len(os.listdir(E)))
