"""B7-B11: regimes, interactions, targets and horizons, structure in C5's errors."""
from scan import *
from b2 import CB, SC, tvblend
from sklearn.cluster import KMeans
from itertools import combinations
from scipy.stats import norm
import lightgbm as lgb
ALL = np.concatenate([ERAS[e][1] for e in DEV]); I0 = mi['1980-01']; TOP = ['NetPayoutYield_q', 'ShortInterest', 'MomSeason06YrPlus', 'NOA', 'MomOffSeason06YrPlus', 'OperProfRDLagAT_q', 'RetNOA_q', 'ShareIss5Y', 'XFIN']
def regime(k, comps):
    Z = pd.DataFrame({c: np.asarray(ST[c].values, float) for c in ST}); Z = Z.loc[:, Z.iloc[I0:].notna().mean() > .8]; lab = np.full(NT, -1)
    P = {'T3': T3(), 'CB': CB(), 'lowbeta': rank_pct(1 - R_(sig('BetaFP')), sp)}; tt = np.arange(mi['1985-01'], mi['2024-11'] + 1); ic = {c: pd.Series(bsic(P[c], 'SP', tt)[1], index=tt) for c in comps}; W = {c: np.full(NT, 1 / len(comps)) for c in comps}
    for y in range(1996, 2025):
        a = mi[f'{y}-01']; H = Z.iloc[I0:a]; mu, sd = H.mean(), H.std(); km = KMeans(k, n_init=5, random_state=0).fit(((H - mu) / sd).fillna(0).values); ap = np.arange(a, min(a + 12, NT)); lp = km.predict(((Z.iloc[ap] - mu) / sd).fillna(0).values); lh = pd.Series(km.labels_, index=np.arange(I0, a)); lab[ap] = lp
        for t, l in zip(ap, lp):
            m = [x for x in lh.index[lh == l] if x in tt and x < a - 1]; v = np.array([max(ic[c].loc[m].mean(), 0) if len(m) > 11 else 1. for c in comps]); v = np.nan_to_num(v); v = (v + v.mean() + 1e-6); v /= v.sum()
            for c, q in zip(comps, v): W[c][t] = q
    s = sum(np.nan_to_num(P[c], nan=.5) * W[c][:, None] for c in comps); return rank_pct(np.round(np.where(np.isfinite(P['T3']), s, np.nan), 6), sp), lab
def tgt(n):
    y = FW.copy()
    if n == 'sector-relative': return yrank(FW, UN['L5'])                          # S&P membership starts in 1996, so targets use the top-500 universe
    if n == 'per unit of volatility': y = srelr(FW, UN['L5']) / np.array(tvol())
    if n == 'avoid bottom fifth': y = -(rank_pct(FW, UN['L5']) < .2).astype(float); y[~np.isfinite(FW)] = np.nan; return y
    if n == '12-month return': import cells; y = cells.fwdk(12)
    return rank_pct(y, UN['L5']) - .5
def ml(n):
    X = np.load(O + 'mlX.npy', mmap_mode='r'); y = tgt(n); m = UN['L5']; h = 13 if n == '12-month return' else 2; P = np.full(slot.shape, np.nan, np.float32)
    for y0 in range(1996, 2025, 4):
        a = mi[f'{y0}-01']; tr_ = np.arange(max(a - h - 180, mi['1970-01']), a - h, 4); A, Y_ = [], []
        for t in tr_:
            k = np.where(m[t] & np.isfinite(y[t]))[0]
            if len(k): A.append(np.asarray(X[t][k], np.float32)); Y_.append(y[t, k])
        g_ = lgb.train(dict(objective='regression', num_threads=1, verbose=-1, learning_rate=.05, num_leaves=8, feature_fraction=.2, bagging_fraction=.6, bagging_freq=1, min_data_in_leaf=400, seed=1), lgb.Dataset(np.concatenate(A), np.concatenate(Y_)), 150)
        for t in range(a, min(mi[f'{y0}-01'] + 48, NT)):
            k = np.where(sp[t])[0]
            if len(k): P[t, k] = g_.predict(np.asarray(X[t][k], np.float32))
    return rank_pct(P, sp, SEC)
def f(a):
    k = a[0]
    if k == 'reg': s, lab = regime(a[1], a[2]); return [ev(f'{a[1]} macro clusters, walk-forward mix of {"+".join(a[2])}', s, 'B7 regimes', 'styles pay in different macro states')]
    if k == 'ml': x = ml(a[1]); return [ev(f'boosted trees, target {a[1]}, {w:.0%} + C5', blend(C5(), x, w=[1 - w, w]) if w < 1 else x, 'B8/B9 ML target', 'non-linear combination') for w in (.3, 1.)]
    if k == 'err':
        n, side = a[1:]; v = {'size': rank_pct(cap, sp), 'volatility': rank_pct(np.array(tvol()), sp), 'momentum': rank_pct(sig('Mom12m'), sp), 'valuation': S('BM', 'SP', False), 'leverage': rank_pct(sig('Leverage'), sp), 'analyst dispersion': rank_pct(sig('ForecastDispersion'), sp)}[n]; c = v > 2 / 3 if side == 'high' else v < 1 / 3
        return [ev(f'C5, half the tilt for names with {side} {n}', np.where(c, .5 + .5 * (C5() - .5), C5()), 'B10 error structure', 'C5 may misjudge this group')]
    if k == 'hor':
        import cells; b, h = a[1:]; x = SC[b]() if b != 'CB' else CB(); Y = yrank(cells.fwdk(h)) if h > 1 else ctl()['Y']; o = np.full(NT, np.nan)
        for t in ALL: 
            q = np.isfinite(x[t]) & np.isfinite(Y[t])
            if q.sum() > 60: o[t] = np.corrcoef(x[t, q], Y[t, q])[0, 1]
        r = dict(family='B9 horizons', config=f'IC of {b}, {h} months', inc=float(np.nanmean(o[ALL])), t=tst(o[ALL][::h])[1]); r |= {f'inc_{e}': float(np.nanmean(o[ERAS[e][1]])) for e in DEV}; return [r]
    x = R_(np.round(np.asarray(S(a[1]), float) * S(a[2]), 6)); B = ctl(); r = dict(family='B8 interactions', config=f'{a[1]} x {a[2]}', signal=f'{a[1]};{a[2]}'); M = [np.nan_to_num(S(a[1]), nan=.5) - .5, np.nan_to_num(S(a[2]), nan=.5) - .5]; o = np.full(NT, np.nan)
    for t in ALL:                                            # product term beyond both main effects and C5
        q = np.where(np.isfinite(x[t]) & np.isfinite(B['Y'][t]))[0]
        if len(q) > 60: A = np.c_[np.ones(len(q)), B['X'][t, q], M[0][t, q], M[1][t, q]]; v = x[t, q] - .5; v = v - A @ np.linalg.lstsq(A, v, rcond=None)[0]; o[t] = np.corrcoef(v, B['Y'][t, q])[0, 1]
    for e in DEV: r[f'inc_{e}'] = tst(o[ERAS[e][1]])[0]
    r['inc'], r['t'] = tst(o[ALL]); return [r]
if __name__ == '__main__':
    ctl(); part = sys.argv[1]
    if part == 'P': J = [('reg', k, c) for k in (2, 3, 4) for c in (('T3', 'CB'), ('T3', 'CB', 'lowbeta'))] + [('ml', n) for n in ('1-month return', 'sector-relative', 'per unit of volatility', 'avoid bottom fifth', '12-month return')] + [('err', n, s) for n in ('size', 'volatility', 'momentum', 'valuation', 'leverage', 'analyst dispersion') for s in ('high', 'low')]; F = finish([y for o in pmap(f, J, 2) for y in o], 'B08_regime_ml_error', 20); print(F[['config', 'd_sharpe_R1', 'd_sharpe_X2', 'd_sharpe_X3', 'mean_dact', 'mean_dC5', 'tier']].round(3).to_string(index=False)); sys.exit()
    J = [('int', a, b) for a, b in combinations(TOP, 2)] + [('hor', b, h) for b in ('T3', 'v5-A', 'C5', 'CB') for h in (1, 3, 6, 12)]; F = pd.DataFrame([y for o in pmap(f, J, 2) for y in o]); i = F.family == 'B8 interactions'; F.loc[i, 'q'] = bh(2 * norm.sf(F.t[i].abs())); F['lead'] = i & (F.t > 1.78) & (F.q <= .1); F.round(5).to_csv(RD + 'ledger_B09_interactions_horizons.csv', index=False); print(F[i].sort_values('t', ascending=False).head(6)[['config', 'inc_R1', 'inc_X2', 'inc_X3', 't', 'q']].round(3).to_string(index=False)); print(F[~i][['config', 'inc_R1', 'inc_X2', 'inc_X3', 't']].round(3).to_string(index=False))
