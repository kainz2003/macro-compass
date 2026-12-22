"""Attacks on v7 candidates C1 and C4 (vs T3) and, with the small cube, how far H3 depends on missing last-month returns."""
from leads import *
if 'V7_DIR' in os.environ:
    u, tt = ERAS['H3']; m = UN[u][tt]; o = [dict(missing_share=float((~np.isfinite(FW[tt]))[m].mean()))]
    for p in ('drop', 'zero', 'loss'):
        for n in ('T3', 'C5', 'L4'): s = T3(u) if n == 'T3' else lead(n, u)[0]; x = met(run(s, u, tt, policy=p)); o.append(dict(policy=p, line=n, **{k: x[k] for k in ('active', 'sharpe', 'maxdd')}))
    p = pd.DataFrame(o); p.round(4).to_csv(RD + 'h3_missing_returns.csv', index=False); print(p.round(3).to_string(index=False)); sys.exit()
from b2 import job
def sc(n, u):
    if n == 'C1': return blend(T3(u), comp(S('BM', u), S('OperProf', u), u), w=[.7, .3], u=u), {}
    c = np.load(O + f'plog_{u}.npy')
    def post(t, w, b):
        j = np.where(w > 0)[0]; x = c[t, j]
        if not np.isfinite(x).any(): return w
        q = pd.Series(np.where(np.isfinite(x), x, np.nanmedian(x))).rank(pct=True).values; o = w.copy(); o[j] *= np.clip(np.exp(1.39 * (2 * q - 1)), .5, 2); return o / o.sum()
    return V5(u), dict(cap_w=.1, post=post)
def f(a):
    n, e = a; u, tt = ERAS[e]; s, kw = sc(n, u); T = T3(u); o = []
    for k, x in (('base', {}), ('10 bp', dict(bp=10.)), ('delay 1 month', dict(delay=1)), ('without 50 largest', dict(drop=rk <= 50)), ('equal weight', dict(wt='ew'))):
        A, B = run(s, u, tt, **(kw | x)), run(T, u, tt, **x); a_, b_ = met(A), met(B); o.append(dict(line=n, era=e, attack=k, d_active=a_['active'] - b_['active'], d_sharpe=a_['sharpe'] - b_['sharpe'], d_maxdd=a_['maxdd'] - b_['maxdd']))
        if k == 'base': d = A['net'] - B['net']; yr = pd.Series(d).groupby(months[tt].year).sum(); o.append(dict(line=n, era=e, attack='without best year', d_active=(d.sum() - yr.max()) / (len(d) - 12) * 12))
    return o
if __name__ == '__main__':
    F = pd.DataFrame([y for x in pmap(f, [(n, e) for n in ('C1', 'C4') for e in ('R1', 'X2', 'X3', 'R2', 'R3')], 3) for y in x]); F.round(4).to_csv(RD + 'c1_c4_attacks.csv', index=False)
    for v in ('d_sharpe', 'd_active', 'd_maxdd'): print(v); print(F.pivot_table(index=['line', 'attack'], columns='era', values=v, sort=False).round(3).to_string())
