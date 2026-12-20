import json,gzip,pandas as pd,numpy as np
M='/root/.cache/macro-compass/hist/macro'
mac=pd.read_csv('macro_m.csv'); mac['m']=pd.PeriodIndex(mac.m,freq='M')
def mlast(s):  # daily series -> month-end last obs
    s=s.dropna(); return s.groupby(s.index.to_period('M')).last()
def jd(f):
    d=pd.DataFrame(json.load(gzip.open(f'{M}/{f}.json.gz','rt'))).iloc[:,:2]; d.columns=['d','v']
    d['d']=pd.to_datetime(d.d); d['v']=pd.to_numeric(d.v,errors='coerce'); return d.set_index('d').v
def fc(s):
    d=pd.read_csv(f'fred_{s}.csv'); d['value']=pd.to_numeric(d.value,errors='coerce'); return d.set_index(pd.to_datetime(d.date)).value
wti=mlast(jd('DCOILWTICO')); dff=jd('DFF').dropna(); ff=dff.groupby(dff.index.to_period('M')).mean()
um=jd('UMCSENT.first'); um=um.groupby(um.index.to_period('M')).last()
ip=fc('IPN213111N'); ip.index=ip.index.to_period('M')
rr=mlast(fc('DFII10')); mo=mlast(fc('MORTGAGE30US'))
R=mac.set_index('m'); idx=R.index
g=lambda s: s.reindex(idx)
cr=R.credit; y10=R.y10; sl=R.slope; no=R.neword_yoy
reg=pd.DataFrame(index=idx)
reg['HY_narrow']=(cr-cr.shift(3))<0; reg['CR_widen']=(cr-cr.shift(3))>0; reg['CR_tight']=(cr-cr.shift(6))>0
w=g(wti); reg['WTI_fall']=w<w.shift(6)
i=g(ip).shift(1); reg['RIG_up']=i>i.shift(6)
r=g(rr); reg['RR_fall']=r<r.shift(6)
reg['STEEP']=(sl-sl.shift(6))>0
f=g(ff).shift(1); reg['HIKE']=(f-f.shift(6))>0.25
reg['R_up']=(y10-y10.shift(6))>0
reg['ISM_up']=(no>0)&(no>no.shift(3))   # neword_yoy at month-end t is already the latest released (t-1 data)
u=g(um).shift(1); reg['SENT_neg']=u<u.shift(12)
mm=g(mo); reg['MORT_fall']=mm<mm.shift(6)
reg['none']=True
reg.index=reg.index.astype(str); reg.to_csv('regimes.csv')
p=reg.loc['2011-01':'2022-12']; print(p.mean().round(2).to_dict())
