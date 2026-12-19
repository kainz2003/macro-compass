import pandas as pd, numpy as np, difflib, re, os, sys
B=pd.read_csv('/tmp/claude-0/s/649389484484/scratchpad/cov/baseline_1150.csv',parse_dates=['first_list','last_list','delist_date_est','form25_date','form15_date','last_price_date'])
_OV='/tmp/claude-0/s/649389484484/scratchpad/rec/cik_overrides.csv'
if os.path.exists(_OV):
    _o=pd.read_csv(_OV,parse_dates=['form25_date','form15_date','delist_date_est','last_sec_filing']).set_index('ticker')
    B=B.set_index('ticker')
    for _c in _o.columns:
        if _c not in B.columns: B[_c]=None
        B[_c]=B[_c].astype(object); B.loc[_o.index,_c]=_o[_c].astype(object)
    B=B.reset_index()
    for _c in ['form25_date','form15_date','delist_date_est']: B[_c]=pd.to_datetime(B[_c])
STOP={'INC','CORP','CORPORATION','CO','COMPANY','LTD','LIMITED','PLC','LP','LLC','HLDGS','HOLDINGS','HOLDING','GROUP','THE','CL','A','B','NEW','COM','DEL','DE','INTL','INTERNATIONAL','TR','TRUST','SHS','ORD'}
def nk(s): return ' '.join(w for w in re.sub(r'[^A-Z0-9 ]',' ',str(s).upper()).split() if w not in STOP)
def namesim(a,b):
    a,b=nk(a),nk(b)
    if not a or not b: return np.nan
    return difflib.SequenceMatcher(None,a,b).ratio()
def window_ok(last,r):
    b=r.delist_date_basis
    if pd.isna(r.delist_date_est): return None
    g=(last-r.delist_date_est).days
    if b=='form25': return -10<=g<=20
    if b=='delist_detection': return abs(g)<=10
    if b=='form15': return -60<=g<=10
    return None
CUR_SIM=None
ND=pd.read_csv('name_dict.csv',parse_dates=['end']) if os.path.exists('name_dict.csv') else None
def dict_identity(r,flast):
    if ND is None: return False
    d=ND[ND.Ticker==r.ticker]
    for _,x in d.iterrows():
        sim=max([namesim(r.company_russell,x['name']) or 0, namesim(r.sec_name,x['name']) or 0 if pd.notna(r.sec_name) else 0])
        if sim>=0.8 and pd.notna(x['end']) and abs((x['end']-flast).days)<=45: return True
    return False
def score(S,src,censor=None,tol=7,window_start=None):
    """S: Ticker, first, last, [name]. censor: Timestamp after which ends are censored."""
    S=S.copy(); S['first']=pd.to_datetime(S['first'],errors='coerce'); S['last']=pd.to_datetime(S['last'],errors='coerce')
    S=S.dropna(subset=['first','last'])
    if 'name' not in S: S['name']=np.nan
    S=S.groupby('Ticker',as_index=False).agg({'first':'min','last':'max','name':'last'}) if S.Ticker.duplicated().any() else S
    idx=S.set_index('Ticker'); out=[]
    for _,r in B.iterrows():
        t=r.ticker; res=dict(ticker=t,source=src)
        if t not in idx.index: res.update(result='no_data'); out.append(res); continue
        s=idx.loc[t]; nm=namesim(r.sec_name if pd.notna(r.sec_name) else r.company_russell, s['name']) if pd.notna(s['name']) else np.nan
        nm2=namesim(r.company_russell,s['name']) if pd.notna(s['name']) else np.nan
        nmb=np.nanmax([nm,nm2]) if not (np.isnan(nm) and np.isnan(nm2)) else np.nan
        res.update(src_first=s['first'].date(),src_last=s['last'].date(),src_name=s['name'],name_sim=None if np.isnan(nmb) else round(nmb,2))
        leftcens=window_start is not None and s['first']<=window_start+pd.Timedelta(days=tol)
        if s['first']>r.last_list+pd.Timedelta(days=tol) and not leftcens: res.update(result='wrong_identity',why='series starts after last membership (later company)'); out.append(res); continue
        if s['last']<r.last_list-pd.Timedelta(days=tol): res.update(result='wrong_identity',why='series ends before last membership (earlier company)'); out.append(res); continue
        if not np.isnan(nmb) and nmb<0.5: res.update(result='wrong_identity',why=f'name mismatch ({s["name"]})'); out.append(res); continue
        cens=censor is not None and s['last']>=censor
        global CUR_SIM
        CUR_SIM=nmb
        w=window_ok2(s["last"],r)
        if cens: res.update(result='partial',why=f'series runs to source cutoff {censor.date()}')
        elif w is True: res.update(result='confirmed',why=f'last price {s["last"].date()} agrees with {r.delist_date_basis} {r.delist_date_est.date()}')
        elif w is False:
            res.update(result='partial' if s['last']<r.delist_date_est else 'unconfirmed',why=f'last price {s["last"].date()} vs {r.delist_date_basis} {r.delist_date_est.date()}')
        else: res.update(result='unconfirmed',why='no independent delisting date')
        res['extends_path']=bool(pd.isna(r.last_price_date) or s['last']>r.last_price_date)
        out.append(res)
    O=pd.DataFrame(out); return O
def save(O,src):
    os.makedirs('results',exist_ok=True); O.to_csv(f'results/{src}.csv',index=False)
    print(src, O.result.value_counts().to_dict())
FL=pd.read_csv('finra_last.csv',parse_dates=['finra_last']).set_index('ticker') if os.path.exists('finra_last.csv') else None
def window_ok2(last,r):
    w=window_ok(last,r)
    if w is True: return True
    if FL is not None and r.ticker in FL.index:
        f=FL.loc[r.ticker]
        if pd.notna(f.finra_last) and bool(f.get('finra_present_at_list',False)):
            g=(last-f.finra_last).days
            if abs(g)<=3:
                if str(r.permanent_id_type)!='SEC CIK':
                    return True if ((CUR_SIM==CUR_SIM and CUR_SIM is not None and CUR_SIM>=0.8) or dict_identity(r,f.finra_last)) else None   # identity via company name
                if pd.notna(r.delist_date_est):
                    h=(f.finra_last-r.delist_date_est).days
                    if -365<=h<=20: return True
                    lsf=pd.to_datetime(r.last_sec_filing,errors='coerce')
                    if h>20 and pd.notna(lsf) and lsf<=f.finra_last+pd.Timedelta(days=548): return True   # Form 25 was for another security; filings stop after FINRA last
                    return None                       # possible rename
                lsf=pd.to_datetime(r.last_sec_filing,errors='coerce')
                return True if (pd.isna(lsf) or lsf<=f.finra_last+pd.Timedelta(days=548)) else None
            if g<-5: return False   # trading continued after the source's last price: stale
            if w is None: return False
    return w
