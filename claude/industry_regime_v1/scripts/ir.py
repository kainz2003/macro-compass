# industry_regime_v1 runner: implements PREREG.md exactly
import pandas as pd, numpy as np, math, json
from scipy import stats
from harness import build_returns, nw_t, maxdd, dsr
F=pd.read_parquet('prep.parquet'); F=F[F.pmin].copy()
REG=pd.read_csv('regimes.csv',index_col=0)
RV={'P':build_returns(F,'P'),'N':build_returns(F,'N')}; RV['D']=RV['P'].where(~F.size_derived)
s=F.sic.fillna(-1).astype(int); s2=s//100
inr=lambda lo,hi: (s>=lo)&(s<=hi)
isin=lambda *c: s.isin(c)
# ---------- bank items (first-reported, own filing date, stale after 548d)
B=pd.read_parquet('facts_bank.parquet'); B=B[B.unit=='USD'].copy()
B['filed']=pd.to_datetime(B.filed); B['end']=pd.to_datetime(B.end); B['start']=pd.to_datetime(B.start,errors='coerce')
B=B.sort_values('filed').drop_duplicates(['cik','tag','start','end'])
F['cikp']=F.cik.astype(str).str.zfill(10)
def asof_inst(tags):
    out=pd.Series(np.nan,index=F.index)
    for t in tags:
        b=B[(B.tag==t)&B.start.isna()][['cik','end','filed','val']].sort_values('filed')
        # latest end known at filed: keep running max end per cik
        b=b.sort_values(['cik','filed']); b['mx']=b.groupby('cik').end.cummax(); b=b[b.end==b.mx]
        x=pd.merge_asof(F[['cikp','dt']].reset_index().sort_values('dt'),b.rename(columns={'cik':'cikp'}).sort_values('filed'),left_on='dt',right_on='filed',by='cikp')
        x=x.set_index('index'); v=x.val.where((x.dt-x.end).dt.days<=548)
        out=out.fillna(v)
    return out
def asof_ann(tag):
    b=B[(B.tag==tag)&B.start.notna()].copy(); b=b[((b.end-b.start).dt.days.between(340,390))][['cik','end','filed','val']]
    b=b.sort_values(['cik','filed']); b['mx']=b.groupby('cik').end.cummax(); b=b[b.end==b.mx]
    x=pd.merge_asof(F[['cikp','dt']].reset_index().sort_values('dt'),b.rename(columns={'cik':'cikp'}).sort_values('filed'),left_on='dt',right_on='filed',by='cikp').set_index('index')
    return x.val.where((x.dt-x.end).dt.days<=548)
dep=asof_inst(['Deposits'])
loans=asof_inst(['LoansAndLeasesReceivableNetReportedAmount','LoansAndLeasesReceivableNetOfDeferredIncome','LoansAndLeasesReceivableGrossCarryingAmount','FinancingReceivableExcludingAccruedInterestBeforeAllowanceForCreditLoss'])
cre=asof_inst(['LoansAndLeasesReceivableCommercialRealEstate','LoansReceivableCommercialRealEstate'])
ied=asof_ann('InterestExpenseDeposits')
# ---------- signals (oriented: higher = predicted good) or groups (1 good / 0 bad)
debt=F.ltd.fillna(0)+F['std'].fillna(0); ebitda=F.oi+F.da.fillna(0)
nde=((debt-F.cash.fillna(0))/ebitda).where(ebitda>0, np.inf).where(F.oi.notna())
gp=F.gp.fillna(F.rev-F.cogs)
mrank=lambda x,mask: x.where(mask).groupby(F.m).rank(pct=True)
bank=isin(6021,6022,6029,6035,6036)
fq=(mrank(dep/loans,bank)+mrank(-(ied/dep),bank))/2
invd=(F.inv/F.cogs*365); invd_p=(F.inv_p/F.cogs_p*365)
payout=(F['div'].fillna(0)/F.ni).where(F.ni>0, np.inf).where(F.ni.notna())
util=inr(4900,4949); u_score=(mrank(F.lev,util)+mrank(payout,util))/2
rk2=lambda x: x.groupby([F.m,s2]).rank(pct=True)
# distress: average rank of lev(high), roa(low), cash/assets(low), vol3(high), price(low) across SC
sc=F.SC
dscore=(mrank(F.lev,sc)+mrank(-F.roa,sc)+mrank(-(F.cash/F.assets),sc)+mrank(F.vol3,sc)+mrank(-F.price,sc))/5
dtop=dscore.groupby(F.m).rank(pct=True)>0.9
# Russell additions: rows in formation months list..list+5 for tickers added at that list
Mb=pd.read_parquet('/tmp/claude-0/s/649389484484/scratchpad/cov/members.parquet'); Mb['Ticker']=Mb.Ticker.str.replace('.','-',regex=False); Mb['list']=pd.to_datetime(Mb['list'])
lists=sorted(Mb['list'].unique()); mem={L:set(Mb[Mb['list']==L].Ticker) for L in lists}
addrows=set()
for i in range(1,len(lists)):
    L=lists[i]; p0=pd.Timestamp(L).to_period('M')
    for t in mem[L]-mem[lists[i-1]]:
        for h in range(6): addrows.add((t,str(p0+h)))
isadd=pd.Series([ (a,b) in addrows for a,b in zip(F.Ticker,F.m)],index=F.index)
cyc=s2.isin(list(range(10,18))+[24,25,26,32,33,34,35,37]+list(range(40,48))+[50,51])
E_P=isin(1311,1321)
H={ # id: (universe mask, kind, value, regime, group)
1:(sc&E_P,'sig',-nde,'HY_narrow',1),
2:(sc&E_P,'sig',-F.ag,'WTI_fall',1),
3:(sc&isin(1381,1382,1389,3533),'sig',(F.sga.fillna(0)+F.da.fillna(0))/F.rev.where(F.rev>0),'RIG_up',1),
4:(sc&isin(1000,1040,1044),'sig',gp/F.rev.where(F.rev>0),'RR_fall',1),
5:(sc&bank,'sig',fq,'STEEP',2),
6:(sc&bank,'sig',-(cre/loans),'HIKE',2),
7:(sc&isin(6035,6036,6111,6162,6163),'sig',-(loans/F.assets),'R_up',2),
8:(sc&isin(6798),'sig',-F.lev,'R_up',2),
9:(sc&(isin(2834,2835,2836,3841,3842,3845,8731)),'grp',(F.ni>0).astype(float).where(F.ni.notna()),'R_up',3),
10:(sc&(inr(2833,2836)|inr(3841,3845)|inr(8000,8099)|isin(8731)),'sig',-(F.rd.fillna(0)/F.assets),'CR_widen',3),
11:(sc&(inr(7370,7379)|inr(3570,3579)),'grp',((F.cfo-F.capex.fillna(0))>0).astype(float).where(F.cfo.notna()),'R_up',3),
12:(sc&isin(3674),'sig',-(invd-invd_p),'none',3),
13:(sc&((inr(3400,3599)&~inr(3570,3579))|inr(3700,3799)|inr(3810,3829)|isin(8711)),'sig',F.rev/F.rev_p.where(F.rev_p>0)-1,'ISM_up',4),
14:(sc&inr(5200,5999),'sig',-F.lev,'SENT_neg',4),
15:(sc&(inr(1520,1531)|inr(1700,1799)|isin(2421,3290,5031,5211)|inr(2430,2439)|inr(3270,3275)),'sig',-F.lev,'MORT_fall',4),
16:(sc&util,'sig',-u_score,'R_up',4),
17:(sc,'sig',-rk2(F.accr),'none',5),
18:(sc,'sig',-rk2(F.issue),'none',5),
19:(isadd,'grp',(~cyc).astype(float).where(s>=0),'none',5),
20:(sc,'grp',(~dtop).astype(float).where(dscore.notna()),'CR_tight',5),
}
TIER={'low':(50,25,10),'mid':(100,50,20),'high':(200,100,40)}
def bps(dv,sc_): a,b,c=TIER[sc_]; return np.where(dv<1e6,a,np.where(dv<10e6,b,c))
mcp10=F[sc].groupby('m').mcap.quantile(0.1); mcmed=F[sc].groupby('m').mcap.median()
F['unshort']=(F.price<3)|(F.dv3<2e5)|(F.mcap<F.m.map(mcp10)).fillna(False)
F['fee']=np.where((F.mcap>=F.m.map(mcmed))&(F.price>=5),0.005,0.03)
def weights(g,lc):
    if not lc: return pd.Series(1/len(g),index=g.index)
    w=np.minimum(g.dv3.fillna(0),g.dv3.median()).clip(lower=1); w=w/w.sum()
    for _ in range(20):
        if w.max()<=0.1+1e-9: break
        w=w.clip(upper=0.1); w=w/w.sum()
    return w
def run(h,var,lc):
    univ,kind,val,reg,_=H[h]; r=RV[var]
    d=F.loc[univ&val.notna()&r.notna(),['Ticker','m','dv3','vol3','unshort','fee']].copy()
    d['v']=val[d.index].replace([np.inf],1e18).replace([-np.inf],-1e18); d['r']=r[d.index]
    if kind=='sig':
        med=d.groupby('m').v.transform('median'); n=d.groupby('m').v.transform('size'); rk=d.groupby('m').v.rank(method='first')
        d['good']=(rk>n/2).astype(int)
    else: d['good']=d.v.astype(int)
    d=d[(d.good==1)|~d.unshort]   # exclude un-shortable from short (bad) leg
    rows=[]; Wprev={}; turn={}; tc={k:{} for k in TIER}; brw={}; legs={}
    for m,g in d.groupby('m'):
        G,Bd=g[g.good==1],g[g.good==0]
        if len(G)<25 or len(Bd)<25: rows.append((m,np.nan,len(G),len(Bd))); Wprev={}; continue
        wg,wb=weights(G,lc),weights(Bd,lc)
        rows.append((m,(wg*G.r).sum()-(wb*Bd.r).sum(),len(G),len(Bd)))
        W=pd.concat([wg.set_axis(G.Ticker.values),-wb.set_axis(Bd.Ticker.values)]); W=W.groupby(level=0).sum()
        P=pd.Series(Wprev); dW=W.sub(P,fill_value=0).abs(); dv=pd.concat([G,Bd]).groupby('Ticker').dv3.first().reindex(dW.index).fillna(0)
        turn[m]=dW.sum()/2
        for k in TIER: tc[k][m]=(dW*bps(dv.values,k)/1e4).sum()
        brw[m]=(wb*Bd.fee).sum()/12; Wprev=W.to_dict(); legs[m]=(dW.astype(float),dv.astype(float),pd.concat([G,Bd]).groupby('Ticker').vol3.first().reindex(dW.index).fillna(0.03).astype(float))
    S=pd.DataFrame(rows,columns=['m','ls','ng','nb']).set_index('m')
    S['on']=REG[reg].reindex(S.index).fillna(False).astype(bool)
    S['turn']=pd.Series(turn); S['brw']=pd.Series(brw)
    for k in TIER: S['net_'+k]=S.ls-pd.Series(tc[k])-S.brw
    return S,legs
W1=('2011-01','2016-12'); W2=('2017-01','2022-12'); WF=('2011-01','2022-12')
def capacity(S,legs,w=WF):
    on=S[S.on&S.ls.notna()].loc[w[0]:w[1]]; ms=[m for m in on.index if m in legs]
    if not ms: return np.nan
    gross=(on.ls-on.brw).mean()
    def net(aum):
        c=[(legs[m][0]*(bps(legs[m][1].values,'mid')/1e4+legs[m][2]*np.sqrt(aum*legs[m][0]/legs[m][1].clip(lower=1e4)))).sum() for m in ms]
        return gross-np.mean(c)
    if net(1e5)<=0: return 0.0
    lo,hi=1e5,1e11
    for _ in range(40):
        mid=math.sqrt(lo*hi); lo,hi=(mid,hi) if net(mid)>0 else (lo,mid)
    return lo
def stat(S,w,col='ls',on=True):
    x=S.loc[w[0]:w[1]]; x=x[x.on==on] if on is not None else x
    v=x[col].dropna(); return v
out=[]; series={}
for h in H:
    for var in 'PND':
        for lc in (0,1):
            S,legs=run(h,var,lc); key=f'H{h}|{"LC" if lc else "EW"}|{var}'; series[key]=S
            rec={'id':key,'h':h,'w':'LC' if lc else 'EW','var':var,'regime':H[h][3],'group':H[h][4]}
            ins=False
            for nm,w in [('d',W1),('c',W2),('f',WF)]:
                x=S.loc[w[0]:w[1]]; xo=x[x.on]; thin=xo.ls.isna().mean() if len(xo) else 1; v=xo.ls.dropna()
                rec.update({f'{nm}_mean':v.mean(),f'{nm}_t':nw_t(v),f'{nm}_n':len(v),f'{nm}_thin':thin,f'{nm}_net_mid':xo.net_mid.mean()})
                vo=x[~x.on].ls.dropna(); rec[f'{nm}_off']=vo.mean() if len(vo) else np.nan
                if nm in 'dc' and (thin>0.5 or len(v)<12): ins=True
            vf=S.loc[WF[0]:WF[1]]; vf=vf[vf.on]
            rec.update({'insufficient':ins,'f_net_low':vf.net_low.mean(),'f_net_high':vf.net_high.mean(),'turn':vf.turn.mean(),'brw':vf.brw.mean(),
                        'ng':vf.ng.median(),'nb':vf.nb.median(),'mdd':maxdd(vf.ls.dropna()) if vf.ls.notna().any() else np.nan,
                        'diff_onoff':rec['f_mean']-rec['f_off'] if H[h][3]!='none' else np.nan})
            v=vf.ls.dropna()
            if len(v)>=12 and v.std()>0:
                rec['sr_m']=v.mean()/v.std(); rec['skew']=float(stats.skew(v)); rec['kurt']=float(stats.kurtosis(v,fisher=False))
                rec['p']=2*(1-stats.norm.cdf(abs(rec['f_t']))) if rec['f_t']==rec['f_t'] else np.nan
            rec['cap_usd']=capacity(S,legs) if (var=='P' and not ins and len(v)>=12) else np.nan
            out.append(rec); print(key, 'INS' if ins else '', round(rec.get('d_t',np.nan) or np.nan,2), round(rec.get('c_t',np.nan) or np.nan,2), flush=True)
R=pd.DataFrame(out); R.to_csv('ir_raw.csv',index=False)
pd.concat({k:v for k,v in series.items()}).to_parquet('ir_series.parquet')
