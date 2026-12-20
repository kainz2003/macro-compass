import pandas as pd, numpy as np, json, math, os
from scipy import stats
DEV=('2010-08','2022-06'); HOLD=('2022-07','2024-06')
SUB={'S1':('2010-08','2014-06'),'S2':('2014-07','2018-06'),'S3':('2018-07','2022-06')}
COST={'low':[10,25,50,100],'mid':[20,50,100,200],'high':[40,100,200,400]}
def cost_bps(dv,sc):
    c=COST[sc]; return np.select([dv>20e6,dv>5e6,dv>1e6],c[:3],c[3])
def nw_t(x,lags=3):
    x=np.asarray(x,float); x=x[~np.isnan(x)]; n=len(x)
    if n<12: return np.nan
    e=x-x.mean(); s=(e@e)/n
    for l in range(1,lags+1): s+=2*(1-l/(lags+1))*(e[l:]@e[:-l])/n
    return x.mean()/math.sqrt(s/n) if s>0 else np.nan
def maxdd(r):
    w=(1+pd.Series(r).fillna(0)).cumprod(); return float((w/w.cummax()-1).min())
_LOG='trials.jsonl'
def log_trial(rec):
    with open(_LOG,'a') as f: f.write(json.dumps(rec,default=float)+'\n')
def build_returns(F, variant):
    """forward return per row for variant P/X/N incl. pessimistic terminal treatment"""
    col='fwd_nosye' if variant=='N' else 'fwd'; tm='term_m_nosye' if variant=='N' else 'term_m'
    r=F[col].copy(); hit=r.isna()&(F.m==F[tm]); r[hit]=F.loc[hit,'term_val']
    if variant=='X': r[F.missing266]=np.nan
    return r
def sort_ls(F,sig,r,univ,direction=1,q=5,minleg=30,cost_sc=None,period=DEV,weights=None):
    d=F.loc[univ,list(dict.fromkeys(['Ticker','m',sig,'dv3']))].copy(); d['s']=d[sig]*direction; d['r']=r[univ]
    d=d[(d.m>=str(pd.Period(period[0],'M')-1))&(d.m<=str(pd.Period(period[1],'M')-1))]
    d=d.dropna(subset=['s','r'])
    n=d.groupby('m').s.transform('size'); rk=d.groupby('m').s.rank(method='first')
    d['qq']=np.minimum(((rk-1)/n*q).astype(int),q-1); d=d[n>=q*minleg]
    g=d.groupby(['m','qq']).r.mean().unstack()
    ls=g[q-1]-g[0]; lo=g[q-1]-d.groupby('m').r.mean()
    nx=lambda x: x.set_axis([str(pd.Period(i,'M')+1) for i in x.index])
    ls,lo,g=nx(ls),nx(lo),nx(g)
    out={'ls':ls,'lo':lo,'q':g}
    # turnover & costs on the long-short (EW legs)
    if cost_sc:
        legs=d[d.qq.isin([0,q-1])].copy(); legs['w']=np.where(legs.qq==q-1,1,-1)/legs.groupby(['m','qq']).Ticker.transform('size')
        W=legs.pivot_table(index='m',columns='Ticker',values='w',fill_value=0)
        DV=legs.pivot_table(index='m',columns='Ticker',values='dv3')
        dW=W.diff().abs(); dW.iloc[0]=W.iloc[0].abs()
        dW.index=[str(pd.Period(i,'M')+1) for i in dW.index]; DV.index=dW.index
        out['turn']=dW.sum(axis=1)/2
        for sc in (['low','mid','high'] if cost_sc=='all' else [cost_sc]):
            cb=pd.DataFrame(cost_bps(DV.reindex_like(dW).ffill().fillna(0).values,sc),index=dW.index,columns=dW.columns)
            out['cost_'+sc]=(dW*cb/1e4).sum(axis=1)
    return out
def summarize(s,name=''):
    s=s.dropna(); res={'n':len(s),'mean':s.mean(),'t':nw_t(s),'sr_ann':s.mean()/s.std()*math.sqrt(12) if s.std()>0 else np.nan,'mdd':maxdd(s)}
    for k,(a,b) in SUB.items():
        x=s[(s.index>=a)&(s.index<=b)]; res[k]=x.mean() if len(x) else np.nan; res[k+'_t']=nw_t(x)
    return res
def dsr(sr_m,n,skew,kurt,N,var_sr):
    """deflated Sharpe (monthly SR), Bailey & Lopez de Prado"""
    g=0.5772156649
    if N<=1 or var_sr<=0: sr0=0
    else: sr0=math.sqrt(var_sr)*((1-g)*stats.norm.ppf(1-1/N)+g*stats.norm.ppf(1-1/(N*math.e)))
    den=math.sqrt(max(1e-12,1-skew*sr_m+(kurt-1)/4*sr_m**2))
    return float(stats.norm.cdf((sr_m-sr0)*math.sqrt(n-1)/den))
