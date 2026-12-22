"""Attacks on L4 and L1 after the holdouts. Spent windows only (R1, X2, X3, H2; H3 when run on the small cube). Diagnostics, not selection."""
from leads import *
EE = ('H3',) if 'V7_DIR' in os.environ else ('R1', 'X2', 'X3', 'H2')
def ownz(s, yrs, u, sg=None):
    v = sig(s) * (direction(s) if sg is None else sg); H = [v]
    for _ in range(yrs - 1): H.append(lagk(H[-1], 12))
    H = np.stack(H); return rk_(np.where(np.isfinite(H).sum(0) >= 3, (v - np.nanmean(H, 0)) / np.nanstd(H, 0), np.nan), u)
def sectorshuffle(x, u, sd):
    rng = np.random.default_rng(sd); o = np.array(x)
    for t in range(NT):
        k = np.where(np.isfinite(o[t]))[0]
        for s in np.unique(SEC[t, k]): j = k[SEC[t, k] == s]; o[t, j] = rng.permutation(o[t, j])
    return o
def f(a):
    n, e = a; u, tt = ERAS[e]; T = T3(u); kw = {}
    if n == 'L4 as frozen': s, kw = lead('L4', u)
    elif n == 'L1 as frozen': s, kw = lead('L1', u)
    elif n.startswith('L4 opposite'): s = blend(T, 1 - ownz('IdioVolCAPM', 5, u), w=[.7, .3], u=u)
    elif n.startswith('L4 with FF3'): s = blend(T, ownz('IdioVol3F', 5, u), w=[.7, .3], u=u)
    elif n.startswith('L4 with 3-year'): s = blend(T, ownz('IdioVolCAPM', 3, u), w=[.7, .3], u=u)
    elif n.startswith('plain level'): s = blend(T, S('IdioVolCAPM', u), w=[.7, .3], u=u)
    elif n.startswith('L4 at 15%'): s = blend(T, ownz('IdioVolCAPM', 5, u), w=[.85, .15], u=u)
    elif n.startswith('L4 at 50%'): s = blend(T, ownz('IdioVolCAPM', 5, u), w=[.5, .5], u=u)
    elif n.startswith('L4 equal'): s, _ = lead('L4', u); kw = dict(wt='ew')
    elif n.startswith('L4 delay'): s, _ = lead('L4', u); kw = dict(delay=1)
    elif n.startswith('L4 shuffled'): s = blend(T, sectorshuffle(ownz('IdioVolCAPM', 5, u), u, int(n.split()[-1])), w=[.7, .3], u=u)
    elif n.startswith('L1 T3 only'): s, kw = T, lead('L1', u)[1]
    elif n.startswith('L1 GP'): s, kw = blend(T, C5c(u), w=[.7, .3], u=u), lead('L1', u)[1]
    D = run(s, u, tt, **kw); m = met(D); kb = {k: v for k, v in kw.items() if k in ('wt', 'delay')}; b = met(run(T, u, tt, **kb)); d = D['net'] - run(T, u, tt, **kb)['net']; yr = pd.Series(d).groupby(months[tt].year).sum(); return dict(attack=n, era=e, d_sharpe=m['sharpe'] - b['sharpe'], d_active=m['active'] - b['active'], d_maxdd=m['maxdd'] - b['maxdd'], ex_best_year=(d.sum() - yr.max()) / (len(d) - 12) * 12)
if __name__ == '__main__':
    A = ['L4 as frozen', 'L4 opposite sign', 'L4 with FF3 volatility', 'L4 with 3-year history', 'plain level of volatility instead', 'L4 at 15% weight', 'L4 at 50% weight', 'L4 equal weight (vs T3 equal weight)', 'L4 delay 1 month', 'L4 shuffled 1', 'L4 shuffled 2', 'L4 shuffled 3', 'L1 as frozen', 'L1 T3 only, 40 names', 'L1 GP instead of cash profitability']
    if EE == ('H3',): A = [x for x in A]
    F = pd.DataFrame(pmap(f, [(a, e) for a in A for e in EE], 2)); F.round(4).to_csv(RD + f'redteam_{"H3" if EE == ("H3",) else "main"}.csv', index=False); print(F.pivot(index='attack', columns='era', values='d_sharpe').reindex(A)[list(EE)].round(3).join(F.pivot(index='attack', columns='era', values='ex_best_year').reindex(A)[list(EE)].round(3), rsuffix='_xby').to_string())
