"""Tier 1 ideas 1-4, 11, 17, 36, 40, 41, 43."""
from v9lib import *
for n in LINES:
    for u in ('L5', 'SP'): line(n, u)
    ics(n); books(n)
# 1 score threshold, 2 dispersion-scaled list
def nz(n, u, z): x = np.asarray(comp_raw(n, u), float); m, s = xs(x, u, np.nanmean), xs(x, u); mu, sd = past(m, 'mean'), past(s, 'mean'); return np.array([np.clip(np.nansum(np.where(UN[u][t], x[t], np.nan) >= mu[t] + z * sd[t]), 10, 250) if np.isfinite(sd[t]) else 100 for t in range(NT)])
for n in LINES:
    for z in (.5, .8, 1.1, 1.5): add(1, f'{n}, names above z {z}', 'score threshold', lambda u, e, n=n, z=z: (line(n, u), dict(N=nz(n, u, z))))
r12 = np.nansum([np.nan_to_num(lagk(rt, k)) for k in range(12)], 0)
def disp(kind, n, u): d = trail(xs(rt if kind == 'return' else np.asarray(comp_raw(n, u), float), u), 12 if kind == 'return' else 1, 1) ; d = pd.Series(d).shift(-1).values; return d / past(d, 'median')      # d at t uses months up to t
for n in ('T3', 'L4'):
    for kind in ('return', 'score'):
        for k in (1, 2, -1): add(2, f'{n}, list {"shrinks" if k > 0 else "grows"} with {kind} dispersion ^{abs(k)}', 'dispersion', lambda u, e, n=n, kind=kind, k=k: (line(n, u), dict(N=np.nan_to_num(100 * (1 / disp(kind, n, u)) ** (k * (1 if kind == 'return' else 3)), nan=100).clip(25, 200))))
# 3 marginal alpha: list size that maximised shrunk past alpha minus risk
GN = (20, 30, 50, 75, 100, 150); BK = {n: np.stack([books(n, N) for N in GN]) for n in LINES}
def nopt(n, lam): a = np.stack([trail(b, 120, 36) for b in BK[n]]) * 12 * .5; v = np.stack([trail(b, 120, 36, 'var') for b in BK[n]]) * 12; o = a - lam / 2 * v; return np.where(np.isfinite(o[0]), np.array(GN)[np.nan_to_num(o).argmax(0)], 100)
for n in LINES:
    for lam in (1, 4, 10): add(3, f'{n}, alpha minus risk, penalty {lam}', 'marginal alpha', lambda u, e, n=n, lam=lam: (line(n, u), dict(N=nopt(n, lam))))
# 4 core and satellite, 11 constant active risk
def sat(n): i = ics(n) if n in LINES else np.mean([ics(k) for k in LINES], 0); a, b = trail(i, 36), pd.Series(i).expanding(36).mean().shift(1).values; return np.nan_to_num(.2 * (.5 * a + .5 * b) / np.maximum(b, 1e-3), nan=.2).clip(0, .4)[:, None] if False else np.nan_to_num(.2 * (.5 * a + .5 * b) / np.maximum(b, 1e-3), nan=.2).clip(0, .4)
allb = lambda u: blend(*[line(k, u) for k in LINES], u=u)
for n in LINES + ('blend',):
    for N in (20, 50): add(4, f'index + 0-40% in {N} names of {n}, by recent skill', 'core-satellite', lambda u, e, n=n, N=N: (line(n, u) if n in LINES else allb(u), dict(N=N, active=sat(n))))
for n in LINES:
    for tg in (.02, .03, .045): add(11, f'{n}, tracking error held at {tg:.1%}', 'constant active risk', lambda u, e, n=n, tg=tg: (line(n, u), dict(active=np.nan_to_num(tg / (trail(books(n), 36, 12, 'std') * 12 ** .5), nan=.6).clip(.1, 1))))
# 17 score per unit of idiosyncratic volatility
iv = np.where(sig('IdioVol3F') > 0, sig('IdioVol3F'), np.nan)
for n in LINES:
    for p in (.5, 1): add(17, f'{n} / volatility^{p}', 'score/vol', lambda u, e, n=n, p=p: (rank_pct(np.round((line(n, u) - .5) / np.where(np.isfinite(iv), iv, np.nanmedian(iv)) ** p, 5), UN[u]), {}), True)
# 36 own-history normalisation
V, Q, G_ = ('BM', 'EP', 'SP', 'cfp'), ('GP', 'CBOperProf'), ('AssetGrowth', 'std_turn'); mo = lambda k, u: rk_(np.mean([own(x, u) for x in k], 0), u); CP = dict(valuation=V, profitability=Q, all8=V + Q + G_)
for x in V + Q + G_: add(36, f'T3 70% + own-history {x} 30%', x, lambda u, e, x=x: (blend(line('T3', u), own(x, u), w=[.7, .3], u=u), {}), True)
for k, x in CP.items():
    add(36, f'T3 70% + own-history {k} 30%', k, lambda u, e, x=x: (blend(line('T3', u), mo(x, u), w=[.7, .3], u=u), {}), True); add(36, f'T3 50% + own-history {k} 50%', k, lambda u, e, x=x: (blend(line('T3', u), mo(x, u), w=[.5, .5], u=u), {}), True); add(36, f'L4 80% + own-history {k} 20%', k, lambda u, e, x=x: (blend(line('L4', u), mo(x, u), w=[.8, .2], u=u), {}), True); add(36, f'T3 70% + own-history {k} and volatility 30%', k, lambda u, e, x=x: (blend(line('T3', u), mo(x + ('IdioVolCAPM',), u), w=[.7, .3], u=u), {}), True)
# 40 expectations gap: growth implied by price (value-driver formula on equity) minus growth delivered or sustainable
ep, cf, bm, po, sg = (np.asarray(raw(k), float) for k in ('EP', 'cfp', 'BMdec', 'PayoutYield', 'sgr')); sg3 = np.nanmean(np.stack([sg, lagk(sg, 12), lagk(sg, 24)]), 0); sus = np.clip((ep - np.nan_to_num(po)) / np.where(bm > .02, bm, np.nan), -.3, .6); imp = lambda r, y: np.clip((r - y) / np.maximum(1 - bm, .1), -.3, .3)
def gap(r, y, b): i = imp(r, ep if y == 'earnings' else .5 * cf); return -(i - (sus if b == 'sustainable' else np.clip(sg3, -.3, .6) if b == 'trailing' else np.fmin(sus, np.clip(sg3, -.3, .6))))
for r in (.08, .1):
    for y in ('earnings', 'half cash flow'):
        for b in ('sustainable', 'trailing'): add(40, f'T3 70% + gap 30%: r {r}, {y}, vs {b}', 'expectations gap', lambda u, e, r=r, y=y, b=b: (blend(line('T3', u), rk_(np.round(gap(r, y, b), 5), u), w=[.7, .3], u=u), {}), True)
for w in (.3, .5): add(40, f'T3 {1 - w:.0%} + gap {w:.0%} vs the lower of both', 'expectations gap', lambda u, e, w=w: (blend(line('T3', u), rk_(np.round(gap(.08, 'earnings', 'both'), 5), u), w=[1 - w, w], u=u), {}), True)
# 41 life-cycle stage from cash-flow signs
xf = np.asarray(raw('XFIN'), float); oa = cf / np.where(raw('AM') > 0, raw('AM'), np.nan); ST_ = np.where(~np.isfinite(oa) | ~np.isfinite(xf), 3, np.where(oa <= 0, 0, np.where(xf > 0, np.where(oa + xf > 0, 1, 3), np.where(oa + xf > 0, 2, 3)))); CPN = ('GP', 'BM', 'NetPayoutYield', 'Mom12m', 'roaq', 'PctAcc')
def preset(u): q = .5 * part('GP', u) + .5 * part('roaq', u); v = .5 * part('NetPayoutYield', u) + .5 * part('BM', u); t3 = line('T3', u); return np.where(ST_ == 1, q, np.where(ST_ == 2, v, t3))
@memo
def stage_wf(u):
    o = np.full(slot.shape, np.nan); I = np.full((4, len(CPN), NT), np.nan); P = np.stack([part(c, u) for c in CPN])
    for t in range(mi['1963-07'], NT):
        for s in (1, 2): 
            m = UN[u][t] & (ST_[t] == s) & np.isfinite(FW[t])
            if m.sum() > 40: f = pd.Series(FW[t, m]).rank().values; I[s, :, t] = [pd.Series(P[c, t, m]).fillna(.5).corr(pd.Series(f)) for c in range(len(CPN))]
    for s in (1, 2): W = np.stack([trail(I[s, c], 120, 36) for c in range(len(CPN))]); W = np.maximum(.5 * W + .5 * W.mean(0), 0); W = np.where(np.isfinite(W).all(0) & (W.sum(0) > 0), W / np.maximum(W.sum(0), 1e-9), 1 / len(CPN)); o = np.where(ST_ == s, np.einsum('ct,ctj->tj', W, np.nan_to_num(P, nan=.5)), o)
    return np.where(np.isfinite(o), o, line('T3', u))
def within(x, u): return rank_pct(np.round(x, 6), UN[u], ST_.astype(np.int8))
for w in (.3, .5):
    add(41, f'stage weights fixed in advance {w:.0%}', 'life cycle', lambda u, e, w=w: (blend(line('T3', u), rk_(preset(u), u), w=[1 - w, w], u=u), {}), True); add(41, f'stage weights walk-forward {w:.0%}', 'life cycle', lambda u, e, w=w: (blend(line('T3', u), rk_(np.asarray(stage_wf(u), float), u), w=[1 - w, w], u=u), {}), True)
add(41, 'drop start-up and decline stages', 'life cycle', lambda u, e: (line('T3', u), dict(drop=(ST_ == 0) | (ST_ == 3)))); add(41, 'mature stage +0.1', 'life cycle', lambda u, e: (rank_pct(np.round(line('T3', u) + .1 * (ST_ == 2), 6), UN[u]), {}))
for n in ('T3', 'C5'): add(41, f'{n} ranked inside stage', 'life cycle', lambda u, e, n=n: (within(line(n, u), u), {}))
# 43 model of models
def pick(k, pen):
    I = np.stack([trail(ics(n), k, 24) for n in LINES]); c, o = 0, []
    for t in range(NT):
        if np.isfinite(I[:, t]).all():
            b = I[:, t].argmax(); c = b if I[b, t] - I[c, t] > pen else c
        o.append(c)
    return np.array(o)
for k in (36, 60):
    for pen in (0, .005, .01): add(43, f'best of three by {k}m skill, switch if gap > {pen}', 'model choice', lambda u, e, k=k, pen=pen: (np.stack([line(n, u) for n in LINES])[pick(k, pen), np.arange(NT)], {}))
add(43, 'equal blend of T3, L4, C5', 'model choice', lambda u, e: (allb(u), {}))
if __name__ == '__main__':
    import v9lib
    for u in ('L5', 'SP'):
        for c in CPN: part(c, u)
        stage_wf(u); [own(x, u) for x in V + Q + G_ + ('IdioVolCAPM',)]; [comp_raw(n, u) for n in LINES]
    F = runall('t1', 20)
