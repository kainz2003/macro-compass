import pandas as pd, glob, os, json, numpy as np
from engine import B
C='/home/user/macro-compass/claude'
R=pd.concat([pd.read_csv(f) for f in glob.glob('results/*.csv')],ignore_index=True)
if os.path.exists('rename_chain.csv'):
    rc=pd.read_csv('rename_chain.csv')
    m={'confirmed_via_rename':'confirmed','partial_via_rename':'partial','new_ticker_discontinuous':'wrong_identity','new_ticker_no_prices':'no_data','no_new_ticker_found':'no_data'}
    rr=pd.DataFrame({'ticker':rc.ticker,'source':'sina_rename_chain','result':rc.result.map(m),'src_first':rc.get('new_first'),'src_last':rc.get('new_last'),
        'why':'old ticker to FINRA last '+rc.old_finra_last.astype(str)+'; new ticker '+rc.get('new_ticker',pd.Series(['']*len(rc))).astype(str)+' via DoltHub symbol name match'})
    R=pd.concat([R,rr],ignore_index=True)
if os.path.exists('cont4.csv'):
    c4=pd.read_csv('cont4.csv'); c4=c4[c4.status=='confirmed'].drop_duplicates('ticker')
    c4r=pd.DataFrame({'ticker':c4.ticker,'source':'rename_then_delist','result':'confirmed','src_last':c4.end_date,
        'why':'renamed to '+c4.new_ticker+' (SEC formerNames + name dictionary); new-ticker series continuous from old last trade '+c4.old_finra_last.astype(str)+' ('+c4.continuity_sources+'); final obs '+c4.end_date.astype(str)+' from '+c4.end_sources+' matches '+c4.evidence+'; corporate actions across the rename need checking before return use'})
    R=pd.concat([R[~R.source.eq('rename_then_delist')],c4r],ignore_index=True)
if os.path.exists('continuation.csv'):
    ct=pd.read_csv('continuation.csv'); ct=ct[ct.resolved]
    cr=pd.DataFrame({'ticker':ct.ticker,'source':'ticker_change_continuation','result':'confirmed','src_last':ct.old_finra_last,
        'why':'ticker change: old series observed to FINRA last '+ct.old_finra_last.astype(str)+' ('+ct.sources.astype(str)+'); continues as Russell ticker '+ct.continuation_ticker+' ('+ct.continuation_russell_name+')'})
    R=pd.concat([R[~R.source.eq('ticker_change_continuation')],cr],ignore_index=True)
R.to_csv('all_results.csv',index=False)
rank={'confirmed':0,'unconfirmed':1,'partial':2,'wrong_identity':3,'no_data':4}
R['rk']=R.result.map(rank)
best=R.sort_values(['rk']).groupby('ticker').first().reset_index()
conf=R[R.result=='confirmed']
srcs=conf.groupby('ticker').source.agg(lambda s:';'.join(sorted(set(s))))
F=pd.read_csv('finra_last.csv')
X=B.merge(best[['ticker','result','source','src_first','src_last','why']],on='ticker',how='left').merge(F[['ticker','finra_last','finra_note']],on='ticker',how='left')
X['confirmed_sources']=X.ticker.map(srcs)
X['outcome']=X.result.fillna('no_data')
# recoveries
rec=X[X.outcome=='confirmed'].copy()
rec['final_price_date']=rec.src_last
rec['evidence']=rec.why
cols=['ticker','permanent_id','company_russell','sec_name','exchange','delist_year','delist_type','category','last_list','delist_date_est','delist_date_basis','finra_last','final_price_date','confirmed_sources','source','src_first','evidence']
rec[cols].sort_values(['delist_year','ticker']).to_csv(f'{C}/SMALL_CAP_FREE_RECOVERIES.csv',index=False)
# partial paths (extend observed history) listed in still-missing
part=R[R.result=='partial'].groupby('ticker').src_last.max()
still=X[X.outcome!='confirmed'].copy(); still['best_partial_path_end']=still.ticker.map(part)
EQ=pd.read_csv(f'{C}/EODHD_COVERAGE_CHECK.csv')[['ticker','eodhd_symbol','request_from','request_to']]
still=still.merge(EQ,on='ticker',how='left')
wb=pd.read_csv('wb_avail.csv')[['ticker','hp_ts','hp_gap']]; still=still.merge(wb,on='ticker',how='left')
still['eodhd_priority']=np.select([still.category.isin(['genuine_data_failure','conflicting_price_end'])&(still.permanent_id_type=='SEC CIK'),still.outcome.isin(['partial','unconfirmed'])],[1,2],3)
sc=['ticker','permanent_id','permanent_id_type','company_russell','sec_name','exchange','delist_year','delist_type','category','last_list','delist_date_est','delist_date_basis','finra_last','finra_note','last_price_date','best_partial_path_end','outcome','source','why','eodhd_priority','eodhd_symbol','request_from','request_to','hp_ts']
still[sc].sort_values(['eodhd_priority','delist_year','ticker']).to_csv(f'{C}/SMALL_CAP_STILL_MISSING.csv',index=False)
idn=still[still.category.isin(['unverified_identity','reused_ticker'])|still.why.astype(str).str.contains('rename')]
idn[['ticker','company_russell','sec_name','permanent_id','permanent_id_type','category','last_list','finra_last','finra_note','outcome','why']].to_csv(f'{C}/SMALL_CAP_IDENTITY_UNRESOLVED.csv',index=False)
# source coverage
rows=[]
for s,g in R.groupby('source'):
    v=g.result.value_counts()
    uniq=set(g[g.result=='confirmed'].ticker)-set(R[(R.result=='confirmed')&(R.source!=s)].ticker)
    f=pd.to_datetime(g.src_first,errors='coerce'); l=pd.to_datetime(g.src_last,errors='coerce')
    rows.append(dict(source=s,securities_tested=len(g),ticker_present=int((g.result!='no_data').sum()),confirmed=int(v.get('confirmed',0)),confirmed_unique=len(uniq),partial=int(v.get('partial',0)),unconfirmed=int(v.get('unconfirmed',0)),wrong_identity=int(v.get('wrong_identity',0)),no_data=int(v.get('no_data',0)),
        years_covered=f'{f.min().year if f.notna().any() else ""}-{l.max().year if l.notna().any() else ""}'))
SC=pd.DataFrame(rows).sort_values('confirmed',ascending=False); SC.to_csv(f'{C}/SMALL_CAP_SOURCE_COVERAGE.csv',index=False)
n=len(rec); stats=dict(confirmed_total=n,remaining=len(B)-n,coverage=round((1489+n)/2636,4),coverage_if_unconfirmed=round((1489+n+(X.outcome=='unconfirmed').sum())/2636,4),
  outcome=X.outcome.value_counts().to_dict())
def rate(col):
    g=X.groupby(col).outcome.agg(lambda s:f"{(s=='confirmed').sum()}/{len(s)}"); return g.to_dict()
X['exch1']=X.exchange.astype(str).str.split(';').str[0]
X['period']=pd.cut(X.delist_year,[0,2014,2017,2020,2030],labels=['2010-14','2015-17','2018-20','2021-26'])
stats.update(by_year=rate('delist_year'),by_period=rate('period'),by_exchange=rate('exch1'),by_type=rate('delist_type'),by_category=rate('category'))
json.dump(stats,open('final_stats.json','w'),indent=1,default=str); print(json.dumps({k:stats[k] for k in ['confirmed_total','remaining','coverage','coverage_if_unconfirmed','outcome','by_period','by_category']},default=str))
print(SC.to_string(index=False))
