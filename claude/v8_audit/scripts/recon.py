from v8lib import *
E=pd.read_csv(RD+'eng2_returns.csv',index_col=0); r=[]
for e in DEV:
    tt=ERAS[e][1]; ix=[str(m) for m in months[tt]]
    for n,s in (('T3',T3()),('C5',C5()),('index',None)):
        x=bench('SP',tt) if s is None else run(s,'SP',tt)['net']; d=(E.loc[ix,n].values-x)*1e4; r.append(dict(era=e,line=n,months=len(tt),max_gap_bp=np.abs(d).max(),mean_gap_bp=np.abs(d).mean(),months_over_1bp=int((np.abs(d)>1).sum()),active_engine1=(x-bench('SP',tt)).mean()*12,sharpe=(x-rf[tt]).mean()/x.std()*12**.5))
F=pd.DataFrame(r); F.round(4).to_csv(RD+'reconciliation.csv',index=False); print(F.round(4).to_string())
