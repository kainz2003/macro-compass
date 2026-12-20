# month-end macro state, using only data available at that month-end
import json, gzip, pandas as pd, numpy as np
M='/root/.cache/macro-compass/hist/macro'
months=pd.period_range('2009-06','2024-06',freq='M'); me=months.to_timestamp(how='end').normalize()
def daily(f):
    d=pd.DataFrame(json.load(gzip.open(f'{M}/{f}.json.gz','rt')),columns=['d','v','avail']); d['avail']=pd.to_datetime(d.avail); return d.dropna(subset=['v'])
def asof(d):
    d=d.sort_values('avail'); return [d[d.avail<=t].v.iloc[-1] if (d.avail<=t).any() else np.nan for t in me]
out=pd.DataFrame({'m':months.astype(str)})
out['y10']=asof(daily('DGS10')); out['y2']=asof(daily('DGS2')); out['slope']=out.y10-out.y2
out['credit']=asof(daily('BAA10Y'))
def vint(f,yoy=True):
    V=json.load(gzip.open(f'{M}/{f}.json.gz','rt')); keys=sorted(V); res=[]
    for t in me:
        k=[x for x in keys if pd.Timestamp(x)<=t]
        if not k: res.append(np.nan); continue
        s=pd.Series({pd.Timestamp(a):b for a,b in V[k[-1]]}).sort_index()
        res.append(s.iloc[-1]/s.iloc[-13]*100-100 if yoy else s)
    return res
out['cpi_yoy']=vint('CPIAUCSL.vintages')
# real-time Sahm: 3m avg unemployment minus min of 3m avg over prior 12 months, latest vintage
V=json.load(gzip.open(f'{M}/UNRATE.vintages.json.gz','rt')); keys=sorted(V); sahm=[]
for t in me:
    k=[x for x in keys if pd.Timestamp(x)<=t]; s=pd.Series([b for a,b in V[k[-1]]]).rolling(3).mean()
    sahm.append(s.iloc[-1]-s.iloc[-13:-1].min())
out['sahm']=sahm; out['recession']=out.sahm>=0.5
no=pd.DataFrame(json.load(gzip.open(f'{M}/NEWORDER.first.json.gz','rt'))).iloc[:,:3]; no.columns=['d','v','avail']; no['avail']=pd.to_datetime(no.avail); no['d']=pd.to_datetime(no.d)
no=no.sort_values('d'); no['yoy']=no.v/no.v.shift(12)*100-100
out['neword_yoy']=[no[no.avail<=t].yoy.iloc[-1] for t in me]
u=pd.read_csv('usd.csv'); out=out.merge(u,on='m',how='left')   # month-end market data (observed at that month-end)
out.to_csv('macro_m.csv',index=False); print(out.describe().round(2).loc[['mean','min','max']].to_string()); print('recession months',int(out.recession.sum()))
