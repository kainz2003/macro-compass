import pandas as pd, json, gzip, os
E=os.path.expanduser('~/.cache/macro-compass/hist/ext/sec_ids/subs')
O=pd.read_csv('missing_final.csv',parse_dates=['form25_date']); acc={}
for _,r in O[O.form25_date.notna()].iterrows():
    try: c=int(str(r.cik).split(';')[0])
    except: continue
    j=json.load(gzip.open(f'{E}/{c:010d}.json.gz','rt'))['filings']['recent']
    for f,d,a in zip(j['form'],j['filingDate'],j['accessionNumber']):
        if f in('25','25-NSE') and d==str(r.form25_date.date()): acc[r.ticker]=a.split('-')[0]; break
O['form25_filer_cik']=O.ticker.map(acc); O.to_csv('missing_final.csv',index=False)
