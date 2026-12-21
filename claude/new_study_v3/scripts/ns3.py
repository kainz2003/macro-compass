"""new_study_v3: runs H1a/H1b/H2/H5a-c exactly per PREREG.md; H3/H4 INSUFFICIENT (no own LLM API key).
Caches all downloads in $NS3 (scratch, never committed)."""
import os, io, json, time, zipfile, threading, urllib.request, warnings
import numpy as np, pandas as pd, statsmodels.api as sm
from concurrent.futures import ThreadPoolExecutor
warnings.filterwarnings('ignore')
S = '/tmp/claude-0/s/649389484484/scratchpad'; D = os.environ.get('NS3', S + '/ns3')
UA = os.environ['SEC_USER_AGENT']; NT = 8; BONF = 0.05 / NT
_lock = threading.Lock(); _last = [0.0]
def get(url, sec=False, tries=4):
    for k in range(tries):
        try:
            if sec:
                with _lock:
                    w = 0.13 - (time.time() - _last[0])
                    if w > 0: time.sleep(w)
                    _last[0] = time.time()
            req = urllib.request.Request(url, headers={'User-Agent': UA if sec else 'Mozilla/5.0'})
            return urllib.request.urlopen(req, timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            time.sleep(2 * (k + 1))
        except Exception: time.sleep(2 * (k + 1))
    return None
def cached(path, fn):
    if not os.path.exists(path):
        b = fn()
        if b is None: open(path + '.none', 'w').close(); return None
        open(path, 'wb').write(b)
    return open(path, 'rb').read()

# ---------- Ken French daily ME deciles + NYSE ME breakpoints ----------
KF = 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/'
def kf_csv(name):
    z = cached(f'{D}/data/{name}.zip', lambda: get(KF + name + '.zip'))
    zf = zipfile.ZipFile(io.BytesIO(z)); return zf.read(zf.namelist()[0]).decode('latin1').splitlines()
L = kf_csv('Portfolios_Formed_on_ME_daily_CSV')
h = next(i for i, l in enumerate(L) if l.strip().startswith(',') and 'Lo 10' in l)
rows = []
for l in L[h + 1:]:
    p = l.split(',')
    if len(p) < 5 or not p[0].strip().isdigit(): break
    rows.append(p)
cols = ['date'] + [c.strip() for c in L[h].split(',')[1:]]
kf = pd.DataFrame(rows, columns=cols); kf['date'] = pd.to_datetime(kf.date.str.strip(), format='%Y%m%d')
kf = kf.set_index('date'); dec = ['Lo 10'] + [f'Dec {i}' for i in range(2, 10)] + ['Hi 10']
kf = kf[dec].astype(float) / 100; kf.columns = range(1, 11)
kf = kf.where(kf > -99 / 100)
kf['f15'] = kf[[1, 2, 3, 4, 5]].mean(axis=1)
cal = kf.index
B = kf_csv('ME_Breakpoints_CSV'); br = []
for l in B:
    p = l.split(',')
    if len(p) > 20 and p[0].strip().isdigit() and len(p[0].strip()) == 6:
        br.append([p[0].strip()] + [float(x) for x in p[2:22]])
br = pd.DataFrame(br).set_index(0); br.index = pd.to_datetime(br.index, format='%Y%m') + pd.offsets.MonthEnd(0)
brk = br[[2 * k for k in range(1, 10)]]  # 10%,20%..90% NYSE ME breakpoints ($mm)

# ---------- events, CIK->ticker, dei shares ----------
iss = pd.read_parquet(f'{S}/p3/data/issues_valid.parquet')
iss['cik'] = iss.cik.astype(int); iss['fd'] = pd.to_datetime(iss.file_date)
ct = json.loads(cached(f'{D}/data/company_tickers.json', lambda: get('https://www.sec.gov/files/company_tickers.json', sec=True)))
sec_t = {int(v['cik_str']): v['ticker'] for v in ct.values()}
ms = pd.read_parquet(f'{S}/sc2/master.parquet').dropna(subset=['cik'])
ms = ms[~ms.departed.fillna(False).astype(bool)]  # departed Russell tickers excluded: recycling risk
ms_t = {int(c): t for c, t in zip(ms.cik, ms.Ticker)}
iss['ticker'] = iss.cik.map(sec_t); iss['tsrc'] = np.where(iss.ticker.notna(), 'sec_current', None)
m2 = iss.ticker.isna() & iss.cik.map(ms_t).notna()
iss.loc[m2, 'ticker'] = iss.loc[m2, 'cik'].map(ms_t); iss.loc[m2, 'tsrc'] = 'russell_master'
ciks = sorted(iss.cik.unique())
def dei(c):
    b = cached(f'{D}/dei/{c}.json', lambda: get(f'https://data.sec.gov/api/xbrl/companyconcept/CIK{c:010d}/dei/EntityCommonStockSharesOutstanding.json', sec=True)) if not os.path.exists(f'{D}/dei/{c}.json.none') else None
    if not b: return c, None
    u = json.loads(b)['units']; v = pd.DataFrame(sum(u.values(), []))
    return c, v[['filed', 'end', 'val']] if len(v) else None
with ThreadPoolExecutor(6) as ex: DEI = dict(ex.map(dei, ciks))

# ---------- prices via yfinance (cached) ----------
import yfinance as yf
def yfh(t):
    f = f'{D}/yf/{t}.parquet'
    if os.path.exists(f): return t, pd.read_parquet(f)
    if os.path.exists(f + '.none'): return t, None
    for k in range(3):
        try:
            h = yf.Ticker(t).history(period='max', auto_adjust=False, actions=True)
            break
        except Exception: h = None; time.sleep(3 * (k + 1))
    if h is None or len(h) == 0: open(f + '.none', 'w').close(); return t, None
    h.index = h.index.tz_localize(None).normalize(); h.to_parquet(f); return t, h
tick = sorted(set(iss.ticker.dropna()) | {'GLD', 'VNQ', 'PREMX'})
with ThreadPoolExecutor(6) as ex: PX = dict(ex.map(yfh, [t.replace('.', '-') for t in tick]))
PX = {k: v for k, v in PX.items() if v is not None}

# ---------- H1/H2 event panel ----------
def clust(y, X=None, g=None):
    X = np.ones((len(y), 1)) if X is None else sm.add_constant(X)
    r = sm.OLS(np.asarray(y, float), X).fit(cov_type='cluster', cov_kwds={'groups': pd.factorize(g)[0]})
    return r.params[-1], r.bse[-1], r.pvalues[-1]
ev = []
for r in iss.itertuples():
    t = r.ticker.replace('.', '-') if isinstance(r.ticker, str) else None
    h = PX.get(t)
    i0 = cal.searchsorted(r.fd)
    rec = dict(ikey=r.ikey, cik=r.cik, fd=r.fd, ticker=t, tsrc=r.tsrc, coupon=r.coupon, K=r.K, mat=r.mat, call=r.call, has_px=h is not None)
    if h is None or i0 + 253 > len(cal) and i0 + 61 > len(cal) or i0 < 3: ev.append(rec); continue
    sp = h['Stock Splits'].replace(0, 1).fillna(1)
    fac = sp[::-1].cumprod()[::-1].shift(-1).fillna(1)   # product of splits strictly after t
    raw = (h.Close * fac).reindex(cal)
    ret = h['Adj Close'].reindex(cal).pct_change(fill_method=None)
    ret[h['Adj Close'].reindex(cal).isna()] = np.nan
    dm2 = cal[i0 - 2]; px = raw.get(dm2)
    sh = DEI.get(r.cik); shv = None
    if sh is not None:
        s = sh[pd.to_datetime(sh.filed) < cal[i0]]
        if len(s): shv = float(s.sort_values(['filed', 'end']).val.iloc[-1])
    if px is not None and np.isfinite(px) and shv:
        me = px * shv / 1e6; bp = brk[brk.index < dm2]
        bcol = int(np.searchsorted(bp.iloc[-1].values, me, side='right')) + 1 if len(bp) else None
    else: bcol = None
    bench = kf[bcol] if bcol else kf['f15']
    ar = (ret - bench)
    def car(a, b):
        if i0 + b >= len(cal): return np.nan
        w = ar.iloc[i0 + a:i0 + b + 1]
        return w.sum() if w.notna().mean() >= 0.8 else np.nan
    rec.update(px_m2=px, shares=shv, decile=bcol, fallback=bcol is None,
               car_a=car(-1, 1), car_b=car(2, 60), car_2=car(2, 252))
    ev.append(rec)
E = pd.DataFrame(ev); E['split'] = np.where(E.fd <= '2017-12-31', 'design', 'confirm'); E['mon'] = E.fd.dt.to_period('M').astype(str)
# H2 composite
E['prem'] = E.K / E.px_m2 - 1
cd = pd.to_datetime(E.call, errors='coerce')
E['cally'] = (cd - E.fd).dt.days / 365.25
E.loc[E.call.astype(str).str.lower().str.contains('not redeem|none', na=False), 'cally'] = (E.mat - E.fd).dt.days / 365.25
E['yr'] = E.fd.dt.year
z = lambda s: (s - s.mean()) / s.std(ddof=0) if s.notna().sum() > 1 and s.std(ddof=0) > 0 else s * np.nan
Z = pd.concat([E.groupby('yr')[c].transform(z) for c in ['prem', 'cally', 'coupon']], axis=1)
E['comp'] = Z.mean(axis=1).where(Z.notna().sum(axis=1) >= 2)
E.to_parquet(f'{D}/events.parquet')

out = []
def grade(eff_d, eff_c, p, eff, thr, n_ok, ci):
    if not n_ok: return 'INSUFFICIENT'
    if not (eff_d > 0 and eff_c > 0) or eff <= 0: return 'REJECTED'
    return 'VALIDATED' if p < BONF and eff >= thr else 'PROMISING'
def evrow(tid, col, cost, sub=None, descriptive=False):
    X = E if sub is None else sub
    res = {}
    for s in ['design', 'confirm', 'all']:
        x = X if s == 'all' else X[X.split == s]
        x = x.dropna(subset=[col])
        if col == 'h2':
            if len(x) < 6: res[s] = (np.nan, np.nan, np.nan, len(x)); continue
            b, se, p = clust(x[col].values, x[['top']].values.astype(float), x.mon)
        else:
            if len(x) < 2: res[s] = (np.nan, np.nan, np.nan, len(x)); continue
            b, se, p = clust(x[col].values, None, x.mon)
        res[s] = (-b - cost, se, p, len(x))   # predicted negative: tradable effect = -b - cost
    (ed, _, _, nd), (ec, _, pc, nc), (ea, sa, pa, na_) = res['design'], res['confirm'], res['all']
    nmin = 30 if col != 'h2' else 30
    ok = nd >= nmin and nc >= nmin
    g = grade(ed, ec, pa, ea, 0.01, ok, None)
    lo, hi = ea - 1.96 * sa, ea + 1.96 * sa
    out.append(dict(trial=tid, unit='per event', n_design=nd, n_confirm=nc, eff_design=ed, eff_confirm=ec, effect=ea,
                    ci_lo=lo, ci_hi=hi, mde80=2.8 * sa, p_raw=pa, p_bonf=min(1, pa * NT), p_confirm=pc,
                    grade=g + (' (descriptive)' if descriptive else ''), informative_null=bool(g in ('REJECTED', 'PROMISING') and hi < 0.01)))
evrow('N3-H1a', 'car_a', 0.0, descriptive=True)
evrow('N3-H1b', 'car_b', 0.002)
H = E.dropna(subset=['comp', 'car_2']).copy()
H['terc'] = H.groupby('split').comp.transform(lambda s: pd.qcut(s.rank(method='first'), 3, labels=False))
H = H[H.terc != 1]; H['top'] = (H.terc == 2).astype(int); H['h2'] = H.car_2
# H2 n check: >=30 events per split in the tested (top+bottom) sample
evrow('N3-H2', 'h2', 0.002, sub=H)

# ---------- H5 trend filter ----------
fr = pd.read_csv(f'{S}/hy/data/fred_DTB3.csv'); fr['date'] = pd.to_datetime(fr.date)
tb = pd.to_numeric(fr.set_index('date').value, errors='coerce').ffill()
def nw(x):
    x = np.asarray(x); L_ = int(np.floor(4 * (len(x) / 100) ** (2 / 9)))
    r = sm.OLS(x, np.ones(len(x))).fit(cov_type='HAC', cov_kwds={'maxlags': L_}); return r.params[0], r.bse[0], r.pvalues[0]
def mdd(r): w = (1 + r).cumprod(); return float((w / w.cummax() - 1).min())
for tid, t in [('N3-H5a', 'GLD'), ('N3-H5b', 'VNQ'), ('N3-H5c', 'PREMX')]:
    h = PX[t]; ao = h.Open * h['Adj Close'] / h.Close; ac = h['Adj Close']
    me = ac.groupby(h.index.to_period('M')).last(); sma = me.rolling(10).mean(); sig = (me > sma).where(sma.notna())
    fo = ao.groupby(h.index.to_period('M')).first(); fd_ = pd.Series(h.index, index=h.index).groupby(h.index.to_period('M')).first()
    rows = []
    P = me.index
    for k in range(len(P) - 2):
        m = P[k]
        if pd.isna(sig.iloc[k]): continue
        if P[k + 1] not in fo.index or P[k + 2] not in fo.index: continue
        bh = fo[P[k + 2]] / fo[P[k + 1]] - 1
        rf = tb[:fd_[P[k + 1]]].iloc[-1] / 100 * (fd_[P[k + 2]] - fd_[P[k + 1]]).days / 360
        rows.append(dict(m=m, inpos=bool(sig.iloc[k]), bh=bh, rf=rf))
    M = pd.DataFrame(rows)
    if M.m.iloc[-1] >= pd.Period('2026-12', 'M'): M = M.iloc[:-1]
    sw = M.inpos.astype(int).diff().abs().fillna(M.inpos.astype(int).iloc[0])
    M['st'] = np.where(M.inpos, M.bh, M.rf) - 0.001 * sw; M['d'] = M.st - M.bh
    n = len(M); cut60 = M.m.iloc[int(np.floor(0.6 * n)) - 1]; dend = min(pd.Period('2017-12', 'M'), cut60)
    M['split'] = np.where(M.m <= dend, 'design', 'confirm')
    res = {s: nw((M if s == 'all' else M[M.split == s]).d) for s in ['design', 'confirm', 'all']}
    nd, nc = (M.split == 'design').sum(), (M.split == 'confirm').sum()
    ed, ec, (b, se, p) = res['design'][0] * 12, res['confirm'][0] * 12, res['all']; ea, sa = b * 12, se * 12
    g = grade(ed, ec, p, ea, 0.02, nd >= 60 and nc >= 60, None)
    shp = lambda r: (r - M.rf).mean() / (r - M.rf).std() * np.sqrt(12)
    out.append(dict(trial=tid, unit=f'%/yr vs B&H ({t}, {M.m.iloc[0]}..{M.m.iloc[-1]}, design<= {dend})', n_design=nd, n_confirm=nc,
                    eff_design=ed, eff_confirm=ec, effect=ea, ci_lo=ea - 1.96 * sa, ci_hi=ea + 1.96 * sa, mde80=2.8 * sa,
                    p_raw=p, p_bonf=min(1, p * NT), p_confirm=res['confirm'][2], grade=g,
                    informative_null=bool(g in ('REJECTED', 'PROMISING') and ea + 1.96 * sa < 0.02),
                    sharpe_strat=shp(M.st), sharpe_bh=shp(M.bh), mdd_strat=mdd(M.st), mdd_bh=mdd(M.bh), switches=int(sw.sum())))
for tid in ['N3-H3', 'N3-H4']:
    out.append(dict(trial=tid, grade='INSUFFICIENT', unit='no LLM API key of our own in environment; not substituted'))
R = pd.DataFrame(out); R.to_csv(f'{D}/results.csv', index=False)
# coverage stats
cov = dict(issues=len(E), issuers=E.cik.nunique(), with_ticker=int(E.ticker.notna().sum()), ticker_master=int((E.tsrc == 'russell_master').sum()),
           with_yahoo_px=int(E.has_px.sum()), carA=int(E.car_a.notna().sum()), carB=int(E.car_b.notna().sum()), car252=int(E.car_2.notna().sum()),
           size_fallback_share_carB=float(E.loc[E.car_b.notna(), 'fallback'].mean()), h2_comp=int(E.comp.notna().sum()), h2_tested=len(H),
           h2_by_split=H.split.value_counts().to_dict(), kf_last=str(cal[-1].date()), yf_tickers_ok=len(PX), yf_tickers_tried=len(tick))
json.dump(cov, open(f'{D}/coverage.json', 'w'), indent=1, default=str)
pd.set_option('display.width', 250)
print(R.drop(columns=['unit']).round(4).to_string(index=False)); print(json.dumps(cov, default=str))
