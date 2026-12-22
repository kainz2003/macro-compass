"""Part A: C5 diagnosis and improvement variants."""
from b2 import *
DEFK = dict(fn=('band', .05), cap_w=.1); B = {'C5': C5, 'CB30': SC['CB30']}
TEC = np.isin(SEC, [5, 9])
def zs(x):
    o = np.full(x.shape, np.nan)
    for t in range(NT):
        k = np.isfinite(x[t]) & sp[t]
        if k.sum() > 50: v = np.clip(x[t, k], *np.quantile(x[t, k], [.02, .98])); o[t, k] = (v - v.mean()) / v.std()
    return o
def wfw(xs, floor=0.):
    """walk-forward weights: trailing 60m mean IC known at t (returns to t only), floored at zero"""
    I = np.stack([bsic(x, 'SP', np.arange(mi['1990-01'], mi['2024-11'] + 1))[1] for x in xs]); a = mi['1990-01']; w = np.full((len(xs), NT), 1 / len(xs))
    for i in range(len(xs)): s = pd.Series(I[i]).rolling(60, min_periods=36).mean().shift(1); w[i, a:a + len(s)] = np.maximum(s.fillna(0), floor)
    n = w.sum(0); w = np.where(n > 0, w / np.where(n > 0, n, 1), 1 / len(xs)); a_ = sum(np.nan_to_num(x, nan=.5) * w[i][:, None] for i, x in enumerate(xs)); return rank_pct(np.round(np.where(np.isfinite(xs[0]), a_, np.nan), 6), sp)
def job2(a):
    k = a[0]
    if k == 'add': s, b, w = a[1:]; return ev(f'{b} + {w:.0%} {s}', blend(B[b](), S(s), w=[1 - w, w]), 'A third term', 'signal with IC left after C5') | dict(signal=s)
    if k == 'multi': n, L_, b, w = a[1:]; x = rank_pct(mean_rank([S(s) for s in L_], 1), sp); return ev(f'{b} + {w:.0%} {n}', blend(B[b](), x, w=[1 - w, w]), 'A third term', 'several weak signals averaged') | dict(signal=';'.join(L_))
    if k == 'mech': b, kw = a[1:]; return ev(f'{b} ' + ', '.join(f'{x}={y}' for x, y in kw.items()), B[b](), 'A selection mechanics', 'turnover vs freshness', **kw)
    if k == 'z': b = a[1]; c = S('GP') if b == 'GP' else S('CBOperProf'); s = zs(T3()) * a[2] + (1 - a[2]) * zs(np.asarray(c, float) * S('BM')); return ev(f'z-score blend {a[2]:.0%} T3 + {b}xBM', rank_pct(np.round(s, 6), sp), 'A weighting', 'z-scores keep distance information')
    if k == 'wf': return ev(f'walk-forward IC weights: {"+".join(a[1])}', wfw([dict(T3=T3, v5A=V5, C=C5c, CB=CB, iCB=iCB, iBM=iBM, NP=lambda: S('NetPayoutYield_q'))[x]() for x in a[1]]), 'A weighting', 'weights follow recent evidence')
    if k == 'tech':
        n, w = a[1:]; v = np.where(TEC, iBM(), S('BM')) if n != 'no value term in tech and health' else np.where(TEC, .5, S('BM')); p = np.where(TEC, iCB(), S('CBOperProf')) if n.startswith('adjusted both') else S('CBOperProf'); c = rank_pct(np.round(np.asarray(p, float) * v, 6), sp, SEC); return ev(f'{1 - w:.0%} T3 + {w:.0%} CBOPxBM, {n}', blend(T3(), c, w=[1 - w, w]), 'A tech handling', 'book value misses intangibles in tech and health')
    n, b, bt, kw = a[1:]; kw = dict(kw); x = kw.pop('fn', None); kw |= dict(post=band(x[1])) if x else {}; s = B[b](); s = blend(s, 1 - R_(sig('BetaFP')), w=[1 - bt, bt]) if bt else s; return ev(f'{b}{f" + {bt:.0%} low beta" if bt else ""}, {n}', s, 'A constraints + low beta', 'lower single-name and market risk', **kw)
if __name__ == '__main__':
    D = {'sector': SEC, 'size third': np.ceil(3 * rank_pct(cap, sp)), 'volatility third': np.ceil(3 * rank_pct(np.array(tvol()), sp)), 'valuation third': np.ceil(3 * S('BM', 'SP', False)), 'leverage third': np.ceil(3 * rank_pct(sig('Leverage'), sp)), 'momentum third': np.ceil(3 * rank_pct(sig('Mom12m'), sp)), 'intangibles third': np.ceil(3 * rank_pct(intang()[0], sp))}; o = []
    for e in DEV:
        tt = ERAS[e][1]; W = ref8(e, 'C5')[0]; r = run(C5(), 'SP', tt, keepw=True)['W']; bw = np.where(sp[tt], cap[tt], 0).astype(float); bw /= bw.sum(1, keepdims=True); act = (r - bw) * (np.nan_to_num(FW[tt]) - W['bench'][:, None]) * np.isfinite(FW[tt])
        for n, v in D.items():
            for q in np.unique(v[tt][sp[tt] & np.isfinite(v[tt])]): o.append(dict(era=e, split=n, group=SECT[int(q)] if n == 'sector' else {1: 'low', 2: 'mid', 3: 'high'}[int(q)], active_pa=float((act * (v[tt] == q)).sum(1).mean() * 12), weight_vs_index=float(((r - bw) * (v[tt] == q)).sum(1).mean())))
    Q = pd.DataFrame(o); Q.round(4).to_csv(RD + 'c5_residuals.csv', index=False); print(Q.pivot_table(index=['split', 'group'], columns='era', values='active_pa', sort=False).round(3).to_string())
    LD = ['NetPayoutYield_q', 'ShortInterest', 'PayoutYield_q', 'MomSeason06YrPlus', 'MomSeason11YrPlus', 'NOA', 'MomOffSeason06YrPlus', 'OperProfRDLagAT_q', 'RetNOA_q', 'ShareIss5Y', 'XFIN', 'SmileSlope']
    J = [('add', s, b, w) for s in LD for b in B for w in (.15, .3)] + [('multi', n, tuple(L_), b, w) for n, L_ in (('payout + NOA + seasonality', ['NetPayoutYield_q', 'NOA', 'MomSeason06YrPlus']), ('payout + NOA + seasonality + short interest', ['NetPayoutYield_q', 'NOA', 'MomSeason06YrPlus', 'ShortInterest'])) for b in B for w in (.15, .3)]
    J += [('mech', b, kw) for b in B for kw in (dict(q=.1), dict(q=.15), dict(q=.25), dict(q=.3), dict(buf=0.), dict(buf=.1), dict(buf=.3), dict(reb=1), dict(reb=6), dict(reb=12))] + [('z', b, w) for b in ('GP', 'CBOP') for w in (.5, .7)] + [('wf', c) for c in (('T3', 'C'), ('T3', 'CB'), ('T3', 'v5A', 'CB'), ('T3', 'iCB', 'iBM', 'NP'))]
    J += [('tech', n, w) for n in ('adjusted B/M in tech and health', 'adjusted both in tech and health', 'no value term in tech and health') for w in (.3, .5)] + [('con', n, b, bt, kw) for b in B for bt in (0., .2) for n, kw in (('sector +/-3%', dict(fn=('band', .03))), ('sector +/-5% and 7% cap', dict(fn=('band', .05), cap_w=.07)), ('7% cap', dict(cap_w=.07)))] + [('con', 'sector +/-5% and 10% cap', b, .2, DEFK) for b in B]
    F = finish(pmap(job2, J), 'B06_partA', 30); print(F[F.family == 'A selection mechanics'][['config', 'd_sharpe_R1', 'd_sharpe_X2', 'd_sharpe_X3', 'mean_dact', 'mean_dC5']].round(3).to_string(index=False)); print(F[F.family == 'A third term'].groupby('signal')[['mean_dsh', 'mean_dC5', 'mean_dact']].mean().round(3).to_string())
