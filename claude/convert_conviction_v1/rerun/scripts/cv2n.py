# convert_conviction_v1: implements PREREG.md (simulated convert prices)
import pandas as pd, numpy as np, json, math
from scipy import stats
from harness import build_returns, nw_t, maxdd
rng=np.random.default_rng(11)
F=pd.read_parquet('prep.parquet'); F=F[F.pmin].copy(); F['r']=build_returns(F,'N')
F['hit']=F.fwd.isna()&(F.m==F.term_m)&F.r.notna()
F['cikp']=F.cik.astype(str).str.zfill(10)
B=pd.read_parquet('facts_cv.parquet'); B['filed']=pd.to_datetime(B.filed); B['end']=pd.to_datetime(B.end)
B=B.sort_values('filed').drop_duplicates(['cik','tag','start','end'])
def asof(tags,unit=None,dur=None):
    out=pd.Series(np.nan,index=F.index)
    for t in tags:
        b=B[B.tag==t]
        if unit: b=b[b.unit==unit]
        if dur=='ann': b=b[(pd.to_datetime(b.start)-b.end).dt.days.abs().between(340,390)]
        b=b[['cik','end','filed','val']].sort_values(['cik','filed']); b['mx']=b.groupby('cik').end.cummax(); b=b[b.end==b.mx]
        x=pd.merge_asof(F[['cikp','dt']].reset_index().sort_values('dt'),b.rename(columns={'cik':'cikp'}).sort_values('filed'),left_on='dt',right_on='filed',by='cikp').set_index('index')
        out=out.fillna(x.val.where((x.dt-x.end).dt.days<=548))
    return out
# ---- DATA CHANGE ONLY: convert terms from parsed EDGAR 8-K text (point-in-time = filing date)
I=pd.read_parquet('../p3/data/issues_valid.parquet'); I['fd']=pd.to_datetime(I.file_date); I=I.sort_values('fd')
sbc=asof(['ShareBasedCompensation','AllocatedShareBasedCompensationExpense'],'USD','ann'); rpo=asof(['RevenueRemainingPerformanceObligation'],'USD')
x=pd.merge_asof(F[['cikp','dt']].reset_index().sort_values('dt'),I.rename(columns={'cik':'cikp'})[['cikp','fd','K','coupon','mat','principal']].sort_values('fd'),left_on='dt',right_on='fd',by='cikp').set_index('index').reindex(F.index)
live=x.mat>F.dt                                   # outstanding until stated maturity (early extinguishments unknown)
tot=I.assign(k=1).merge(F[['cikp','dt']].reset_index().rename(columns={'cikp':'cik'}),on='cik')
tot=tot[(tot.fd<=tot.dt)&(tot.mat>tot.dt)].groupby('index').principal.sum()
face=pd.Series(np.where(live,1.0,np.nan),index=F.index); K=x.K.where(live); cp=x.coupon.where(live).clip(0,0.15).fillna(0.02)
iss=(x.mat-pd.DateOffset(years=5)).where(live)    # so that issue+5y == actual maturity in the unchanged T formula
F['face'],F['K'],F['cpn'],F['sbc'],F['rpo']=face,K,cp,sbc,rpo
S0=F.raw; prem=K/S0-1
F['T']=((iss+pd.DateOffset(years=5))-F.dt).dt.days/365.25
U=F[(F.face>0)&F.K.notna()&F.r.notna()&(K/S0).between(0.05,20)].copy()   # cleaning guard (declared): drop implausible K/S
U['T']=U['T'].clip(lower=0.5).fillna(2.5).clip(upper=7)
s=U.sic.fillna(-1).astype(int); inr=lambda a,b:(s>=a)&(s<=b)
U['bucket']=np.select([inr(2833,2836)|(s==8731),inr(7370,7379),inr(3570,3579)|inr(3670,3679),inr(3660,3669)|inr(3810,3829)|(s==3861)|inr(4810,4899)],['biotech','software','semis_hw','other_tech'],'other')
mac=pd.read_csv('macro_m.csv').set_index('m'); U['y']=U.m.map(mac.y10)/100; U['cs']=U.m.map(mac.credit)/100+0.03
nxt=lambda m: str(pd.Period(m,'M')+1); U['y1']=U.m.map(lambda m: mac.y10.get(nxt(m),np.nan))/100; U['cs1']=U.m.map(lambda m: mac.credit.get(nxt(m),np.nan))/100+0.03
U['sig']=(U.vol3*math.sqrt(252)).clip(0.2,1.5).fillna(0.6)
def crr(S,K,T,r,sig,N=100):
    S,K,T,r,sig=[np.asarray(a,float) for a in (S,K,T,r,sig)]; dt=T/N; u=np.exp(sig*np.sqrt(dt)); d=1/u; p=(np.exp(r*dt)-d)/(u-d); disc=np.exp(-r*dt)
    j=np.arange(N+1); ST=S[:,None]*u[:,None]**(N-j)[None,:]*d[:,None]**j[None,:]; V=np.maximum(ST-K[:,None],0)
    for i in range(N,0,-1):
        ST=ST[:,:i]/u[:,None]; V=np.maximum(disc[:,None]*(p[:,None]*V[:,:i]+(1-p[:,None])*V[:,1:i+1]),ST-K[:,None])
        if i==2: V2,S2=V.copy(),ST.copy()
    delta=(V2[:,0]-V2[:,1])/(S2[:,0]-S2[:,1]) if N>1 else np.nan
    return V[:,0],delta
def price(S,K,T,r,cs,c,sig):
    y=r+cs; floor=c*100*(1-np.exp(-y*T))/y+100*np.exp(-y*T); ratio=100/K; opt,dl=crr(S,K,T,r,sig)
    P=floor+ratio*opt; return P, dl*ratio*S/P
P0,dl=price(U.raw,U.K,U['T'],U.y,U.cs,U.cpn,U.sig); U['P0'],U['delta']=P0,dl
S1=U.raw*(1+U.r); S1u=np.where(U.hit&(U.exit_type=='unknown'),U.raw*0.7,S1)
P1,_=price(np.maximum(S1u,1e-6),U.K,(U['T']-1/12).clip(lower=0.25),U.y1.fillna(U.y),U.cs1.fillna(U.cs),U.cpn,U.sig)
P1=np.where(U.hit&U.exit_type.isin(['bankruptcy','listing_failure']),30.0,P1)
P1=np.where(U.hit&(U.exit_type=='merger'),np.maximum(100/U.K*U.raw,100),P1)
U['rc']=(P1+100*U.cpn/12)/U.P0-1
U['type']=np.select([U.delta>0.7,U.delta>=0.4],['equity','balanced'],'busted')
# ---- scores
def r05(x,g): return (x.groupby(g).rank(pct=True)*5).round()
g=[U.m,U.bucket]; inf=np.inf
runway=(U.cash/(-U.cfo).where(U.cfo<0)).fillna(inf).where(U.cash.notna()&U.cfo.notna())
comp={'growth':r05(U.rev/U.rev_p.where(U.rev_p>0)-1,g),'margin':r05(U.dgm,g),
 'runlev':r05((runway.replace(inf,1e9).groupby(g).rank(pct=True)+(-U.lev).groupby(g).rank(pct=True))/2,g),
 'insider':np.where(U.ins3.fillna(0)>0,5.0,0.0),'matwall':r05(U['T'],g),
 'terms':r05((-prem[U.index]).groupby(g).rank(pct=True),g)}   # size/mcap part dropped (principal invalid)
C=pd.DataFrame(comp,index=U.index); C.loc[U.ins3.isna(),'insider']=np.nan
U['scoreA']=C.mean(axis=1).where(C.notna().sum(axis=1)>=4)
rq=(U.cash/((-U.cfo)/4).where(U.cfo<0)).replace(inf,1e9).fillna(1e9).where(U.cash.notna()&U.cfo.notna())
gr=U.rev/U.rev_p.where(U.rev_p>0)-1; fcfm=(U.cfo-U.capex.fillna(0))/U.rev.where(U.rev>0)
add={'biotech':{'runq':rq},   # cash vs converts due dropped (principal invalid)
 'software':{'g':gr,'fcfm':fcfm,'sbc':-(U.sbc/U.rev.where(U.rev>0)),'r40':gr+fcfm},
 'semis_hw':{'dgm':U.dgm,'intens':-((U.capex.fillna(0)+U.rd.fillna(0))/U.rev.where(U.rev>0)),'rpo':U.rpo/U.rev.where(U.rev>0)},
 'other_tech':{'gl':gr.groupby(g).rank(pct=True)-U.lev.groupby(g).rank(pct=True),'dgm':U.dgm}}
CB=C.copy()
for b,d in add.items():
    for k,v in d.items(): CB.loc[:,'add_'+k]=np.where(U.bucket==b,r05(v.where(U.bucket==b),g),np.nan)
U['scoreB']=CB.mean(axis=1).where(CB.notna().sum(axis=1)>=4)
def tiers(score,grp):
    x=U[score]; n=x.groupby(grp).transform('count'); rk=x.groupby(grp).rank(method='first')
    return pd.Series(np.select([rk<=n/3,rk>n*2/3],[0,2],1),index=U.index).where(x.notna())
U['tA']=tiers('scoreA',[U.m,U.bucket]); U['tB']=tiers('scoreB',[U.m,U.bucket]); U['tT']=tiers('scoreA',[U.m,U.type])
U.to_parquet('cv2n_panel.parquet')
# ---- portfolios
DES=('2011-01','2017-12'); CON=('2018-01','2024-05')
def legret(d,col,cps):
    w=d.groupby('m').Ticker.transform('size'); d=d.assign(w=1/w)
    ret=d.groupby('m').apply(lambda x:(x.w*x[col]).sum(),include_groups=False)
    W=d.pivot_table(index='m',columns='Ticker',values='w',fill_value=0); to=W.diff().abs().sum(axis=1); to.iloc[0]=1
    return ret, ret-to*cps, d.groupby('m').size()
def spread(mask,tcol,col='rc',cps=0.00125):
    d=U[mask&U[tcol].notna()]
    top=legret(d[d[tcol]==2],col,cps); bot=legret(d[d[tcol]==0],col,cps)
    n=pd.concat([top[2],bot[2]],axis=1).min(axis=1); ok=n>=15
    return (top[0]-bot[0]).where(ok), (top[1]-bot[1]).where(ok), ok, top
def sb_mean(x,Bn=2000,L=6):
    x=x.dropna().values; n=len(x); ms=[]
    for _ in range(Bn):
        i=[];j=rng.integers(n)
        while len(i)<n: i.append(j); j=(j+1)%n if rng.random()>1/L else rng.integers(n)
        ms.append(x[i].mean())
    return np.percentile(ms,5),np.percentile(ms,95)
rows=[];SER={}
def summ(id_,g_,n_,ok):
    rec={'id':id_}; ins=False
    for nm,(a,b) in [('d',DES),('c',CON),('f',(DES[0],CON[1]))]:
        okw=ok.loc[a:b]; x=n_.loc[a:b].dropna(); xg=g_.loc[a:b].dropna()
        rec.update({nm+'_n':len(x),nm+'_okfrac':okw.mean() if len(okw) else 0,nm+'_mean':x.mean(),nm+'_gross':xg.mean(),nm+'_t':nw_t(x),
                    nm+'_sr':x.mean()/x.std()*12**.5 if len(x)>2 else np.nan,nm+'_mdd':maxdd(x) if len(x) else np.nan,nm+'_worst':x.min() if len(x) else np.nan,nm+'_hit':(x>0).mean() if len(x) else np.nan})
        if nm in 'dc' and (rec[nm+'_okfrac']<0.5 or len(x)<12): ins=True
    rec['insufficient']=ins; x=n_.dropna()
    if not ins:
        rec['p']=2*(1-stats.norm.cdf(abs(rec['f_t']))); rec['ci5'],rec['ci95']=sb_mean(x); rec['skew']=stats.skew(x); rec['kurt']=stats.kurtosis(x,fisher=False)
    SER[id_]=n_; rows.append(rec)
idx=pd.Series(True,index=U.index)
for cid,arm,b in [('C01','tA',None),('C02','tA','biotech'),('C03','tA','software'),('C04','tA','semis_hw'),('C05','tA','other_tech'),
                  ('C06','tB',None),('C07','tB','biotech'),('C08','tB','software'),('C09','tB','semis_hw'),('C10','tB','other_tech')]:
    m=idx if b is None else (U.bucket==b); gs,ns,ok,_=spread(m,arm); summ(cid,gs,ns,ok)
for cid,t in [('C13','balanced'),('C14','busted'),('C15','equity')]:
    gs,ns,ok,_=spread(U.type==t,'tT'); summ(cid,gs,ns,ok)
# ---- T2: top-tier convert vs top-tier stock vs CWB (Sharpe diff, bootstrap)
def yah(t):
    j=json.load(open(f'../hy/data/y_{t}.json'))['chart']['result'][0]
    s=pd.Series(j['indicators']['adjclose'][0]['adjclose'],index=pd.to_datetime(j['timestamp'],unit='s')).dropna().resample('ME').last(); s.index=s.index.to_period('M').astype(str); return s.pct_change()
ETF={t:yah(t) for t in ['CWB','ICVT','SPY','QQQ','XBI','IGV','SMH']}
fr=lambda s: pd.Series(s.values,index=[nxt(i) for i in s.index])   # formation-indexed -> return month
cash=pd.Series(pd.read_csv('../hy/data/fred_DTB3.csv').set_index('date').iloc[:,0].pipe(pd.to_numeric,errors='coerce').values,index=pd.to_datetime(pd.read_csv('../hy/data/fred_DTB3.csv').date)).resample('ME').last()/1200
cash.index=cash.index.to_period('M').astype(str); cash=cash.shift(1)
d=U[U.tA==2]; tc,tcn,_=legret(d,'rc',0.00125); ts,tsn,_=legret(d,'r',0.0010)
tcn,tsn=fr(tcn),fr(tsn); cwb=ETF['CWB'].reindex(tcn.index)
def sdiff(x,y,Bn=2000,L=6):
    z=pd.concat([x,y],axis=1).dropna(); a,b=z.iloc[:,0].values,z.iloc[:,1].values; n=len(a); f=lambda a,b:(a.mean()/a.std()-b.mean()/b.std())*12**.5; d0=f(a,b); ds=[]
    for _ in range(Bn):
        i=[];j=rng.integers(n)
        while len(i)<n: i.append(j); j=(j+1)%n if rng.random()>1/L else rng.integers(n)
        ds.append(f(a[i],b[i]))
    ds=np.array(ds); return d0,np.mean(np.abs(ds-ds.mean())>=abs(d0)),np.percentile(ds,5),np.percentile(ds,95)
for cid,y in [('C11',tsn),('C12',cwb)]:
    ex1=tcn-cash.reindex(tcn.index); ex2=y.reindex(tcn.index)-cash.reindex(tcn.index); rec={'id':cid,'insufficient':False}
    for nm,(a,b) in [('d',DES),('c',CON),('f',(DES[0],CON[1]))]:
        a1,b1=nxt(a),nxt(b); z=pd.concat([ex1.loc[a1:b1],ex2.loc[a1:b1]],axis=1).dropna()
        rec[nm+'_n']=len(z); rec[nm+'_mean']=(z.iloc[:,0].mean()/z.iloc[:,0].std()-z.iloc[:,1].mean()/z.iloc[:,1].std())*12**.5 if len(z)>12 else np.nan
        rec[nm+'_gross']=np.nan; rec[nm+'_t']=np.nan
    d0,p,lo,hi=sdiff(ex1,ex2); rec.update({'p':p,'ci5':lo,'ci95':hi,'f_sr':np.nan}); rows.append(rec)
rows.append({'id':'C16','insufficient':True,'note':'LLM arm not run (no API key; 144A OMs not on EDGAR; clean window beyond panel)'})
R=pd.DataFrame(rows).set_index('id').reindex([f'C{i:02d}' for i in range(1,17)])
run=R[~R.insufficient.astype(bool)&R.p.notna()]; m=len(run); o=run.p.rank(method='first'); q=(run.p*m/o).sort_values(ascending=False).cummin().clip(upper=1)
R['q']=q; var_sr=max((R.f_sr/12**.5).var(),0.022)
def dsr(sr,n,sk,ku,N):
    gm=0.5772156649; sr0=math.sqrt(var_sr)*((1-gm)*stats.norm.ppf(1-1/N)+gm*stats.norm.ppf(1-1/(N*math.e)))
    return stats.norm.cdf((sr-sr0)*math.sqrt(n-1)/math.sqrt(max(1e-9,1-sk*sr+(ku-1)/4*sr**2)))
for N in (16,940): R[f'dsr{N}']=[dsr(r.f_sr/12**.5,r.f_n,r.skew,r.kurt,N) if (r.f_sr==r.f_sr and not r.insufficient) else np.nan for r in R.itertuples()]
R['sign_both']=(R.d_mean>0)&(R.c_mean>0)
R['verdict']=np.where(R.insufficient.astype(bool),'INSUFFICIENT',np.where(R.sign_both&(R.f_mean>0)&(R.q<0.10),'PASS','FAIL'))
R.to_csv('cv2n_results.csv')
# ---- descriptive T2/T3 per bucket: top-tier convert vs top-tier stock vs CWB vs sector ETF
SECT={'overall':'QQQ','biotech':'XBI','software':'IGV','semis_hw':'SMH','other_tech':'QQQ'}
vix=pd.read_csv('../hy/data/fred_VIXCLS.csv'); vix=pd.Series(pd.to_numeric(vix.iloc[:,1],errors='coerce').values,index=pd.to_datetime(vix.iloc[:,0])).resample('ME').mean(); vix.index=vix.index.to_period('M').astype(str)
D=[]
for b,etf in SECT.items():
    d=U[(U.tA==2)&((U.bucket==b) if b!='overall' else True)]
    if d.groupby('m').size().median()<15: D.append({'bucket':b,'note':'INSUFFICIENT'}); continue
    _,c,_=legret(d,'rc',0.00125); _,st,_=legret(d,'r',0.0010); c,st=fr(c),fr(st)
    spy=ETF['SPY']
    for nm,x in [('convert',c),('stock',st),('CWB',ETF['CWB']),(etf,ETF[etf])]:
        x=x.reindex(c.index).dropna(); e=x-cash.reindex(x.index); sp=spy.reindex(x.index)
        up=x[sp>0].mean()/sp[sp>0].mean(); dn=x[sp<0].mean()/sp[sp<0].mean(); v=vix.reindex(x.index)
        D.append({'bucket':b,'series':nm,'n':len(x),'ann_ret':(1+x).prod()**(12/len(x))-1,'sharpe':e.mean()/e.std()*12**.5,'mdd':maxdd(x),'upcap':up,'dncap':dn,
                  'beta_spy':np.polyfit(sp,x,1)[0],'corr_spy':x.corr(sp),'corr_qqq':x.corr(ETF['QQQ'].reindex(x.index)),'corr_etf':x.corr(ETF[etf].reindex(x.index)),
                  'corr_spy_stress':x[v>=25].corr(sp[v>=25]),'corr_spy_calm':x[v<=15].corr(sp[v<=15])})
pd.DataFrame(D).to_csv('cv2n_desc.csv',index=False)
cnt=U.groupby(['bucket']).agg(issuers=('cik','nunique'),med_month=('m',lambda x: x.value_counts().median()))
cnt.to_csv('cv2n_counts.csv')
pd.set_option('display.width',250)
print(cnt.to_string()); print('types',U.type.value_counts(normalize=True).round(2).to_dict(),'delta med',round(U.delta.median(),2),'prem med',round(prem[U.index].median(),2))
print(R[['verdict','d_n','c_n','d_mean','c_mean','f_mean','f_gross','f_t','f_sr','f_mdd','f_hit','ci5','ci95','p','q','dsr16','dsr940']].round(4).to_string())
