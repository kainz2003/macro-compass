"""Tier 3 ideas (lighter)."""
from v9lib import *; from t2 import hist, JOBS as _J; _J.clear() if _J is JOBS else None
import v9lib; v9lib.JOBS.clear()
mixd = lambda Ds: dict(net=np.mean([D['net'] for D in Ds], 0), bench=Ds[0]['bench'], turn=np.mean([D['turn'] for D in Ds], 0), W=[], tt=Ds[0]['tt']); cus = lambda f: (None, dict(custom=f)); GN = (10, 20, 30, 50, 75, 100, 150)
te = lambda n, N: trail(books(n, N), 36, 12, 'std') * 12 ** .5
def insec(n, u): s = np.asarray(line(n, u), float); o = np.full(slot.shape, np.nan); return np.stack([pd.Series(np.where(UN[u][t], -s[t], np.nan)).groupby(np.maximum(SEC[t], 0)).rank(method='first').values if UN[u][t].any() else o[t] for t in range(NT)])
for k in (1, 2, 3, 5): add(6, f'top {k} per sector', 'sector top-k', lambda u, e, k=k: (line('T3', u) + (insec('T3', u) <= k), dict(N=np.array([max(1, (insec('T3', u)[t] <= k).sum()) for t in range(NT)]), buf=0.)))
for tg in (.03, .04, .06): add(7, f'list size for {tg:.0%} tracking error', 'tracking error list', lambda u, e, tg=tg: (line('T3', u), dict(N=np.array(GN)[np.nan_to_num(np.abs(np.stack([te('T3', N) for N in GN]) - tg), nan=9).argmin(0)])))
vix = lambda: (lambda v: pd.Series(v) / pd.Series(v).expanding(36).median().shift(1))(pd.Series(ST['mkt'].reindex(months).values).rolling(12).std().values).values
for n in ('T3', 'L4'):
    for k in (1, -1): add(8, f'{n}, {"more" if k > 0 else "fewer"} names when volatile', 'volatility list', lambda u, e, n=n, k=k: (line(n, u), dict(N=np.nan_to_num(100 * vix() ** k, nan=100).clip(25, 200))))
for n in ('T3', 'L4'):
    add(10, f'{n}: 70% index + 30% in 6 names', 'barbell', lambda u, e, n=n: (line(n, u), dict(N=6, active=np.full(NT, .3)))); add(10, f'{n}: 30 names, same tracking error', 'barbell', lambda u, e, n=n: (line(n, u), dict(N=30, active=np.nan_to_num(.3 * te(n, 6) / te(n, 30), nan=.5).clip(.1, 1))))
def hedge(n, h): 
    def f(u, tt): D = run(line(n, u), u, tt); return D | dict(net=D['net'] - h * (D['bench'] - rf[tt]))
    return f
for n in ('T3', 'L4'):
    for h in (.5, 1.): add(12, f'{n}, {h:.0%} of the index sold short', 'hedge', lambda u, e, n=n, h=h: cus(hedge(n, h)))
bt = np.nan_to_num(np.clip(sig('BetaFP'), 0, 3), nan=1.)
def bpost(lo, hi):
    def f(t, w, b):
        w = w / w.sum(); x = bt[t] / max((b * bt[t]).sum(), .1); B = (w * x).sum()
        if lo <= B <= hi: return w
        tg = lo if B < lo else hi; a, c = -6., 6.
        for _ in range(30): m = (a + c) / 2; v = w * np.exp(m * (x - 1)); v /= v.sum(); a, c = (m, c) if (v * x).sum() < tg else (a, m)
        return v
    return f
for n in ('T3', 'L4'): add(13, f'{n}, beta held between 0.9 and 1.0', 'beta band', lambda u, e, n=n: (line(n, u), dict(post=bpost(.9, 1.))))
hi_ = lambda s, u, q: np.nan_to_num(rank_pct(np.round(np.asarray(raw(s), float), 6), UN[u]), nan=.5) > q
for q in (.9, .8): add(15, f'drop top {1 - q:.0%} by tail beta', 'tail dependence', lambda u, e, q=q: (line('T3', u), dict(drop=hi_('BetaTailRisk', u, q))))
for w in (.05, .1): add(16, f'T3 + low downside beta {w:.0%}', 'downside beta', lambda u, e, w=w: (blend(line('T3', u), rk_(-np.asarray(raw('DownsideBeta'), float), u), w=[1 - w, w], u=u), {}))
@memo
def es(): h = np.sort(np.nan_to_num(hist(36), nan=0.), 0)[:3].mean(0); return np.clip(-h, .02, 1.)
for n in ('T3', 'L4'): add(18, f'{n}, weight / expected shortfall', 'shortfall sizing', lambda u, e, n=n: (line(n, u), dict(mult=1 / np.asarray(es(), float))))
@memo
def secv(u):
    o = np.full((NT, 12), .05); R = np.full((NT, 12), np.nan)
    for t in range(1, NT):
        j = np.where(UN[u][t] & np.isfinite(rt[t]) & np.isfinite(cap[t]) & (SEC[t] >= 0))[0]
        if len(j): a = np.bincount(SEC[t, j], cap[t, j], 12); R[t] = np.where(a > 0, np.bincount(SEC[t, j], cap[t, j] * rt[t, j], 12) / np.maximum(a, 1e-9), np.nan)
    return pd.DataFrame(R - np.nanmean(R, 1, keepdims=True)).rolling(36, min_periods=12).std().fillna(.05).values
def eqs(u, k):
    V_ = np.asarray(secv(u))
    def f(t, w, b): s = np.maximum(SEC[t], 0).astype(int); w = w / w.sum(); ws = np.bincount(s, w, 12); bs = np.bincount(s, b, 12); q = np.where(ws > 0, 1 / V_[t], 0); q /= q.sum(); tg = (1 - k) * ws + k * q; return w * (tg / np.where(ws > 0, ws, 1))[s]
    return f
for k in (.5, 1.): add(19, f'sector risk equalised {k:.0%}', 'sector risk', lambda u, e, k=k: (line('T3', u), dict(post=eqs(u, k))))
for n in ('T3', 'L4'):
    add(22, f'{n}, three monthly tranches', 'tranches', lambda u, e, n=n: cus(lambda u, tt: mixd([run(line(n, u), u, tt, off=o) for o in (0, 1, 2)]))); add(28, f'{n}, entry in three monthly steps', 'scaled entry', lambda u, e, n=n: cus(lambda u, tt: mixd([run(line(n, u), u, tt, delay=d, off=d) for d in (0, 1, 2)])))
add(25, 'half T3 quarterly, half C5 yearly', 'two-speed sleeves', lambda u, e: cus(lambda u, tt: mixd([run(line('T3', u), u, tt), run(line('C5', u), u, tt, reb=12)]))); add(25, 'half momentum quarterly, half T3 yearly', 'two-speed sleeves', lambda u, e: cus(lambda u, tt: mixd([run(part('Mom12m', u), u, tt), run(line('T3', u), u, tt, reb=12)])))
def newin(u, k):
    x = UN[u].astype(np.float32); o = np.ones(slot.shape, bool)
    for _ in range(k): x = np.nan_to_num(lagk(x, 1)); o &= x > 0
    return UN[u] & ~o
for k in (12, 24): add(29, f'skip names added in the last {k} months', 'index changes', lambda u, e, k=k: (line('T3', u), dict(drop=newin(u, k))))
add(29, 'skip the smallest 15% (deletion risk)', 'index changes', lambda u, e: (line('T3', u), dict(drop=np.nan_to_num(rank_pct(cap, UN[u]), nan=.5) < .15)))
vel = lambda u: rk_(np.round(np.asarray(line('T3', u), float) - lagk(line('T3', u), 3), 5), u)
for w, s in ((.15, 1), (.3, 1), (.15, -1)): add(31, f'T3 + {"rising" if s > 0 else "falling"} rank {w:.0%}', 'rank velocity', lambda u, e, w=w, s=s: (blend(line('T3', u), vel(u) if s > 0 else 1 - vel(u), w=[1 - w, w], u=u), {}))
dsg = lambda u: np.nanstd(np.stack([line(n, u) for n in LINES] + [part('Mom12m', u), part('BM', u), part('GP', u)]), 0)
add(32, 'drop the 20% with most disagreement', 'disagreement', lambda u, e: (line('T3', u), dict(drop=np.nan_to_num(rank_pct(np.round(dsg(u), 5), UN[u]), nan=.5) > .8))); add(32, 'smaller weight when scorers disagree', 'disagreement', lambda u, e: (line('T3', u), dict(mult=np.exp(-4 * np.nan_to_num(dsg(u), nan=.3)))))
@memo
def peers(u, k):
    f = [rank_pct(np.asarray(x, float), UN[u]) for x in (cap, raw('GP'), raw('IdioVol3F'), raw('sgr'), raw('BookLeverage'))]; y = [rank_pct(np.asarray(raw(x), float), UN[u]) for x in ('BM', 'EP', 'cfp')]; o = np.full(slot.shape, np.nan)
    for t in range(mi['1963-06'], NT):
        j = np.where(UN[u][t])[0]
        if len(j) < 50: continue
        X = np.nan_to_num(np.stack([a[t, j] for a in f], 1), nan=.5); D = ((X[:, None] - X[None]) ** 2).sum(2); np.fill_diagonal(D, 9); N_ = np.argpartition(D, k, 1)[:, :k]; z = 0
        for a in y: v = np.nan_to_num(a[t, j], nan=.5); z = z + v - v[N_].mean(1)
        o[t, j] = z
    return o
for k in (10, 20): add(34, f'T3 70% + cheap against {k} nearest peers 30%', 'similar peers', lambda u, e, k=k: (blend(line('T3', u), rank_pct(np.round(peers(u, k), 5), UN[u]), w=[.7, .3], u=u), {}))
q3 = lambda ks, u: rk_(np.nanmean(np.stack([rk_(np.round(s * np.asarray(raw(k), float), 6), u) for k, s in ks]), 0), u)
for nm, idea, ks in (('accrual quality + persistence', 38, (('AccrualQuality', -1), ('EarningsPersistence', 1), ('PctAcc', -1))), ('smooth, predictable earnings', 38, (('EarningsSmoothness', -1), ('EarningsPredictability', 1), ('VarCF', -1))), ('margin level, stability, trend', 39, (('PM', 1), ('GP', 1), ('GrGMToGrSales', 1), ('pchgm_pchsale', 1))), ('margin trend only', 39, (('GrGMToGrSales', 1), ('ChPM', 1)))): add(idea, f'T3 70% + {nm} 30%', nm, lambda u, e, ks=ks: (blend(line('T3', u), q3(ks, u), w=[.7, .3], u=u), {}))
def bayes(hl, u): I = np.stack([np.nan_to_num(ics(n)) for n in LINES]); W = np.exp(60 / hl ** .5 * pd.DataFrame(I.T).ewm(halflife=hl).mean().shift(1).fillna(0).values * 1.); W = W / W.sum(1, keepdims=True); return rank_pct(np.round(sum(W[:, i][:, None] * np.nan_to_num(line(n, u), nan=.5) for i, n in enumerate(LINES)), 6), UN[u] & np.isfinite(line('T3', u)))
for hl in (12, 36, 120): add(45, f'online weights, half-life {hl}m', 'online weights', lambda u, e, hl=hl: (bayes(hl, u), {}))
def pk_(a): peers(*a)
def bk_(a): books(*a)
if __name__ == '__main__':
    with Pool(4) as p: p.map(bk_, [(n, N) for N in GN + (6,) for n in ('T3', 'L4')], chunksize=1); p.map(pk_, [(u, k) for u in ('L5', 'SP') for k in (10, 20)], chunksize=1)
    hist(36); es(); [secv(u) for u in ('L5', 'SP')]; F = runall('t3', 16)
