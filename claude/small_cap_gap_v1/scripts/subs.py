import pandas as pd, requests, os, time, gzip
E=os.path.expanduser('~/.cache/macro-compass/hist/ext/sec_ids/subs'); os.makedirs(E,exist_ok=True)
R=pd.read_csv('unres_ids.csv',dtype={'cik':str})
ciks=sorted({int(x) for s in R.cik.dropna() for x in s.split(';') if x})
H={'User-Agent':os.environ['SEC_USER_AGENT']}
print('ciks',len(ciks))
for c in ciks:
    p=f'{E}/{c:010d}.json.gz'
    if os.path.exists(p): continue
    for k in range(3):
        r=requests.get(f'https://data.sec.gov/submissions/CIK{c:010d}.json',headers=H,timeout=30)
        if r.status_code==429: time.sleep(5); continue
        if r.status_code==200: gzip.open(p,'wt').write(r.text)
        break
    time.sleep(0.13)
print('done',len(os.listdir(E)))
