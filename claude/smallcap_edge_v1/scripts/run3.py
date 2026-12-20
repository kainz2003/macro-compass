import pandas as pd, numpy as np
from harness import *
from scipy import stats
M=pd.read_csv('macro_m.csv').set_index('m')
dev=M.loc['2010-07':'2022-05']
REG={'rate_high':M.y10>dev.y10.median(),'slope_steep':M.slope>dev.slope.median(),'credit_wide':M.credit>dev.credit.median(),'cpi_high':M.cpi_yoy>dev.cpi_yoy.median(),
     'neword_up':M.neword_yoy>0,'usd_up':M.usd_yoy>0,'recession':M.recession.astype(bool)}
FAC=['bm','fcfp','gpa','roa','mom12_1','vol3','ag','nsize','ami3','VQ','SCmLC_all']
res=[]
for f in FAC:
    s=pd.read_parquet(f'series/{f}_SC.parquet' if f!='SCmLC_all' else 'series/SCmLC_all.parquet').ls
    s=s[(s.index>=DEV[0])&(s.index<=DEV[1])]
    prevm=[str(pd.Period(i,'M')-1) for i in s.index]   # regime known at formation month-end
    for rn,rg in REG.items():
        flag=rg.reindex(prevm).values.astype(bool)
        a,b=s[flag],s[~flag]
        if min(len(a),len(b))<12: continue
        t=stats.ttest_ind(a,b,equal_var=False).statistic
        res.append(dict(factor=f,regime=rn,n_on=len(a),mean_on=a.mean(),t_on=nw_t(a),mean_off=b.mean(),t_off=nw_t(b),diff_t=t))
        log_trial({'id':f'macro|{f}|{rn}|P','n':len(s),'mean':a.mean()-b.mean(),'t':t,'sr_ann':np.nan})
R=pd.DataFrame(res); R.to_csv('res3.csv',index=False)
print(R.sort_values('diff_t',key=abs,ascending=False).head(15).round(4).to_string())
print('n tests',len(R),'|diff_t|>2:',int((R.diff_t.abs()>2).sum()),'|t_on|>2 or |t_off|>2:',int(((R.t_on.abs()>2)|(R.t_off.abs()>2)).sum()))
