import pandas as pd, re, os, json, gzip, requests, time, collections
from engine import B
SEC_UA=os.environ.get('SEC_USER_AGENT') or 'research-script admin@example.com'
E=os.path.expanduser('~/.cache/macro-compass/hist/ext/sec_ids')
S=pd.read_csv('/home/user/macro-compass/claude/SMALL_CAP_STILL_MISSING.csv')
T=S[S.permanent_id_type!='SEC CIK'].ticker
import sys
prev=pd.read_csv('cikfix.csv',dtype={'cik':str}) if os.path.exists('cikfix.csv') else None
X=B[B.ticker.isin(T)]
STOP={'INC','CORP','CO','LTD','THE','HLDGS','HLDG','GROUP','GRP','CP','COS','PLC','LP','LLC','&','OF','NEW','DEL','CL','A','B','SA','NV','TR','COM','DE'}
def toks(s): return [t for t in re.sub(r'[^A-Z0-9& ]',' ',s.upper()).split() if t not in STOP]
idx=collections.defaultdict(set); names={}
for line in open(f'{E}/cik-lookup-data.txt',encoding='latin-1'):
    m=re.match(r'(.*):(\d{10}):\s*$',line.rstrip('\n'))
    if not m: continue
    nm,cik=m.group(1),m.group(2); tk=toks(nm)
    if not tk: continue
    names.setdefault(cik,set()).add(nm)
    idx[tk[0][:3]].add((cik,nm))
def sub(r,s):
    if s.startswith(r) or (len(r)>=3 and r in s): return True
    if len(r)>=3 and r[0]==s[0]:
        it=iter(s); return all(ch in it for ch in r)
    return False
def match(rn):
    rt=toks(rn)
    while len(rt)>1 and len(rt[-1])<=2: rt=rt[:-1]

    if not rt: return []
    out=set()
    for cik,nm in idx.get(rt[0][:3],()):
        st=toks(nm)
        if len(st)<len(rt): continue
        if all(sub(r,s) for r,s in zip(rt,st)): out.add(cik)
    return sorted(out)
def subs(cik):
    p=f'{E}/subs/{cik}.json.gz'
    if not os.path.exists(p):
        r=requests.get(f'https://data.sec.gov/submissions/CIK{cik}.json',headers={'User-Agent':SEC_UA},timeout=30); time.sleep(0.12)
        if not r.ok: return None
        gzip.open(p,'wt').write(r.text)
    return json.load(gzip.open(p,'rt'))
def filing_dates(j):
    d=list(j['filings']['recent']['filingDate']); f=list(j['filings']['recent']['form'])
    for extra in j['filings'].get('files',[]):
        p=f"{E}/subs/{j['cik'] if 'cik' in j else ''}_{extra['name']}"
    return pd.to_datetime(pd.Series(d)), pd.Series(f)
rows=[]
for _,r in X.iterrows():
    c=match(r.company_russell)
    active=[]
    for cik in c[:15]:
        j=subs(cik)
        if not j: continue
        d,f=filing_dates(j); per=d[f.isin(['10-K','10-Q','20-F','40-F','N-CSR','10-K405','N-Q'])]
        oldest=pd.to_datetime(j['filings']['files'][0]['filingFrom']) if j['filings'].get('files') else (d.min() if len(d) else pd.NaT)
        lo=min(oldest, per.min()) if len(per) else oldest
        if len(per) and pd.notna(lo) and lo<=r.last_list and per.max()>=r.last_list-pd.Timedelta(days=200): active.append((cik,j.get('name'),j.get('tickers')))
    if len(active)>1:
        import difflib
        def best(cik): return max(difflib.SequenceMatcher(None,' '.join(toks(r.company_russell)),' '.join(toks(n))).ratio() for n in names[cik])
        sc=sorted(((best(a[0]),a) for a in active),reverse=True)
        if sc[0][0]-sc[1][0]>=0.15: active=[sc[0][1]]
    rows.append(dict(ticker=r.ticker,company_russell=r.company_russell,n_name_matches=len(c),active=len(active),
        cik=active[0][0] if len(active)==1 else '',sec_name=active[0][1] if len(active)==1 else '',cands='|'.join(f'{a}:{b}' for a,b,_ in active)))
O=pd.DataFrame(rows); O.to_csv('cikfix2.csv',index=False)
print(len(O),'unique CIK:',(O.cik!='').sum(),'ambig:',(O.active>1).sum(),'none:',(O.active==0).sum())
print(O[O.cik!=''][['ticker','company_russell','sec_name']].head(30).to_string())
