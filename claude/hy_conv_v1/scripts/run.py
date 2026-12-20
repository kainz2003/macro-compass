import json, math, numpy as np, pandas as pd, statsmodels.api as sm
from scipy import stats
rng=np.random.default_rng(7); D='data'; END='2026-11'; DES=('2000-01','2015-12'); CON=('2016-01',END)
T=['HYG','JNK','USHY','CWB','ICVT','AGG','TLT','BIL','SPY','IWM','XLE','XLF','XLK','XLV','XLY','XLP','XLI','XLB','XLU','XLRE','XLC']
SEC9=['XLE','XLF','XLK','XLV','XLY','XLP','XLI','XLB','XLU']; SEC11=SEC9+['XLRE','XLC']; CRED={'HYG','JNK','USHY','CWB','ICVT'}
def yah(t):
    j=json.load(open(f'{D}/y_{t}.json'))['chart']['result'][0]
    return pd.Series(j['indicators']['adjclose'][0]['adjclose'],index=pd.to_datetime(j['timestamp'],unit='s').normalize(),name=t).dropna()
def fred(s):
    d=pd.read_csv(f'{D}/fred_{s}.csv'); return pd.Series(pd.to_numeric(d.iloc[:,1],errors='coerce').values,index=pd.to_datetime(d.iloc[:,0])).dropna()
PD=pd.concat([yah(t) for t in T],axis=1).sort_index(); PD=PD[~PD.index.duplicated()]
PM=PD.resample('ME').last(); PM.index=PM.index.to_period('M'); RM=PM.pct_change()
first=PD.apply(lambda c:c.first_valid_index()).dt.to_period('M')
for t in T: RM.loc[RM.index<=first[t],t]=np.nan; PM.loc[PM.index<first[t],t]=np.nan   # drop partial first month
VOL=PD.pct_change().rolling(63).std().resample('ME').last(); VOL.index=VOL.index.to_period('M')
def me(s):
    x=s.resample('ME').last(); x.index=x.index.to_period('M'); return x
baa=me(fred('BAA10Y')); slope=me(fred('DGS10'))-me(fred('DGS2')); tb=me(fred('DTB3')); vix=fred('VIXCLS').resample('ME').mean(); vix.index=vix.index.to_period('M')
cash=RM['BIL'].copy(); cash=cash.fillna((tb.shift(1)/1200).reindex(cash.index))
RM=RM.loc[:END]; idx=RM.index
# ---------- signals at month-end t (weights applied to t+1)
ma=lambda t: (PM[t]>PM[t].rolling(10).mean()).where(PM[t].rolling(10).count()==10)
mom=lambda t: (PM[t].shift(1)/PM[t].shift(12)-1).where(PM[t].shift(12).notna())
d3=baa-baa.shift(3); p80=baa.expanding().quantile(0.8)
def W(d): return pd.DataFrame(d).reindex(idx)
def filt(a): s=ma(a); return W({a:s.astype(float),'BIL':1-s.astype(float)}).where(s.notna().reindex(idx))
def static(w): return W({k:pd.Series(v,index=idx) for k,v in w.items()})
S={}
S['S1a']=filt('HYG'); S['S1b']=filt('JNK')
for k,cond in [('S2a',d3>0),('S2b',(baa>p80)&(d3>0))]:
    c=cond.astype(float).reindex(idx); ok=PM['HYG'].notna()
    S[k]=W({'HYG':1-c,'BIL':c}).where(ok,np.nan)
S['S3a']=filt('CWB'); S['S3b']=filt('ICVT'); S['S4']=filt('SPY')
S['S5a']=static({'SPY':.6,'HYG':.4}); S['S5b']=static({'SPY':.6,'CWB':.4}); S['S5c']=static({'SPY':.6,'HYG':.2,'CWB':.2})
h,c=ma('HYG').reindex(idx),ma('CWB').reindex(idx)
for k,w in [('S6a',.1),('S6b',.2),('S6c',.3)]:
    S[k]=W({'SPY':pd.Series(1-w,index=idx),'HYG':w/2*h,'CWB':w/2*c,'BIL':w/2*(1-h)+w/2*(1-c)}).where((h.notna()&c.notna()))
sp=ma('SPY').reindex(idx); dd=(d3>0).reindex(idx)
wspy=np.where(sp==1,np.where(dd,0.5,1.0),0.0); S['S8']=W({'SPY':pd.Series(wspy,index=idx),'BIL':1-pd.Series(wspy,index=idx)}).where(sp.notna())
M3=pd.concat([mom(t) for t in ['SPY','HYG','CWB']],axis=1).reindex(idx); top=M3.fillna(-9e9).idxmax(axis=1)
S['S9a']=pd.get_dummies(top).reindex(columns=['SPY','HYG','CWB']).astype(float).where(M3.notna().all(axis=1))
sl=slope.reindex(idx); S['S9b']=W({'SPY':(sl>1.5).astype(float),'CWB':((sl>=0.5)&(sl<=1.5)).astype(float),'HYG':(sl<0.5).astype(float)}).where(PM['CWB'].reindex(idx).notna())
iv=(1/VOL[['SPY','HYG','CWB','AGG']]).reindex(idx); S['S10']=iv.div(iv.sum(axis=1),axis=0).where(iv.notna().all(axis=1))
# S11 sector credit-sensitivity overlay
dB=(baa-baa.shift(1)).reindex(idx); beta=pd.DataFrame({s:RM[s].rolling(36).cov(dB)/dB.rolling(36).var() for s in SEC9}); sens=-beta
w11=pd.DataFrame(0.0,index=idx,columns=SEC9)
for m in idx:
    if sens.loc[m].notna().sum()<9 or pd.isna(dB.loc[m]): w11.loc[m]=np.nan; continue
    pick=sens.loc[m].nsmallest(3).index if dB.loc[m]>0 else sens.loc[m].nlargest(3).index; w11.loc[m,pick]=1/3
S['S11']=w11
POOL=['HYG','JNK','USHY','CWB','ICVT','AGG']+SEC11; MP=pd.concat([mom(t) for t in POOL],axis=1).reindex(idx)
rk=MP.rank(axis=1,pct=True); n=MP.notna().sum(axis=1); ok=n>=6
S['S12a']=(rk>2/3).astype(float).where(MP.notna(),0).pipe(lambda x:x.div(x.sum(axis=1),axis=0)).where(ok)
lo=(rk<=1/3).astype(float).where(MP.notna(),0).pipe(lambda x:x.div(x.sum(axis=1),axis=0))
S['S12b']=(S['S12a']-lo).where(ok)
B={'HYG':static({'HYG':1}),'JNK':static({'JNK':1}),'CWB':static({'CWB':1}),'ICVT':static({'ICVT':1}),'SPY':static({'SPY':1}),
   '60/40':static({'SPY':.6,'AGG':.4}),'EW3':static({'SPY':1/3,'HYG':1/3,'CWB':1/3}),'EW4':static({'SPY':.25,'HYG':.25,'CWB':.25,'AGG':.25}),
   'EW9':static({s:1/9 for s in SEC9}),'EWpool':MP.notna().astype(float).pipe(lambda x:x.div(x.sum(axis=1),axis=0)).where(ok)}
BM={'S1a':'HYG','S1b':'JNK','S2a':'HYG','S2b':'HYG','S3a':'CWB','S3b':'ICVT','S4':'SPY','S5a':'60/40','S5b':'60/40','S5c':'60/40','S6a':'SPY','S6b':'SPY','S6c':'SPY','S8':'SPY','S9a':'EW3','S9b':'EW3','S10':'EW4','S11':'EW9','S12a':'EWpool','S12b':None}
def bt(w,ls=False):
    w=w.astype(float)
    w=w.fillna(0).where(w.notna().any(axis=1)) if not ls else w
    RR=RM.copy(); RR['BIL']=cash.reindex(RR.index); R0=RR.reindex(columns=w.columns)
    need=(w.fillna(0).abs()>0); avail=R0.notna().shift(-1,fill_value=False)   # return of t+1 must exist where weight>0 at t
    valid=w.notna().all(axis=1)&~(need&~avail).any(axis=1); R=R0.fillna(0)
    g=(w.shift(1)*R).sum(axis=1).where(valid.shift(1,fill_value=False))
    if not ls: g=g+0  # long-only already includes BIL return through weights
    # turnover vs drifted previous weights
    wd=(w.shift(1)*(1+R)); wd=wd.div(wd.sum(axis=1).abs().replace(0,np.nan),axis=0) if not ls else w.shift(1)
    to=(w-wd.fillna(0)).abs(); cb=pd.Series({c:(10 if c in CRED else 5) for c in w.columns})/1e4
    cost=(to*cb).sum(axis=1).shift(1).where(valid.shift(1,fill_value=False))
    return g.dropna(), (g-cost).dropna()
def nw(x,l=6):
    x=np.asarray(x); n=len(x); e=x-x.mean(); s=e@e/n
    for k in range(1,l+1): s+=2*(1-k/(l+1))*(e[k:]@e[:-k])/n
    return x.mean()/math.sqrt(s/n)
def metr(r,ex):
    w=(1+r).cumprod(); yrs=len(r)/12; dd=(w/w.cummax()-1).min(); cagr=w.iloc[-1]**(1/yrs)-1
    spy=RM['SPY'].reindex(r.index); X=sm.add_constant(spy-cash.reindex(r.index)); Z=pd.concat([ex.astype(float),X.astype(float)],axis=1).dropna(); m=sm.OLS(Z.iloc[:,0],Z.iloc[:,1:]).fit(cov_type='HAC',cov_kwds={'maxlags':6})
    return {'cagr':cagr,'vol':r.std()*12**.5,'sharpe':ex.mean()/ex.std()*12**.5,'sortino':ex.mean()/ex[ex<0].std()*12**.5,'mdd':dd,'calmar':cagr/abs(dd) if dd<0 else np.nan,
            'worst':r.min(),'pos':(r>0).mean(),'beta':m.params.iloc[1],'corr':r.corr(spy),'alpha_t':m.tvalues.iloc[0],'n':len(r)}
def sb(x,y,B=2000,L=6):
    n=len(x); d0=x.mean()/x.std()-y.mean()/y.std(); ds=[]
    for _ in range(B):
        i=[];j=rng.integers(n)
        while len(i)<n:
            i.append(j); j=(j+1)%n if rng.random()>1/L else rng.integers(n)
        xi,yi=x.values[i],y.values[i]; ds.append(xi.mean()/xi.std()-yi.mean()/yi.std())
    ds=np.array(ds)*12**.5; d0*=12**.5; c=ds-ds.mean()
    return d0,np.mean(np.abs(c)>=abs(d0)),np.percentile(ds,5),np.percentile(ds,95)
rows=[]; SER={}
for k,w in S.items():
    ls=(k=='S12b'); g,nt=bt(w,ls)
    ex=nt-(0 if ls else cash.reindex(nt.index)); exg=g-(0 if ls else cash.reindex(g.index))
    rec={'id':k,'bench':BM[k]}
    for nm,(a,b) in [('d',DES),('c',CON),('f',('2000-01',END))]:
        e=ex.loc[a:b]; r=nt.loc[a:b]
        if len(e)<24: rec[nm+'_n']=len(e); continue
        mt=metr(r,e); rec.update({f'{nm}_{q}':v for q,v in mt.items()}); rec[nm+'_sharpe_g']=exg.loc[a:b].mean()/exg.loc[a:b].std()*12**.5
        if BM[k]:
            bg,bn=bt(B[BM[k]]); be=(bn-cash.reindex(bn.index)).reindex(e.index).dropna(); ee=e.reindex(be.index)
            rec[nm+'_bsharpe']=be.mean()/be.std()*12**.5; rec[nm+'_dsh']=rec[nm+'_sharpe']-rec[nm+'_bsharpe'] if len(be)==len(e) else ee.mean()/ee.std()*12**.5-rec[nm+'_bsharpe']
            for bb in ['SPY','60/40']:
                _,x=bt(B[bb]); xe=(x-cash.reindex(x.index)).reindex(e.index); rec[f'{nm}_vs_{bb}']=rec[nm+'_sharpe']-xe.mean()/xe.std()*12**.5
            if nm=='f':
                d0,p,lo_,hi_=sb(ee,be); rec.update({'boot_d':d0,'p':p,'ci5':lo_,'ci95':hi_})
        elif nm=='f': rec['p']=2*(1-stats.norm.cdf(abs(nw(e)))); rec['nw_t']=nw(e); rec['hit']=(nt.loc[a:b]>0).mean()
    SER[k]=nt; rows.append(rec)
R=pd.DataFrame(rows)
# INSUFFICIENT: no design data (S3b ICVT) ; S7 not run
R['insufficient']=R.get('d_sharpe').isna()
run=R[~R.insufficient].copy(); m=len(run); o=run.p.rank(method='first'); qq=(run.p*m/o)
run['q']=qq.sort_values(ascending=False).cummin().reindex(run.index).clip(upper=1); R=R.merge(run[['id','q']],on='id',how='left')
var_sr=(R.f_sharpe/12**.5).var()
def dsr(sr,n,sk,ku,N):
    g=0.5772156649; sr0=math.sqrt(var_sr)*((1-g)*stats.norm.ppf(1-1/N)+g*stats.norm.ppf(1-1/(N*math.e)))
    return stats.norm.cdf((sr-sr0)*math.sqrt(n-1)/math.sqrt(max(1e-9,1-sk*sr+(ku-1)/4*sr**2)))
for N,c in [(21,'dsr21'),(924,'dsr924')]:
    R[c]=[dsr(r.f_sharpe/12**.5,r.f_n,stats.skew(SER[r.id].values),stats.kurtosis(SER[r.id].values,fisher=False),N) if not r.insufficient else np.nan for r in R.itertuples()]
key='dsh'
R['sign_both']=np.where(R.id=='S12b',(R.d_sharpe>0)&(R.c_sharpe>0),(R.d_dsh>0)&(R.c_dsh>0))
R['verdict']=np.where(R.insufficient,'INSUFFICIENT',np.where(R.sign_both&(R.q<0.10),'PASS','FAIL'))
R.to_csv('strategies_all.csv',index=False)
# benchmarks table
br=[]
for bnm in ['SPY','60/40','HYG','CWB','EW4']:
    _,x=bt(B[bnm]); x=x.loc['2008-01':END]; e=x-cash.reindex(x.index); mt=metr(x,e); mt['id']=bnm; br.append(mt)
pd.DataFrame(br).to_csv('benchmarks.csv',index=False)
# ---------- Test A
A=RM[['HYG','CWB','SPY','AGG']+SEC9].loc['2007-05':END]
per={'full':A.index,'2008-09':A.loc['2008-01':'2009-12'].index,'2020':A.loc['2020-01':'2020-12'].index,'2022':A.loc['2022-01':'2022-12'].index,
     'stress(VIX>=25)':A.index[vix.reindex(A.index)>=25],'calm(VIX<=15)':A.index[vix.reindex(A.index)<=15],'SPY_down':A.index[A.SPY<0],'SPY_up':A.index[A.SPY>0]}
cr=[]
for a in ['HYG','CWB']:
    for p,ix in per.items():
        X=A.loc[ix]; rec={'asset':a,'period':p,'n':int(X[a].notna().sum())}
        for b in ['SPY','AGG']+SEC9: rec['corr_'+b]=X[a].corr(X[b])
        up,dn=X[X.SPY>0],X[X.SPY<0]
        rec['beta_up']=np.polyfit(up.SPY[up[a].notna()],up[a].dropna(),1)[0] if up[a].notna().sum()>5 else np.nan
        rec['beta_dn']=np.polyfit(dn.SPY[dn[a].notna()],dn[a].dropna(),1)[0] if dn[a].notna().sum()>5 else np.nan
        cr.append(rec)
C=pd.DataFrame(cr); C.to_csv('corr_A.csv',index=False)
roll=pd.DataFrame({a:A[a].rolling(12).corr(A.SPY) for a in ['HYG','CWB']}).describe().loc[['min','50%','max']]; roll.to_csv('rollcorr.csv')
# sector up/down beta to HY and CWB, sector beta to spread change
sb_=pd.DataFrame({s:{'beta_HYG':np.polyfit(*A[['HYG',s]].dropna().T.values,1)[0],'beta_CWB':np.polyfit(*A[['CWB',s]].dropna().T.values,1)[0],'beta_dBAA':np.polyfit(*pd.concat([dB,A[s]],axis=1).dropna().T.values,1)[0]} for s in SEC9}).T
sb_.to_csv('sector_beta.csv')
pd.set_option('display.width',250)
show=R[['id','verdict','f_n','f_cagr','f_sharpe','f_mdd','f_calmar','f_beta','f_corr','f_alpha_t','d_dsh','c_dsh','f_vs_SPY','f_vs_60/40','p','q','dsr21','dsr924']].copy()
print(show.round(3).to_string(index=False))
print(C[C.period.isin(['full','2008-09','2020','2022','stress(VIX>=25)','calm(VIX<=15)','SPY_down','SPY_up'])][['asset','period','n','corr_SPY','corr_AGG','beta_up','beta_dn']].round(2).to_string(index=False))
