"""Gap 9: price-only second universe. Gap 10: S&P price cross-check 2014-25 and one-day moves above 50%."""
import os, glob, json, pickle, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
L = os.environ['L'] + '/'; R = L + 'tp/AndyLongest_HistoricalIndexPrices/data/'; RDD = '/home/user/macro-compass/claude/v9_data/results/'; o = []
def panel(ix, col=None):
    X, A = {}, {}
    for f in sorted(glob.glob(R + ix + '/constituents/*/prices_daily.parquet')):
        d = pd.read_parquet(f); d.columns = [c.lower() for c in d.columns]; dc = next(c for c in d.columns if 'date' in c); d.index = pd.to_datetime(d[dc]); d = d[~d.index.duplicated()]; n = f.split('/')[-2]; X[n] = d['close'] if 'close' in d else d.iloc[:, 1]; a = next((c for c in d.columns if 'adj' in c and 'close' in c), None); A[n] = d[a] if a and d[a].notna().any() else X[n]
    panel.cols = list(d.columns); return pd.DataFrame(X).sort_index(), pd.DataFrame(A).sort_index()
C, A = panel('sp500'); A = C.copy(); print('sp500 columns', panel.cols, C.shape); P = pickle.load(open(L + 'P_jb.pkl', 'rb')); J, JA = P['close'], P['adj']; J = J.loc[:, ~J.columns.duplicated()]; JA = JA.loc[:, ~JA.columns.duplicated()]; k = [t for t in C if t in J]; ix = C.index.intersection(J.index); a, b = C.loc[ix, k], J.loc[ix, k]; ra, rb = A.loc[ix, k].pct_change(fill_method=None), JA.loc[ix, k].pct_change(fill_method=None); q = ra.notna() & rb.notna(); d = (ra - rb).abs().where(q); lv = (a / b - 1).abs().where(a.notna() & b.notna()); per = lv.median()
S = dict(names_compared=len(k), cells=int(q.sum().sum()), return_within_1pt=float((d < .01).sum().sum() / q.sum().sum()), return_within_5bp=float((d < .0005).sum().sum() / q.sum().sum()), names_below_99pct_agreement=int((((d < .01).sum() / q.sum().clip(lower=1)) < .99).sum())); print({x: round(v, 4) for x, v in S.items()}); pd.Series(S).round(5).to_csv(RDD + 'g10_crosscheck.csv')
mem = pickle.load(open(L + 'v6/ctx_all.pkl', 'rb'))['mask'].astype(bool); mem.index = mem.index.to_period('M'); r = JA.pct_change(fill_method=None).stack(); r = r[r.abs() > .5]
for (dt, t), v in r.items():
    pm = dt.to_period('M')
    if t in mem and pm in mem.index and mem.loc[pm, t]: w = A[t].pct_change(fill_method=None).get(dt, np.nan) if t in A else np.nan; vol = np.nan; o.append(dict(date=str(dt.date()), ticker=t, move=round(v, 3), second_source=None if not np.isfinite(w) else round(w, 3), raw_close_move=round(float(J[t].pct_change(fill_method=None).get(dt, np.nan)), 3), next_day=round(float(JA[t].pct_change(fill_method=None).shift(-1).get(dt, np.nan)), 3)))
M = pd.DataFrame(o); import requests; from concurrent.futures import ThreadPoolExecutor
def yh(x):
    t = x[1].split('-')[0]; a = int(pd.Timestamp(x[0]).timestamp())
    try: j = requests.get(f'https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1={a - 864000}&period2={a + 864000}&interval=1d', headers={'User-Agent': 'Mozilla/5.0'}, timeout=30).json()['chart']['result'][0]; c = pd.Series(j['indicators']['adjclose'][0]['adjclose'], pd.to_datetime(j['timestamp'], unit='s').normalize()); return float(c.pct_change(fill_method=None).get(pd.Timestamp(x[0]), np.nan))
    except Exception: return np.nan
with ThreadPoolExecutor(6) as ex: M['yahoo'] = list(ex.map(yh, M[['date', 'ticker']].values.tolist()))
M.loc[M.ticker.str.contains('-') & ((M.yahoo - M.move).abs() > .02), 'yahoo'] = np.nan      # recycled ticker: a different company today
M['status'] = np.where(((M.second_source.astype(float) - M.move).abs() < .02) | ((M.yahoo - M.move).abs() < .02), 'verified', np.where(M.yahoo.isna() & M.second_source.isna(), 'no second source', 'disagrees')); M.to_csv(RDD + 'g10_big_moves.csv', index=False); print(M.status.value_counts().to_dict()); print(M.tail(8).to_string(index=False)); out = []
def met(x): x = x.dropna(); return x.mean() / x.std() * 12 ** .5
for u in ('nikkei225', 'eurostoxx50', 'hsi', 'sp500'):
    C, A = (C, A) if u == 'sp500_' else panel(u); inx = C.notna(); lr = np.log(A).diff(); m = A.ffill(limit=5).resample('ME').last(); mm = m.pct_change(fill_method=None); mem_ = inx.resample('ME').last(); mom = m.shift(1) / m.shift(12) - 1; lvv = -lr.rolling(252, min_periods=120).std().resample('ME').last(); big = int((mm.abs() > 1).sum().sum())
    for n, s in (('momentum 12-1', mom), ('low volatility', lvv), ('both', mom.where(mem_).rank(axis=1, pct=True) + lvv.where(mem_).rank(axis=1, pct=True))):
        s = s.where(mem_); rk = s.rank(axis=1, pct=True); f = mm.shift(-1); ew = f.where(s.notna()).mean(axis=1); t_ = f.where(rk > .8).mean(axis=1); bt = f.where(rk <= .2).mean(axis=1); ok = s.notna().sum(axis=1) >= 20; x = (t_ - ew)[ok].dropna(); out.append(dict(universe=u, rule=n, months=len(x), names=int(s.notna().sum(axis=1)[ok].median()) if ok.any() else 0, active=x.mean() * 12, t=x.mean() / x.std() * len(x) ** .5, sharpe_top=met(t_[ok]), sharpe_ew=met(ew[ok]), top_minus_bottom=(t_ - bt)[ok].mean() * 12, returns_above_100pct=big))
F = pd.DataFrame(out); F.round(4).to_csv(RDD + 'g9_second_universe.csv', index=False); print(F.round(3).to_string(index=False))
