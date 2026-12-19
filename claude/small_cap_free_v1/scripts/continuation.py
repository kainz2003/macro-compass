import pandas as pd, json, gzip, os
from engine import B, nk
E=os.path.expanduser('~/.cache/macro-compass/hist/ext/sec_ids/subs')
U=pd.read_parquet('/tmp/claude-0/s/649389484484/scratchpad/cov/universe.parquet'); U['key']=U.company.map(nk)
ST=pd.read_csv('/tmp/claude-0/s/649389484484/scratchpad/cov/departures_status.csv').set_index('Ticker').status
R=pd.read_csv('all_results.csv',parse_dates=['src_last'])
F=pd.read_csv('finra_last.csv',parse_dates=['finra_last']).set_index('ticker')
conf=set(R[(R.result=='confirmed')&(R.source!='ticker_change_continuation')].ticker)
import requests, time
YC=os.path.expanduser('~/.cache/macro-compass/hist/ext/yahoo_cov')
def yahoo_first(t):
    p=f'{YC}/{t}.json.gz'
    if not os.path.exists(p):
        try:
            r=requests.get(f'https://query1.finance.yahoo.com/v8/finance/chart/{t}',params={'range':'max','interval':'1wk'},headers={'User-Agent':'Mozilla/5.0'},timeout=30)
            gzip.open(p,'wt').write(json.dumps({'status':r.status_code,'body':r.text[:400000]})); time.sleep(0.3)
        except Exception: return None
    try:
        jj=json.load(gzip.open(p,'rt')); ts=json.loads(jj['body'])['chart']['result'][0]['timestamp']; return pd.to_datetime(min(ts),unit='s')
    except Exception: return None
out=[]
for _,r in B[B.permanent_id_type=='SEC CIK'].iterrows():
    if r.ticker in conf: continue
    p=f'{E}/{int(float(r.permanent_id)):010d}.json.gz'
    if not os.path.exists(p): continue
    j=json.load(gzip.open(p,'rt')); names={nk(j.get('name',''))}|{nk(x['name']) for x in j.get('formerNames',[])}
    names.discard('')
    def name_at(t):
        for x in j.get('formerNames',[]):
            try:
                if pd.Timestamp(x['from'][:10])<=t<=pd.Timestamp(x['to'][:10]): return nk(x['name'])
            except Exception: pass
        return nk(j.get('name',''))
    c=U[(U.first_list>r.last_list)&(U.first_list<=r.last_list+pd.Timedelta(days=800))&(U.Ticker!=r.ticker)]
    c=c[[k==name_at(fl_) for k,fl_ in zip(c.key,c.first_list)]] if len(c) else c
    fl=F.finra_last.get(r.ticker,pd.NaT)
    if not len(c):
        # SEC current ticker with Yahoo history continuing from the old ticker's last trade
        cur=[t.upper().replace('.','-') for t in j.get('tickers',[]) if t.upper().replace('.','-')!=r.ticker]
        hit=None
        for t2 in cur[:2]:
            if pd.notna(fl) and yahoo_first(t2) is not None and yahoo_first(t2)<=fl+pd.Timedelta(days=30): hit=t2; break
        if not hit: continue
        nt=pd.Series({'Ticker':hit,'company':j.get('name'),'first_list':pd.NaT,'departed':False}); viayahoo=True
    else:
        good=[i for i,x in c.iterrows() if (not x.departed) or ST.get(x.Ticker,'') in ('alive','terminal')]
        nt=c.loc[good[0]] if good else c.iloc[0]; viayahoo=False
    obs=R[(R.ticker==r.ticker)&R.src_last.notna()]
    seen=obs[(obs.src_last-fl).dt.days.abs()<=3] if pd.notna(fl) else obs.iloc[0:0]
    st=('alive_yahoo_sec_current_ticker' if viayahoo else (ST.get(nt.Ticker,'in_universe_current') if nt.departed else 'still_in_index'))
    out.append(dict(ticker=r.ticker,company_russell=r.company_russell,sec_name=j.get('name'),continuation_ticker=nt.Ticker,continuation_russell_name=nt.company,
        continuation_first_list=nt.first_list.date() if pd.notna(nt.first_list) else None,continuation_status=st,old_finra_last=fl.date() if pd.notna(fl) else None,
        old_series_observed_to_finra_last=len(seen)>0,sources=';'.join(sorted(set(seen.source)))))
O=pd.DataFrame(out)
SA=pd.read_parquet('/tmp/claude-0/s/649389484484/scratchpad/cov/spans_all.parquet')
LLm=B.set_index('ticker').last_list
def hist_cover(row):
    sp=SA[SA.Ticker==row.continuation_ticker]
    sp=sp[sp['first']<=LLm[row.ticker]+pd.Timedelta(days=7)]
    return ';'.join(sorted(set(sp.src))) if len(sp) else ''
O['new_ticker_history_covers_membership']=O.apply(hist_cover,axis=1)
good=O.continuation_status.isin(['still_in_index','alive','terminal','in_universe_current','alive_yahoo_sec_current_ticker'])
O['resolved']=(O.old_series_observed_to_finra_last | (O.new_ticker_history_covers_membership!='')) & good
O.to_csv('continuation.csv',index=False); print(len(O),'renames found; resolved',int(O.resolved.sum())); print(O.continuation_status.value_counts().to_dict())
print(O[['ticker','continuation_ticker','continuation_russell_name','old_finra_last','continuation_status','resolved']].head(10).to_string())
