import pandas as pd, numpy as np, json, math
from scipy import stats
from harness import dsr
T=pd.DataFrame([json.loads(l) for l in open('trials.jsonl')])
N_study=len(T); N_total=545+N_study
T['p']=2*stats.norm.sf(T.t.abs())
T=T.sort_values('p').reset_index(drop=True)
T['bh_q_study']=np.minimum.accumulate((T.p*N_study/(T.index+1))[::-1])[::-1].clip(upper=1)
T['bonf_total']=(T.p*N_total).clip(upper=1)
sr_m=(T.sr_ann/np.sqrt(12)).dropna(); var_sr=float(sr_m.var())
C={}
for nm in ['cand_liquid_minus_illiquid','cand_highDV_minus_lowDV','cand_SC_additions_minus_rest','cand_SC_ex_additions_minus_SC','gpa_SC']:
    s=pd.read_parquet(f'series/{nm}.parquet')
    for leg in [c for c in ['ls','lo'] if c in s]:
        x=s[leg]; x=x[(x.index>='2010-08')&(x.index<='2022-06')].dropna()
        srm=x.mean()/x.std()
        C[f'{nm}:{leg}']=dict(n=len(x),sr_ann=srm*math.sqrt(12),t=srm*math.sqrt(len(x)),dsr_Ntotal=dsr(srm,len(x),float(x.skew()),float(x.kurt()+3),N_total,var_sr),dsr_Nstudy=dsr(srm,len(x),float(x.skew()),float(x.kurt()+3),N_study,var_sr),
                              p=2*stats.norm.sf(abs(srm*math.sqrt(len(x)))),bonf_total=min(1,2*stats.norm.sf(abs(srm*math.sqrt(len(x))))*N_total))
json.dump({'N_study':N_study,'N_total':N_total,'var_sr_monthly':var_sr,'cands':C},open('mt.json','w'),indent=1,default=float)
T.to_csv('trials_adj.csv',index=False)
print('N_study',N_study,'N_total',N_total,'sd SR(monthly) across trials',round(math.sqrt(var_sr),3))
print(T.head(12)[['id','n','mean','t','p','bh_q_study','bonf_total']].round(4).to_string())
print(pd.DataFrame(C).T.round(3).to_string())
print('trials with BH q<0.10:',int((T.bh_q_study<0.10).sum()),' Bonferroni(total)<0.05:',int((T.bonf_total<0.05).sum()))
