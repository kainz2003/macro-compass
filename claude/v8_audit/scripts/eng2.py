"""Independent second engine (no import from v7lib/v8lib). Dict-based, permno-keyed; reads raw inputs directly. Lines: T3, C5, S&P 500 rebuild."""
import json, os, pickle, sys, numpy as np, pandas as pd, polars as pl
O = '/tmp/claude-0/s/649389484484/scratchpad/v7/'; O6 = O + '../v6/'; RD = '/home/user/macro-compass/claude/v8_audit/results/'
R = np.load(O + 'crsp_rec.npz'); ym = [str(x) for x in pd.PeriodIndex(R['ym'], freq='M')]; ti = {m: i for i, m in enumerate(ym)}; pid = {int(p): i for i, p in enumerate(R['permno'])}; RET, CAP = R['ret'], R['cap']; ALIVE = R['alive']
link = {k: int(v) for k, v in json.load(open(O6 + 'permno_link_v7.json')).items()}; ctx = pickle.load(open(O6 + 'ctx_all.pkl', 'rb')); uni = pickle.load(open(os.path.expanduser('~/.cache/macro-compass/hist/study/long_panel_1995.pkl'), 'rb'))['uni'].astype(bool)
for d in (uni, ctx['score_t3'], ctx['fw1']): d.index = pd.Index([str(p) for p in d.index.to_period('M')])
Z = np.load(O + 'cube.npz'); secarr = np.load(O + 'sector.npy'); perm = Z['permno']; zm = [str(m) for m in Z['months']]; sector = {}                       # sector labels are a shared input table
for i, m in enumerate(zm):
    k = np.where(Z['sp'][i])[0]; sector[m] = dict(zip((int(x) for x in perm[Z['slot'][i, k]]), secarr[i, k].tolist()))
cols = {'Predictors': ['GP', 'BM', 'PctAcc', 'cfp', 'EP', 'ShareIss1Y', 'NetPayoutYield', 'PayoutYield', 'Mom12m']}; ps = sorted(set(link.values())); sch = pl.scan_parquet(O + 'Predictors.parquet').collect_schema().names()
df = pl.scan_parquet(O + 'Predictors.parquet').select(['permno', 'yyyymm'] + [c for c in cols['Predictors'] if c in sch]).filter((pl.col('yyyymm') >= 199512) & pl.col('permno').is_in(ps)).collect().to_pandas()
miss = [c for c in cols['Predictors'] if c not in sch]
if miss: df = df.merge(pl.scan_parquet(O + 'Placebos.parquet').select(['permno', 'yyyymm'] + miss).filter((pl.col('yyyymm') >= 199512) & pl.col('permno').is_in(ps)).collect().to_pandas(), on=['permno', 'yyyymm'], how='outer')
df['permno'] = df.permno.astype(int); SIGM = {int(k): v.set_index('permno') for k, v in df.groupby('yyyymm')}
def pct(s): r = s.dropna().rank(); return (r - .5) / len(r)
def by_sector(s, sec):
    s = s.dropna(); out = []
    for _, q in s.groupby(sec.reindex(s.index)):
        if len(q) >= 6: out.append(pct(q))
    return pd.concat(out) if out else s.iloc[:0]
def members(m): return sorted({link[t] for t in uni.columns[uni.loc[m].values] if t in link and link[t] in pid and np.isfinite(CAP[ti[m], pid[link[t]]]) and CAP[ti[m], pid[link[t]]] > 0})
def nxt_ret(p, m):
    v = RET[ti[m] + 1, pid[p]]
    if np.isfinite(v): return float(v)
    if m >= '2010-07':
        c = [ctx['fw1'].at[m, t] for t in TK.get(p, []) if m in ctx['fw1'].index]; c = [x for x in c if np.isfinite(x)]
        if c: return float(c[-1])
    return np.nan
TK = {}; [TK.setdefault(p, []).append(t) for t, p in link.items() if t in ctx['fw1'].columns]
_ew = {}
def ew(m): 
    if m not in _ew: v = [nxt_raw(p, m) for p in members(m)]; _ew[m] = np.nanmean(v)
    return _ew[m]
def nxt_raw(p, m): return RET[ti[m] + 1, pid[p]]
def bear(m):
    i = ti[m]; p = [ym[j] for j in range(i - 24, i)]
    if p[0] < '1995-12': return False
    return np.prod([1 + ew(x) for x in p]) - 1 < 0
def score(m, kind):
    mem = members(m); sec = pd.Series(sector[m]); s = SIGM[int(m.replace('-', ''))].reindex(mem)
    if m >= '2010-07':
        x = {}
        for t in ctx['score_t3'].columns:
            if t in link and link[t] in set(mem):
                v = ctx['score_t3'].at[m, t]
                if np.isfinite(v): x[link[t]] = v
        t3 = pct(pd.Series(x, dtype=float))
    else:
        npy = s.NetPayoutYield.fillna(s.PayoutYield); cf = (s.cfp / s.EP).where(s.EP > 0); P = [by_sector(-s.PctAcc, sec), by_sector(cf, sec), by_sector(-s.ShareIss1Y, sec), by_sector(npy, sec), by_sector(s.GP, sec)]
        if not bear(m): P.append(by_sector(s.Mom12m, sec))
        A = pd.concat(P, axis=1).reindex(mem); t3 = pct(A.mean(axis=1).where(A.notna().sum(axis=1) >= 3).round(6))
    if kind == 'T3': return t3, mem
    c = by_sector((by_sector(s.GP, sec) * by_sector(s.BM, sec)).round(6), sec); return pct((.5 * t3 + .5 * c.reindex(t3.index).fillna(.5)).round(6)), mem
def backtest(kind, a, b, bp=3.):
    w, held, out, ms = {}, set(), [], [m for m in ym if a <= m <= b]
    for i, m in enumerate(ms):
        cost = 0.; mem = members(m)
        if kind == 'index': c = {p: CAP[ti[m], pid[p]] for p in mem}; r = {p: nxt_ret(p, m) for p in mem}; k = [p for p in mem if np.isfinite(r[p])]; out.append(sum(c[p] * r[p] for p in k) / sum(c[p] for p in k)); continue
        if i == 0 or int(m[5:]) in (3, 6, 9, 12):
            s, mem = score(m, kind); cc = pd.Series({p: float(CAP[ti[m], pid[p]]) for p in mem}); s = s.round(5) + 1e-7 * (cc / cc.max()).reindex(s.index); pr = s.rank(pct=True); n = int(round(.2 * len(s))); keep = sorted((p for p in held if p in pr.index and pr[p] >= 1 - n / len(s) - .2), key=lambda p: -pr[p])[:n]; add = [p for p in pr.sort_values(ascending=False).index if p not in set(keep)][:n - len(keep)]; book = keep + add
            c = {p: float(CAP[ti[m], pid[p]]) for p in book}; tot = sum(c.values()); nw = {p: v / tot for p, v in c.items()}; cost = sum(abs(nw.get(p, 0) - w.get(p, 0)) for p in set(nw) | set(w)); w, held = nw, set(book)
        r = {p: nxt_ret(p, m) for p in w}; k = [p for p in w if np.isfinite(r[p])]; gr = sum(w[p] * r[p] for p in k) / sum(w[p] for p in k); out.append(gr - cost * bp / 1e4)
        w = {p: v * (1 + (r[p] if np.isfinite(r[p]) else gr)) for p, v in w.items()}; tot = sum(w.values()); nm = ym[ti[m] + 1]; w = {p: v / tot for p, v in w.items() if ALIVE[ti[nm], pid[p]] and incube(p, nm)}; held = {p for p in held if incube(p, nm)}
    return pd.Series(out, index=ms)
SL = {m: set(int(x) for x in perm[Z['slot'][i][Z['slot'][i] >= 0]]) for i, m in enumerate(zm)}
def incube(p, m): return p in SL.get(m, ())
if __name__ == '__main__':
    from multiprocessing import Pool
    J = [(k, a, b) for k in ('T3', 'C5', 'index') for a, b in (('1996-01', '2009-12'), ('2010-07', '2015-12'), ('2016-01', '2024-11'))]
    with Pool(3) as p: r = p.starmap(backtest, J)
    pd.concat({k: pd.concat([x for x, j in zip(r, J) if j[0] == k]) for k in ('T3', 'C5', 'index')}, axis=1).to_csv(RD + 'eng2_returns.csv')
