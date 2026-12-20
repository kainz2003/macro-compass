import json, math, numpy as np, pandas as pd
from scipy import stats
rng=np.random.default_rng(3)
def fund(t):
    j=json.load(open(f'data/y_{t}_mo.json'))['chart']['result'][0]
    s=pd.Series(j['indicators']['adjclose'][0]['adjclose'],index=pd.to_datetime(j['timestamp'],unit='s')).dropna(); s.index=s.index.to_period('M'); return s[~s.index.duplicated(keep='last')]
tb=pd.read_csv('../hy/data/fred_DTB3.csv'); tb=pd.Series(pd.to_numeric(tb.iloc[:,1],errors='coerce').values,index=pd.to_datetime(tb.iloc[:,0])).resample('ME').last(); tb.index=tb.index.to_period('M'); cash=(tb.shift(1)/1200)
def nwse(x,L=6):
    x=np.asarray(x); n=len(x); e=x-x.mean(); s=e@e/n
    for k in range(1,L+1): s+=2*(1-k/(L+1))*(e[k:]@e[:-k])/n
    return math.sqrt(s/n)
def sb(a,b,B=2000,L=6):
    n=len(a); f=lambda a,b:(a.mean()/a.std()-b.mean()/b.std())*12**.5; d0=f(a,b); ds=[]
    for _ in range(B):
        i=[];j=rng.integers(n)
        while len(i)<n: i.append(j); j=(j+1)%n if rng.random()>1/L else rng.integers(n)
        ds.append(f(a[i],b[i]))
    ds=np.array(ds); return d0,np.mean(np.abs(ds-ds.mean())>=abs(d0)),np.percentile(ds,5),np.percentile(ds,95)
def dsr(x,N,var_sr):
    sr=x.mean()/x.std(); n=len(x); sk=stats.skew(x); ku=stats.kurtosis(x,fisher=False); g=0.5772156649
    sr0=math.sqrt(var_sr)*((1-g)*stats.norm.ppf(1-1/N)+g*stats.norm.ppf(1-1/(N*math.e))) if N>1 else 0
    return stats.norm.cdf((sr-sr0)*math.sqrt(n-1)/math.sqrt(max(1e-9,1-sk*sr+(ku-1)/4*sr**2)))
out=[];SER={}
for rid,t,end in [('R4a(S1a)','VWEHX','2007-03'),('R4b(S3a)','FCVSX','2009-03')]:
    p=fund(t).loc[:end]; r=p.pct_change(); sig=(p>p.rolling(10).mean()).astype(float).where(p.rolling(10).count()==10)
    c=cash.reindex(r.index); hold=sig.shift(1); valid=hold.notna()&r.notna()&c.notna()
    sw=hold.diff().abs().fillna(0); st=(np.where(hold==1,r,c)-sw*0.001); st=pd.Series(st,index=r.index)[valid]; bh=r[valid]; c=c[valid]
    es,eb=st-c,bh-c; d=st-bh; SER[rid]=d
    d0,p_b,lo,hi=sb(es.values,eb.values); se=nwse(d)*12; m=d.mean()*12
    w=(1+st).cumprod(); wb=(1+bh).cumprod()
    out.append({'id':rid,'fund':t,'start':str(st.index[0]),'end':str(st.index[-1]),'n':len(st),'sharpe_strat':es.mean()/es.std()*12**.5,'sharpe_bh':eb.mean()/eb.std()*12**.5,
       'dsharpe':d0,'dsharpe_ci90':f'{lo:.2f}..{hi:.2f}','p_boot':p_b,'ret_diff_ann':m,'ci95':f'{(m-1.96*se)*100:.2f}..{(m+1.96*se)*100:.2f}%','mde80_ann':2.8*se,'p_nw':2*(1-stats.norm.cdf(abs(m/se))),
       'cagr':w.iloc[-1]**(12/len(st))-1,'cagr_bh':wb.iloc[-1]**(12/len(st))-1,'mdd':(w/w.cummax()-1).min(),'mdd_bh':(wb/wb.cummax()-1).min(),'switches_yr':sw[valid].sum()/len(st)*12})
R=pd.DataFrame(out)
z=pd.concat(SER,axis=1).dropna(); rho=z.corr().iloc[0,1]; clusters=1 if abs(rho)>0.5 else 2
R['rho']=rho; R['eff_trials']=clusters
ps=R.p_boot.values; o=np.argsort(ps); m=clusters
q=np.minimum.accumulate((ps[o]*m/np.arange(1,len(ps)+1))[::-1])[::-1]; R.loc[o,'q']=np.minimum(q,1)
R['dsr_eff']=[dsr(SER[i].values,clusters,0.022) for i in R.id]; R['dsr_961']=[dsr(SER[i].values,961,0.022) for i in R.id]
def grade(r):
    if r.n<24: return 'INSUFFICIENT'
    if r.dsharpe<=0: return 'REJECTED'
    return 'VALIDATED' if (r.q<0.10 and r.dsr_eff>0.5) else 'PROMISING'
R['grade']=R.apply(grade,axis=1); R.to_csv('r4_results.csv',index=False)
pd.set_option('display.width',250); print(R.drop(columns=['fund']).round(3).to_string(index=False))
