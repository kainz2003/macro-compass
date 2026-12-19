import pandas as pd, os, json, gzip, re, pickle, requests, time
E=os.path.expanduser('~/.cache/macro-compass/hist/ext')
U=pd.read_parquet('universe.parquet').set_index('Ticker')
st=pd.read_csv('departures_status.csv').set_index('Ticker')
base=[l.strip() for l in open('unres.txt')]          # the original 1,369
S=pd.read_parquet('spans_all.parquet')
ids=pd.read_csv('unres_ids.csv',dtype={'cik':str}).set_index('Ticker')
dd=pd.read_csv(f'{E}/sc/delist-detection/output/delistings.csv'); dd['T']=dd.ticker.astype(str).str.upper().str.replace('.','-',regex=False)
P=pickle.load(open('/tmp/claude-0/s/649389484484/scratchpad/P_jb.pkl','rb'))
jb=set(str(c).split('-')[0] if re.match(r'.+-\d{6}$',str(c)) else str(c) for c in P['close'].columns)
cur=json.load(open(f'{E}/sec_ids/company_tickers_exchange.json')); cur=pd.DataFrame(cur['data'],columns=cur['fields'])
curT=dict(zip(cur.ticker.str.upper().str.replace('.','-',regex=False),cur.cik))
def subs(c):
    p=f'{E}/sec_ids/subs/{int(c):010d}.json.gz'
    return json.load(gzip.open(p,'rt')) if os.path.exists(p) else None
DL={'25','25-NSE'}; DR={'15-12B','15-12G','15-15D','15-12B/A','15-12G/A'}
NONCOMMON=re.compile(r'\b(PFD|PREF|PREFERRED|UNITS?|WTS?|WARRANTS?|RIGHTS?|DEP SHS|DEPOSITARY|NOTES?|ETF|FUND|ETN|CVR|TRUST UNITS?)\b')
yah={}
def yahoo_cov(t,d):
    p=f'{E}/yahoo_cov/{t}.json.gz'
    if not os.path.exists(p):
        r=requests.get(f'https://query1.finance.yahoo.com/v8/finance/chart/{t}',params={'range':'max','interval':'1wk'},headers={'User-Agent':'Mozilla/5.0'},timeout=30)
        gzip.open(p,'wt').write(json.dumps({'status':r.status_code,'body':r.text[:400000]})); time.sleep(0.3)
    j=json.load(gzip.open(p,'rt'))
    try:
        ts=json.loads(j['body'])['chart']['result'][0]['timestamp']; return pd.to_datetime(min(ts),unit='s')<=d+pd.Timedelta(days=7)
    except Exception: return False
import importlib.util,sys
sys.argv=['x'];exec(open('ids.py').read().split('lk={}')[0].split('p=pd.read_csv')[0]+'\n'+'STOP='+open('ids.py').read().split('STOP=')[1].split('lk={}')[0])
NORM=norm
out=[]
for t in base:
    u=U.loc[t]; ll=u.last_list; lb=u.left_by; s=st.loc[t]
    sp=S[S.Ticker==t]
    before=sp[sp['first']<=ll+pd.Timedelta(days=7)]
    last_px=before['last'].max() if len(before) else pd.NaT
    last_src=before.loc[before['last'].idxmax(),'src'] if len(before) else ''
    later=sp[sp['first']>ll+pd.Timedelta(days=7)]
    qual_cens=before[(before['last']>=ll-pd.Timedelta(days=7))&before.censored]
    r=ids.loc[t]; cands=[int(x) for x in str(r.cik).split(';') if x and x!='nan']
    chosen=None; info=[]
    for c in cands:
        j=subs(c)
        if not j: continue
        fr=j['filings']['recent']; f=pd.DataFrame({'form':fr['form'],'date':pd.to_datetime(fr['filingDate'])})
        active=((f.date>=ll-pd.Timedelta(days=400))&(f.date<=ll+pd.Timedelta(days=60))).any()
        nwin=int(((f.date>=ll-pd.Timedelta(days=400))&(f.date<=ll+pd.Timedelta(days=60))).sum())
        info.append((c,j,f,active,nwin))
    act=[x for x in info if x[3]]
    if len(act)>1:
        a1=[x for x in act if t in [y.upper().replace('.','-') for y in x[1].get('tickers',[])]]
        a2=[x for x in act if NORM(x[1].get('name',''))==r.name_key]
        srt=sorted(act,key=lambda x:-x[4])
        act=a1 if len(a1)==1 else (a2 if len(a2)==1 else ([srt[0]] if srt[0][4]>=3*max(1,srt[1][4]) else act))
    if len(act)==1: chosen=act[0]
    elif len(info)==1 and not act: chosen=None
    rec=dict(ticker=t,company_russell=u.company,first_list=u.first_list.date(),last_list=ll.date(),left_index_by=lb.date() if pd.notna(lb) else None,
             status_after_sina=s.status)
    if chosen:
        c,j,f,_,_n=chosen; post=f[f.date>=ll]
        d25=post[post.form.isin(DL)].date.min(); d15=post[post.form.isin(DR)].date.min()
        lastf=f.date.max(); tick=[x.upper() for x in j.get('tickers',[])]; exch=[x for x in j.get('exchanges',[]) if x]
        rec.update(cik=c,cik_basis=r.cik_source if 'ticker_map' in r.cik_source else 'name_match+filings_during_membership',
                   sec_name=j.get('name'),sic=j.get('sic'),sic_desc=j.get('sicDescription'),state_inc=j.get('stateOfIncorporation'),
                   current_sec_tickers=';'.join(tick),current_sec_exchanges=';'.join(exch),last_sec_filing=lastf.date(),
                   form25_date=d25.date() if pd.notna(d25) else None,form15_date=d15.date() if pd.notna(d15) else None,
                   files_20f=bool(f.form.isin(['20-F','40-F']).any()))
    else:
        rec.update(cik=';'.join(map(str,cands)) if cands else None,cik_basis=('ambiguous: '+str(len(cands))+' candidates' if cands else 'no SEC name match'))
    dr=dd[(dd['T']==t)]; dr=dr[pd.to_datetime(dr.last_trade_date,errors='coerce')>=ll]
    rec.update(dd_bucket=dr.bucket.iloc[0] if len(dr) else None,dd_exchange=dr.exchange.iloc[0] if len(dr) else None,
               dd_last_trade=dr.last_trade_date.iloc[0] if len(dr) else None)
    rec.update(last_price_date=last_px.date() if pd.notna(last_px) else None,last_price_source=last_src,
               later_company_on_ticker=';'.join(sorted(later.src.unique())),later_first=later['first'].min().date() if len(later) else None,
               censored_source=';'.join(sorted(qual_cens.src.unique())),in_johnbrick=t in jb)
    # delisting date and type
    dd_date=rec.get('form25_date') or rec.get('dd_last_trade') or rec.get('form15_date')
    rec['delist_date_est']=dd_date; rec['delist_date_basis']='form25' if rec.get('form25_date') else ('delist_detection' if rec.get('dd_last_trade') else ('form15' if rec.get('form15_date') else ''))
    rec['delist_year']=pd.Timestamp(dd_date).year if dd_date else (lb.year if pd.notna(lb) else None)
    if rec['dd_bucket']: rec['delist_type']=rec['dd_bucket']
    elif rec.get('form25_date'): rec['delist_type']='exchange delisting (Form 25; reason not classified)'
    elif rec.get('form15_date'): rec['delist_type']='deregistration (Form 15)'
    else: rec['delist_type']='unknown'
    mf=last_px if pd.notna(last_px) and last_px<ll else (u.first_list if pd.isna(last_px) else last_px)
    rec['missing_from']=pd.Timestamp(mf).date(); rec['missing_to']=pd.Timestamp(dd_date).date() if dd_date else (lb.date() if pd.notna(lb) else None)
    rec['missing_to_basis']=rec['delist_date_basis'] or 'next Russell list (upper bound unknown)'
    # classification
    name=str(u.company).upper(); still=False; newcov=False
    if chosen:
        tick=rec['current_sec_tickers'].split(';') if rec['current_sec_tickers'] else []
        recent=pd.Timestamp(rec['last_sec_filing'])>=pd.Timestamp('2026-01-01')
        still=bool(tick) and recent and not rec.get('form15_date')
        if still:
            nt=[x for x in tick if x!=t]
            newcov=any(yahoo_cov(x.replace('.','-'),ll) for x in nt[:2])
            rec['new_ticker_checked']=';'.join(nt[:2])
    if s.status!='uncovered': cat,why='resolved_by_sina','Sina price path covers membership and ends'
    elif NONCOMMON.search(name) or (chosen and str(rec.get('sic'))=='6770') or (chosen and rec['files_20f']):
        cat='universe_review'; why='non-common share' if NONCOMMON.search(name) else ('blank-check/SPAC (SIC 6770)' if str(rec.get('sic'))=='6770' else 'foreign private issuer (20-F/40-F filer)')
    elif still and newcov: cat,why='still_trading_new_ticker_priced','SEC shows current ticker '+rec['new_ticker_checked']+'; Yahoo history covers membership'
    elif still: cat,why='still_trading_elsewhere','SEC shows current ticker(s) and filings in 2026; no price matched yet'
    elif not chosen: cat,why='unverified_identity',rec['cik_basis']
    elif len(later) and not len(before): cat,why='reused_ticker','sources only hold a later company on this ticker (from '+str(rec['later_first'])+')'
    elif len(qual_cens): cat,why='partial_price_censored','price runs to the end of '+rec['censored_source']+' but not to delisting'
    else: cat,why='genuine_data_failure','identity confirmed via SEC; no free source has the final prices'
    rec['category']=cat; rec['category_reason']=why
    out.append(rec)
O=pd.DataFrame(out); O.to_csv('missing_classified.csv',index=False)
print(O.category.value_counts().to_string())
