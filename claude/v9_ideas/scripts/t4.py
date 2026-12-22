"""Batch 4: combinations around the settings that beat L4 (all written after seeing batches 1-3; discovery only). Hedges carry 0.2%/yr of extra cost."""
from v9lib import *; import t3, v9lib; from t3 import es, cus, bpost, bt, hist; from t1 import mo, V, Q, G_; v9lib.JOBS.clear()
def hed(sc, h, kw, beta=False):
    def f(u, tt):
        D = run(sc(u), u, tt, **(kw(u) if callable(kw) else kw)); hh = h if np.isscalar(h) else h[tt]; return D | dict(net=D['net'] - hh * (D['bench'] - rf[tt]) - hh * .002 / 12)
    return f
L4_ = lambda u: line('L4', u); T3_ = lambda u: line('T3', u); C5_ = lambda u: line('C5', u); ES = lambda u: dict(mult=1 / np.asarray(es(), float)); A8 = lambda u: blend(line('L4', u), mo(V + Q + G_, u), w=[.8, .2], u=u); AB = lambda u: blend(T3_(u), L4_(u), C5_(u), u=u)
for nm, sc in (('T3', T3_), ('L4', L4_), ('C5', C5_), ('blend', AB)):
    for h in (.25, .5, .75): add(12, f'{nm}, {h:.0%} short index, 0.2% cost', 'hedge', lambda u, e, sc=sc, h=h: cus(hed(sc, h, {})))
tr_ = lambda: (lambda c: c < pd.Series(c).rolling(10).mean().values)(np.nancumprod(1 + np.nan_to_num(ST['mkt'].reindex(months).values)))
add('combo', 'L4 monthly look, 50% short', 'hedge', lambda u, e: cus(hed(L4_, .5, dict(reb=1)))); add('combo', 'L4 / shortfall, 50% short', 'hedge', lambda u, e: cus(hed(L4_, .5, ES)))
add('combo', 'L4 monthly look / shortfall', 'combo', lambda u, e: (L4_(u), dict(reb=1) | ES(u))); add('combo', 'L4 + own-history all8, monthly look', 'combo', lambda u, e: (A8(u), dict(reb=1))); add('combo', 'L4 + own-history all8 / shortfall', 'combo', lambda u, e: (A8(u), ES(u))); add('combo', 'blend of three, monthly look', 'combo', lambda u, e: (AB(u), dict(reb=1)))
for c in (.05, .1): add('combo', f'L4, {c:.0%} cap per name', 'combo', lambda u, e, c=c: (L4_(u), dict(cap_w=c)))
add('combo', 'L4 monthly look, 10% cap', 'combo', lambda u, e: (L4_(u), dict(reb=1, cap_w=.1))); add('combo', 'L4 / shortfall, 10% cap', 'combo', lambda u, e: (L4_(u), ES(u) | dict(cap_w=.1)))
for N in (30, 50): add('combo', f'L4, {N} names, 50% short', 'hedge', lambda u, e, N=N: cus(hed(L4_, .5, dict(N=N, cap_w=.1))))
for nm, sc in (('T3', T3_), ('L4', L4_)):      # long-only plain list sizes, needed for the best-rule-per-criterion table
    for N in (10, 20, 30, 50): add('N', f'{nm}, {N} names', 'fixed N', lambda u, e, sc=sc, N=N: (sc(u), dict(N=N)))
if __name__ == '__main__': es(); F = runall('t4', 22)
