import pandas as pd, json, numpy as np
O=pd.read_csv('missing_final.csv',parse_dates=['delist_date_est','last_price_date','missing_from','missing_to','sina_last','last_list','first_list','left_index_by'])
EX={'1354457':'Nasdaq','876661':'NYSE','1143313':'NYSE American'}
def exch(r):
    f=str(r.form25_filer_cik).lstrip('0').split('.')[0] if pd.notna(r.form25_filer_cik) else ''
    if f in EX: return EX[f],'Form 25 filed by exchange'
    if pd.notna(r.dd_exchange): return str(r.dd_exchange),'delist-detection'
    if pd.notna(r.current_sec_exchanges) and str(r.current_sec_exchanges): return str(r.current_sec_exchanges),'SEC current listing'
    return 'unknown','issuer-filed or no Form 25; not in free sources'
O[['exchange','exchange_basis']]=O.apply(lambda r: pd.Series(exch(r)),axis=1)
RES={'resolved_verified','still_trading_new_ticker_priced','still_trading_elsewhere_priced'}
O['resolution']=np.where(O.category.isin(RES),'resolved','needs_data')
# missing period for needs_data rows
end=O.delist_date_est.fillna(O.left_index_by)
start=O.last_price_date.where(O.last_price_date<end,O.last_list)
start=start.fillna(O.first_list)
nd=O.resolution=='needs_data'
O.loc[nd,'missing_from']=start[nd]; O.loc[nd,'missing_to']=end[nd]
O.loc[~nd,['missing_from','missing_to']]=pd.NaT
O['missing_days']=(O.missing_to-O.missing_from).dt.days
O['permanent_id']=O.cik.where(~O.cik_basis.astype(str).str.startswith(('ambiguous','no SEC')),'')
O['permanent_id_type']=np.where(O.permanent_id.astype(str)!='','SEC CIK','none (identity unverified)')
cols=['ticker','permanent_id','permanent_id_type','cik_basis','company_russell','sec_name','exchange','exchange_basis','first_list','last_list','left_index_by',
 'delist_year','delist_date_est','delist_date_basis','delist_type','last_price_date','last_price_source','missing_from','missing_to','missing_days','missing_to_basis',
 'resolution','category','category_reason','current_sec_tickers','current_sec_exchanges','last_sec_filing','form25_date','form15_date','sina_last',
 'later_company_on_ticker','later_first','censored_source','candidate_ciks_if_ambiguous','sic','sic_desc']
O['candidate_ciks_if_ambiguous']=O.cik.where(O.cik_basis.astype(str).str.startswith('ambiguous'),'')
for c in ['first_list','last_list','left_index_by','delist_date_est','last_price_date','missing_from','missing_to','sina_last']:
    O[c]=pd.to_datetime(O[c]).dt.date
O[cols].sort_values(['resolution','category','delist_year','ticker']).to_csv('/home/user/macro-compass/claude/SMALL_CAP_MISSING_SECURITIES.csv',index=False)
# EODHD list
N=O[nd].copy()
pri={'genuine_data_failure':1,'conflicting_price_end':1,'unverified_terminal':2,'partial_price_censored':2,'still_trading_elsewhere':2,'reused_ticker':3,'unverified_identity':3,'universe_review':3}
N['priority']=N.category.map(pri)
N['eodhd_symbol']=N.ticker.str.replace('-','.',regex=False)+'.US'
N['request_from']=pd.to_datetime(N.first_list).apply(lambda d:(d-pd.DateOffset(years=1)).date())
N['request_to']=pd.to_datetime(N.missing_to).apply(lambda d:(d+pd.DateOffset(days=30)).date() if pd.notna(d) else None)
N['match_check']=np.where(N.category.isin(['reused_ticker','unverified_identity']),'ticker reused or identity unverified: match on company name and dates, not ticker alone','last trade date must land near delist_date_est')
N[['priority','ticker','eodhd_symbol','company_russell','permanent_id','exchange','first_list','last_list','delist_date_est','last_price_date','request_from','request_to','category','match_check']].sort_values(['priority','delist_date_est','ticker']).to_csv('/home/user/macro-compass/claude/EODHD_COVERAGE_CHECK.csv',index=False)
# stats for the report
st=pd.read_csv('departures_status.csv'); un=set(O.ticker)
rest=st[~st.Ticker.isin(un)]
alive=(rest.status=='alive').sum()+O.category.isin(['still_trading_new_ticker_priced','still_trading_elsewhere_priced','still_trading_elsewhere']).sum()
term=(rest.status=='terminal').sum()+(O.category=='resolved_verified').sum()
excl=0
den=len(st)-alive-excl
yrs=range(2009,2027); gap_years={y:int(((N.missing_from<=pd.Timestamp(f'{y}-12-31').date())&(N.missing_to>=pd.Timestamp(f'{y}-01-01').date())).sum()) for y in yrs}
R=dict(total=len(O),by_resolution=O.resolution.value_counts().to_dict(),by_category=O.category.value_counts().to_dict(),
  needs_by_year=N.groupby('delist_year').size().astype(int).to_dict(),needs_by_exchange=N.exchange.value_counts().to_dict(),
  needs_by_type=N.delist_type.value_counts().head(8).to_dict(),gap_years=gap_years,
  missing_days_quartiles=N.missing_days.quantile([.25,.5,.75]).round(0).to_dict(),
  gate_b=dict(departed=len(st),still_trading=int(alive),excluded=int(excl),dead=int(den),with_verified_final=int(term),share=round(term/den,3),
              upper_if_unverified_accepted=round((term+(O.category=='unverified_terminal').sum())/den,3)),
  rest_status=rest.status.value_counts().to_dict())
json.dump(R,open('gap_stats.json','w'),indent=1,default=str); print(json.dumps(R,default=str)[:2500])
