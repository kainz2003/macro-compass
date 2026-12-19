import pandas as pd, json
O=pd.read_csv('missing_classified.csv',parse_dates=['delist_date_est','form25_date','form15_date','dd_last_trade','last_sec_filing'])
S=pd.read_parquet('spans_all.parquet'); s=S[S.src=='sina'].set_index('Ticker')
ends=s['last'].value_counts(); stale=set(ends[ends>=20].index)-{s['last'].max()}
O['sina_last']=O.ticker.map(s['last'])
def fix(r):
    if r.category!='resolved_by_sina': return r.category,r.category_reason
    if r.status_after_sina=='alive':
        if pd.notna(r.last_sec_filing) and r.last_sec_filing>=pd.Timestamp('2026-01-01'): return 'still_trading_elsewhere_priced','Sina series runs to 2026-12 and SEC filings continue in 2026'
        if pd.notna(r.last_sec_filing): return 'reused_ticker','Sina ticker still trades but SEC filings for this company stopped '+str(r.last_sec_filing.date())
        return 'unverified_identity','Sina ticker still trades; company not matched in SEC'
    g25=(r.sina_last-r.form25_date).days if pd.notna(r.form25_date) else None
    gdd=(r.sina_last-r.dd_last_trade).days if pd.notna(r.dd_last_trade) else None
    g15=(r.sina_last-r.form15_date).days if pd.notna(r.form15_date) else None
    if (g25 is not None and -10<=g25<=20) or (gdd is not None and abs(gdd)<=10) or (g25 is None and gdd is None and g15 is not None and -60<=g15<=10):
        return 'resolved_verified','Sina final price date agrees with '+('Form 25' if g25 is not None and -10<=g25<=20 else ('delist-detection' if gdd is not None and abs(gdd)<=10 else 'Form 15'))
    if g25 is not None or gdd is not None or g15 is not None:
        return 'conflicting_price_end','Sina ends '+str(r.sina_last.date())+(' (stale source cutoff)' if r.sina_last in stale else '')+'; SEC/delist date '+str(r.delist_date_est.date())
    if r.sina_last in stale: return 'conflicting_price_end','Sina ends on stale cutoff '+str(r.sina_last.date())+'; no SEC date to confirm'
    return 'unverified_terminal','Sina series ends '+str(r.sina_last.date())+' but no independent delisting date to confirm it'
O[['category','category_reason']]=O.apply(lambda r: pd.Series(fix(r)),axis=1)
O.to_csv('missing_final.csv',index=False)
print(O.category.value_counts().to_string())
