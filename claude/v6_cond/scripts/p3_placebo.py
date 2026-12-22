"""New placebos for T3 construction (3 eras): P1 T3 scores shuffled within sector x size-tercile x month cells (200);
P2 factor-matched random: monthly OLS fit of T3 score on momentum, value (BM) and size ranks + residuals permuted (100)."""
import sys, pickle, numpy as np, pandas as pd
from multiprocessing import Pool
from v6lib import *
ctx = build(); me = ctx['me']; mask = ctx['mask']; ind = ctx['ind']; cols = mask.columns
T3 = dict(mode='list', q=0.2, buf=0.2, reb='q')
size_t = (ctx['mcap'].where(mask).rank(axis=1, pct=True) * 3).clip(upper=2.999) // 1
OP = pickle.load(open(O6 + 'osap_panels.pkl', 'rb'))
L = pickle.load(open(H + 'study/long_panel_1995.pkl', 'rb'))
mpx = L['adj'].groupby(L['adj'].index.to_period('M')).last(); mpx.index = mpx.index.to_timestamp('M'); mpx = mpx.reindex(me.to_period('M').to_timestamp('M')); mpx.index = me
X = {'mom': (mpx.shift(1) / mpx.shift(12) - 1), 'val': OP['BM'].reindex(index=me, columns=cols), 'size': ctx['mcap']}
XR = {k: v.where(mask).rank(axis=1, pct=True) for k, v in X.items()}
sc = ctx['score_t3'].where(mask)
cell = (pd.DataFrame({c: [ind.get(c, 'NA')] * len(me) for c in cols}, index=me).astype(str) + '|' + size_t.astype(str))
def p1(seed):
    rng = np.random.default_rng(seed); out = sc.copy() * np.nan
    for t in me:
        s = sc.loc[t].dropna()
        if len(s) < 30:
            continue
        g = cell.loc[t, s.index]
        out.loc[t, s.index] = s.groupby(g.values).transform(lambda v: rng.permutation(v.values)).values
    return out
FIT, RES = {}, {}
for t in me:
    s = sc.loc[t].dropna()
    if len(s) < 30:
        continue
    Z = pd.DataFrame({k: XR[k].loc[t, s.index] for k in XR}).fillna(0.5); A = np.c_[np.ones(len(s)), Z.values]
    b = np.linalg.lstsq(A, s.values, rcond=None)[0]; FIT[t] = pd.Series(A @ b, index=s.index); RES[t] = s.values - A @ b
def p2(seed):
    rng = np.random.default_rng(seed); out = sc.copy() * np.nan
    for t in FIT:
        out.loc[t, FIT[t].index] = FIT[t].values + rng.permutation(RES[t])
    return out
def job(a):
    kind, seed = a
    from v5eng import run, metrics
    s = p1(seed) if kind == 'P1' else p2(seed); r = {'kind': kind, 'seed': seed}
    for e in ERAS:
        mm = months(ctx, e); D = run(ctx, mm, dict(T3, score=s)); m = metrics(D, ctx); ic, bs = sigstats(ctx, s, mm)
        r |= {f'{k}_{e}': m[k] for k in ('active', 'sharpe', 'maxdd', 'vs_sp', 'cagr')} | {f'buy_sell_{e}': bs, f'ic_{e}': ic}
    return r
if __name__ == '__main__':
    jobs = [('P1', s) for s in range(200)] + [('P2', 1000 + s) for s in range(100)]
    with Pool(int(sys.argv[1]) if len(sys.argv) > 1 else 3) as p:
        R = pd.DataFrame(p.map(job, jobs, chunksize=4))
    R.to_csv(O6 + 'v6_placebo.csv', index=False); print(R.groupby('kind').median().round(4).T.to_string())
