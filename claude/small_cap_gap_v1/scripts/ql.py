import pandas as pd, requests, os, re, time
E=os.path.expanduser('~/.cache/macro-compass/hist/ext/quotelinks'); H={'User-Agent':'macro-compass-research (owner-authorized)'}
U=pd.read_parquet('universe.parquet'); dep=set(U.loc[U.departed,'Ticker'])
idx=f'{E}/delisted.html'
html=open(idx,encoding='utf-8',errors='replace').read()
links=set(re.findall(r'href="(?:https://www.quotelinks.com)?/?stocks/([a-z0-9.\-]+)\.html"',html,re.I))
print('ql listed',len(links))
want=[l for l in links if l.upper().replace('.','-') in dep]; print('in departures',len(want))
for l in want:
    p=f'{E}/{l.lower()}.html'
    if os.path.exists(p): continue
    try:
        r=requests.get(f'https://www.quotelinks.com/stocks/{l}.html',headers=H,timeout=30)
        if r.status_code==200: open(p,'w').write(r.text)
    except Exception: pass
    time.sleep(1.5)
print('ql done')
