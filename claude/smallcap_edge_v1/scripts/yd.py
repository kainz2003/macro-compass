import pandas as pd, requests, gzip, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
O=os.path.expanduser('~/.cache/macro-compass/hist/ext/yahoo_d'); os.makedirs(O,exist_ok=True)
tick=[l.strip() for l in open(sys.argv[1]) if l.strip()]
H={'User-Agent':'Mozilla/5.0'}
def get(t):
    p=f'{O}/{t}.json.gz'
    if os.path.exists(p): return 'cached'
    for k in range(4):
        try:
            r=requests.get(f'https://query1.finance.yahoo.com/v8/finance/chart/{t}',params={'period1':1243814400,'period2':1798761600,'interval':'1d','events':'div|split'},headers=H,timeout=40)
            if r.status_code==429: time.sleep(20*(k+1)); continue
            gzip.open(p,'wt').write(json.dumps({'status':r.status_code,'body':r.text})); return r.status_code
        except Exception as e: time.sleep(5)
    return 'fail'
res=list(ThreadPoolExecutor(4).map(get,tick))
print(pd.Series(res).value_counts().to_dict())
