import pandas as pd, os, akshare as ak, time
from concurrent.futures import ThreadPoolExecutor
E=os.path.expanduser('~/.cache/macro-compass/hist/ext/sina'); M=f'{E}/_missing.txt'
dep=open('unres.txt').read().split()
miss=set(open(M).read().split()) if os.path.exists(M) else set()
def get(t):
    p=f'{E}/{t}.parquet'
    if os.path.exists(p) or t in miss: return
    try:
        d=ak.stock_us_hist_sina(symbol=t.replace('-','.'))
        if d is not None and len(d): d.to_parquet(p); return
    except Exception: pass
    with open(M,'a') as f: f.write(t+'\n')
for t in dep: get(t)
print('sina done')
