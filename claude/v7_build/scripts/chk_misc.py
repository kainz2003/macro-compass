"""Confidence-noise injection for C4, regime-switch activity, proxy error of T3p vs frozen T3."""
from confirm import *
c = logit_conf('SP', mi['1996-01'], 2002); V = base_score('V5A', 'SP'); rng = np.random.default_rng(3); out = []
for e in ('R1', 'X2', 'X3'):
    tt = ERAS[e][1]; b0 = met(run(V, 'SP', tt, cap_w=.1)); a0 = met(run(V, 'SP', tt, cap_w=.1, post=size_post(c)))
    for sg in (.5, 1., 2.):
        x = [met(run(V, 'SP', tt, cap_w=.1, post=size_post(c + rng.normal(0, sg * np.nanstd(c, 1, keepdims=True).clip(1e-6), c.shape)))) for _ in range(15)]; out.append(dict(window=e, noise_sd=sg, fixed_cap10_sharpe=b0['sharpe'], C4_sharpe=a0['sharpe'], noisy_sharpe=np.mean([i['sharpe'] for i in x]), fixed_active=b0['active'], C4_active=a0['active'], noisy_active=np.mean([i['active'] for i in x])))
F = pd.DataFrame(out); F.round(4).to_csv(RD + 'chk_confidence_noise.csv', index=False); print(F.round(3).to_string(index=False))
for a, b in (('T3', 'T3p'), ('V5A', 'V5Ap')):
    x, y = base_score(a, 'SP'), base_score(b, 'SP')
    for e in ('X2', 'X3'):
        tt = ERAS[e][1]; k = np.isfinite(x[tt]) & np.isfinite(y[tt]); X_, Y_ = run(x, 'SP', tt), run(y, 'SP', tt); print('proxy error', a, e, 'rank corr', round(np.corrcoef(x[tt][k], y[tt][k])[0, 1], 3), 'overlap top20', round(((x[tt] > .8) & (y[tt] > .8)).sum() / (x[tt] > .8).sum(), 2), 'active frozen/proxy', round(met(X_)['active'], 4), round(met(Y_)['active'], 4), 'corr of active', round(np.corrcoef(X_['net'] - X_['bench'], Y_['net'] - Y_['bench'])[0, 1], 2))
w = np.where(sp, np.nan_to_num(cap), 0); w = w / np.maximum(w.sum(1, keepdims=True), 1e-9); top = pd.Series(np.sort(w, 1)[:, -10:].sum(1)); top[:mi['1996-01']] = np.nan; on = top > top.shift(1).expanding(24).quantile(.8); print('mega-cap concentration > expanding 80th pct active share', {e: round(on.values[ERAS[e][1]].mean(), 2) for e in ('R1', 'X2', 'X3')}, 'T3 score IC/BUY-SELL ok')
for e in ('X2', 'X3', 'R4', 'R1'):
    x = ewret('SP')[ERAS[e][1]]; k = np.isfinite(x); print(e, 'EW index months', k.sum(), 'cagr', round(np.prod(1 + x[k]) ** (12 / k.sum()) - 1, 4), 'sharpe', round((x[k] - rf[ERAS[e][1]][k]).mean() / x[k].std() * 12 ** .5, 3), 'dd', round((np.cumprod(1 + x[k]) / np.maximum.accumulate(np.cumprod(1 + x[k])) - 1).min(), 3))
