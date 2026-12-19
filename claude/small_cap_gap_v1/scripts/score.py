import pandas as pd, os, json, gzip, re, glob, difflib
E=os.path.expanduser('~/.cache/macro-compass/hist/ext')
U=pd.read_parquet('universe.parquet'); M=pd.read_parquet('members.parquet')
S=[pd.read_parquet('spans_local.parquet')]
# yahoo
rows=[]; names={}
for p in glob.glob(f'{E}/yahoo_cov/*.json.gz'):
    t=os.path.basename(p)[:-8]; j=json.load(gzip.open(p,'rt'))
    if j['status']!=200: continue
    try:
        r=json.loads(j['body'])['chart']['result'][0]; ts=r.get('timestamp') or []
        if not ts: continue
        rows.append((t,pd.to_datetime(min(ts),unit='s'),pd.to_datetime(max(ts),unit='s'),'yahoo'))
        names[t]=r['meta'].get('longName') or r['meta'].get('shortName') or ''
    except Exception: pass
S.append(pd.DataFrame(rows,columns=['Ticker','first','last','src']))
# sina
rows=[]
for p in glob.glob(f'{E}/sina/*.parquet'):
    d=pd.read_parquet(p,columns=['date']); 
    if len(d): rows.append((os.path.basename(p)[:-8].upper().replace('.','-'),pd.Timestamp(d.date.min()),pd.Timestamp(d.date.max()),'sina'))
S.append(pd.DataFrame(rows,columns=['Ticker','first','last','src']))
# quotelinks
rows=[]
for p in glob.glob(f'{E}/quotelinks/*.html'):
    if p.endswith('delisted.html'): continue
    h=open(p,encoding='utf-8',errors='replace').read()
    ds=re.findall(r'\["(\d{4}-\d{2}-\d{2})",[0-9.]+\]',h); m=re.search(r'last trade was ([A-Z][a-z]+ \d{1,2}, \d{4})',h)
    if not ds: continue
    last=pd.Timestamp(m.group(1)) if m else pd.Timestamp(max(ds))
    rows.append((os.path.basename(p)[:-5].upper().replace('.','-'),pd.Timestamp(min(ds)),last,'quotelinks'))
S.append(pd.DataFrame(rows,columns=['Ticker','first','last','src']))
S=pd.concat(S,ignore_index=True)
dbmax=S.loc[S.src=='defeatbeta','last'].max()
cens={'wiki':pd.Timestamp('2018-03-01'),'finsaber':pd.Timestamp('2024-12-01'),'defeatbeta':dbmax-pd.Timedelta(days=14),
      'yahoo':pd.Timestamp('2026-12-01'),'sina':pd.Timestamp('2026-11-15'),'quotelinks':pd.Timestamp('2099-01-01')}
S['censored']=S.apply(lambda r: r['last']>=cens[r.src],axis=1)
S.to_parquet('spans_all.parquet')
# gate a: member rows priced at list date (7-day tolerance for weekly sources)
tol=pd.Timedelta(days=7)
G=M[['Ticker','list']].merge(S,on='Ticker',how='left')
G['cov']=(G['first']<=G['list']+tol)&(G['last']>=G['list']-tol)
A=G.groupby(['Ticker','list'])['cov'].any().reset_index()
a_by=A.groupby('list')['cov'].mean()
# gate b
D=U[U.departed].merge(S,on='Ticker',how='left')
D['censored']=D.censored.astype('boolean').fillna(False).astype(bool)
D['qual']=(D['first']<=D['last_list']+tol)&(D['last']>=D['last_list']-tol)
D['alive']=D.qual&D.censored&D.src.isin(['yahoo','sina'])
D['term']=D.qual&~D.censored
dd=pd.read_csv(f'{E}/sc/delist-detection/output/delistings.csv'); dd['Ticker']=dd.ticker.astype(str).str.upper().str.replace('.','-',regex=False)
dd['last_trade_date']=pd.to_datetime(dd.last_trade_date,errors='coerce')
per=D.groupby('Ticker').agg(alive=('alive','any'),term=('term','any')).reset_index()
per=U[U.departed][['Ticker','last_list','left_by','company']].merge(per,on='Ticker',how='left').fillna({'alive':False,'term':False})
ddok=dd[dd.dlret.notna()]
per['dd_dlret']=per.apply(lambda r: ((ddok.Ticker==r.Ticker)&(ddok.last_trade_date>=r.last_list)).any(),axis=1)
per['term_any']=per.term|per.dd_dlret
per['status']=per.apply(lambda r:'alive' if r.alive else ('terminal' if r.term_any else 'uncovered'),axis=1)
per.to_csv('departures_status.csv',index=False)
dead=per[per.status!='alive']
out={'tickers':len(U),'member_rows':len(A),'gate_a_priced':round(A['cov'].mean(),3),
     'gate_a_by_list':{str(k.date()):round(v,3) for k,v in a_by.items()},
     'departed':len(per),'departed_still_trading':int((per.status=='alive').sum()),
     'departed_not_trading':len(dead),'with_final_price':int((dead.status=='terminal').sum()),
     'gate_b_final_return':round((dead.status=='terminal').mean(),3),
     'final_price_by_year_left':{str(k):[int(v.sum()),len(v)] for k,v in (dead.status=='terminal').groupby(dead.left_by.dt.year)}}
# audit: price-source terminal vs delist-detection last trade date
T=D[D.term].merge(dd[['Ticker','last_trade_date']].dropna(),on='Ticker')
T=T[T.last_trade_date>=T.last_list]
T['gap']=(T['last']-T['last_trade_date']).dt.days.abs()
out['audit_terminal_vs_dd']={s:[int((g.gap<=10).sum()),len(g)] for s,g in T.groupby('src')}
# name check on yahoo-alive
al=per[per.status=='alive'].Ticker
def sim(a,b): return difflib.SequenceMatcher(None,a.upper()[:12],b.upper()[:12]).ratio()
cm=dict(zip(U.Ticker,U.company)); nm=[sim(cm[t],names.get(t,'')) for t in al if t in names]
out['alive_yahoo_name_match_ge0.5']=[sum(x>=0.5 for x in nm),len(nm)]
out['source_spans']=S.groupby('src').size().to_dict()
json.dump(out,open('coverage.json','w'),indent=1,default=str); print(json.dumps({k:out[k] for k in ['gate_a_priced','departed','departed_still_trading','departed_not_trading','with_final_price','gate_b_final_return']}))
