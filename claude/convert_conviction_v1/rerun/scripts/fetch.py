import os, time, urllib.request, gzip, hashlib, pandas as pd, threading
from concurrent.futures import ThreadPoolExecutor
H={'User-Agent':os.environ['SEC_USER_AGENT']}; lock=threading.Lock(); last=[0.0]
def throttle():
    with lock:
        w=0.13-(time.time()-last[0])
        if w>0: time.sleep(w)
        last[0]=time.time()
def job(r):
    adsh,fn=r[0].split(':',1); p=f'data/docs/{adsh}_{hashlib.md5(fn.encode()).hexdigest()[:8]}.gz'
    if os.path.exists(p): return 0
    u=f'https://www.sec.gov/Archives/edgar/data/{int(r[1])}/{adsh.replace("-","")}/{fn}'
    for k in range(3):
        throttle()
        try: gzip.open(p,'wb').write(urllib.request.urlopen(urllib.request.Request(u,headers=H),timeout=60).read()); return 1
        except Exception: time.sleep(2*(k+1))
    return 0
Hh=pd.read_parquet('data/fts_hits.parquet')
with ThreadPoolExecutor(6) as ex: n=sum(ex.map(job,zip(Hh.id,Hh.cik)))
print('fetched',n,'total',len(os.listdir('data/docs')))
