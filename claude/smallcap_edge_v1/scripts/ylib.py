import gzip, json, os, glob, pandas as pd, numpy as np
O=os.path.expanduser('~/.cache/macro-compass/hist/ext/yahoo_d'); out=[]; meta=[]
for f in glob.glob(f'{O}/*.json.gz'):
    t=os.path.basename(f)[:-8]
    try:
        j=json.load(gzip.open(f,'rt'))
        if j['status']!=200: continue
        r=json.loads(j['body'])['chart']['result'][0]
    except Exception: continue
    ts=r.get('timestamp')
    if not ts: continue
    q=r['indicators']['quote'][0]; a=r['indicators'].get('adjclose',[{}])[0].get('adjclose',[None]*len(ts))
    d=pd.DataFrame({'date':pd.to_datetime(ts,unit='s').normalize(),'close':q['close'],'adj':a,'volume':q['volume'],'high':q['high'],'low':q['low']}).dropna(subset=['close'])
    sp=r.get('events',{}).get('splits',{})
    fac=pd.Series(1.0,index=d.index)
    for v in sp.values():
        dt=pd.to_datetime(v['date'],unit='s').normalize(); ratio=v['numerator']/v['denominator']
        fac[d.date<dt]*=ratio
    d['raw']=d.close*fac   # unadjusted price (undo split adjustment)
    d['Ticker']=t; out.append(d)
    m=r['meta']; meta.append(dict(Ticker=t,longName=m.get('longName'),shortName=m.get('shortName'),exch=m.get('fullExchangeName'),itype=m.get('instrumentType'),first=d.date.min(),last=d.date.max(),nsplit=len(sp)))
pd.concat(out).to_parquet('lib/yahoo.parquet'); pd.DataFrame(meta).to_parquet('lib/yahoo_meta.parquet'); print(len(meta))
