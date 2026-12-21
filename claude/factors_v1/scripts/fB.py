"""factors_v1 Part B: frozen 336-config grid, walk-forward, CSCV/PBO, DSR, noise benchmark, plateau, sensitivity; sealed opened once for 3 candidates."""
import pickle, math, itertools, numpy as np, pandas as pd
from scipy import stats
D = '/tmp/claude-0/s/649389484484/scratchpad/fac/data'; Z = pickle.load(open(f'{D}/partA_series.pkl', 'rb'))
FAC = ['size', 'value', 'mom', 'quality', 'lowvol', 'divyld']; MI = FAC.index('mom'); DEF = [FAC.index(x) for x in ['quality', 'lowvol', 'divyld']]
R = pd.concat([Z['LOn'][f] for f in FAC], axis=1, keys=FAC).dropna(); R = R[R.index >= pd.Period('1963-07', 'M')]
idx = R.index; rf = Z['RF'].reindex(idx).values; mkt = Z['MKT'].reindex(idx).values
ew, nf = Z['ew'], Z['nf']; dc = [c for c in ew.columns if c.startswith(('Lo 10', 'Dec', 'Hi 10'))]
ewm = ((ew[dc] * nf[dc].shift(0)).sum(axis=1) / nf[dc].sum(axis=1)).reindex(idx).values
FR = Z['FR']; curve = (FR['GS10'] - FR['TB3MS']).reindex(idx).values; cred = (FR['BAA'] - FR['GS10']).reindex(idx).values
DEND = int(np.searchsorted(idx, pd.Period('2015-12', 'M'), side='right')); START = int(np.searchsorted(idx, pd.Period('1966-08', 'M')))
def base_weights(Rv):
    T = len(Rv); W = {'EW': np.full((T, 6), 1 / 6)}; iv = np.full((T, 6), np.nan); rp = np.full((T, 6), np.nan)
    for t in range(36, T):
        X = Rv[t - 36:t]; s = X.std(0, ddof=1); w = 1 / s; iv[t] = w / w.sum(); C = np.cov(X.T); w = np.full(6, 1 / 6)
        for _ in range(50):
            m = C @ w; w = w * (1 / 6 / (w * m / (w @ m))) ** 0.5; w /= w.sum()
        rp[t] = w
    W['IV36'], W['RP36'] = iv, rp; return W   # weights at row t use data up to t-1 -> applied to returns at t
def signals(mk):
    T = len(mk); c6 = np.full(T, False); tr = np.full(T, False); v6 = np.full(T, np.nan)
    for t in range(6, T): v6[t] = np.var(mk[t - 6:t])
    medv = pd.Series(v6).expanding().median().shift(1).values
    for t in range(6, T): c6[t] = (np.prod(1 + mk[t - 6:t]) - 1 < 0) and (v6[t] > medv[t])
    idxv = np.cumprod(1 + mk)
    for t in range(10, T): tr[t] = idxv[t - 1] < idxv[t - 10:t].mean()
    return c6, tr
MAC = [('none', None)] + [(f'curve<{x}', ('c', x)) for x in [0, 0.5, 1.0]] + [(f'cred>{x}', ('k', x)) for x in [2.0, 2.5, 3.0]]
GRID = list(itertools.product(['EW', 'IV36', 'RP36'], ['off', 'on'], ['off', 'vt3', 'vt6', 'vt12'], ['off', 'on'], [m[0] for m in MAC]))
def run(cfg, Rv, W, c6, tr):
    wsch, crash, vt, trend, mac = cfg; w = W[wsch].copy(); T = len(Rv)
    if crash == 'on':
        m = c6; w[m, MI] = 0; w[m] = w[m] / w[m].sum(1, keepdims=True)
    md = dict(MAC)[mac]
    if md:
        st = np.r_[False, (curve[:-1] < md[1]) if md[0] == 'c' else (cred[:-1] > md[1])]; w[st] = 0; w[np.ix_(st, DEF)] = 1 / 3
    pre = np.nansum(w * Rv, 1); e = np.ones(T)
    if vt != 'off':
        k = int(vt[2:]); s = pd.Series(pre).rolling(k).std().shift(1).values * math.sqrt(12); e = np.minimum(1, 0.10 / s)
    if trend == 'on': e = np.where(tr, 0, e)
    e = np.nan_to_num(e, nan=1.0); we = w * e[:, None]
    cost = 0.001 * np.abs(np.diff(np.c_[we, 1 - e], axis=0, prepend=np.c_[we, 1 - e][:1])).sum(1)
    r = e * pre + (1 - e) * rf - cost; r[np.isnan(w).any(1)] = np.nan; return r
def met(r, rfv):
    r = pd.Series(r).dropna(); x = r - pd.Series(rfv)[r.index]
    sh = x.mean() / x.std() * math.sqrt(12); w = (1 + r).cumprod(); dd = (w / w.cummax() - 1).min(); cagr = w.iloc[-1] ** (12 / len(r)) - 1
    return sh, cagr / abs(dd) if dd < 0 else np.nan, cagr, dd
def search(Rv, W, c6, tr, a, b):
    out = np.full((len(GRID), 2), np.nan); RET = np.full((len(GRID), b - a), np.nan)
    for i, cfg in enumerate(GRID):
        try:
            r = run(cfg, Rv, W, c6, tr)[a:b]; RET[i] = r; m = met(r, rf[a:b]); out[i] = m[:2]
        except Exception: pass
    return out, RET
Rv = R.values; W = base_weights(Rv); c6, tr = signals(mkt)
M, RET = search(Rv, W, c6, tr, START, DEND)
log = pd.DataFrame(GRID, columns=['weights', 'crash', 'voltarget', 'trend', 'macro'])
full = [met(RET[i], rf[START:DEND]) if np.isfinite(M[i, 0]) else (np.nan,) * 4 for i in range(len(GRID))]
log[['sharpe', 'calmar', 'cagr', 'maxdd']] = full; log['status'] = np.where(np.isfinite(log.sharpe), 'ok', 'failed'); log.insert(0, 'config_id', [f'B{i:03d}' for i in range(len(GRID))])
blend = RET[GRID.index(('EW', 'off', 'off', 'off', 'none'))]
bench = dict(EW_market=met(ewm[START:DEND], rf[START:DEND]), EW_blend=met(blend, rf[START:DEND]), VW_market=met(mkt[START:DEND], rf[START:DEND]))
singles = {f: met(Rv[START:DEND, j], rf[START:DEND]) for j, f in enumerate(FAC)}; bestsingle = max(singles, key=lambda k: singles[k][0]); bench['best_single_' + bestsingle] = singles[bestsingle]
iS, iC = int(np.nanargmax(log.sharpe)), int(np.nanargmax(log.calmar))
# walk-forward
yrs = sorted(set(p.year for p in idx[START:DEND])); wf = []
for y in yrs:
    if y < 1974: continue
    a = START; b = int(np.searchsorted(idx, pd.Period(f'{y}-01', 'M'))); e_ = int(np.searchsorted(idx, pd.Period(f'{y}-12', 'M'), side='right'))
    sh = [met(RET[i][:b - START], rf[a:b])[0] if np.isfinite(M[i, 0]) else -9 for i in range(len(GRID))]; j = int(np.nanargmax(sh))
    wf.append(pd.Series(run(GRID[j], Rv, W, c6, tr)[b:e_], index=idx[b:e_]))
wf = pd.concat(wf); wfb = pd.Series(blend, index=idx[START:DEND]).reindex(wf.index)
def bsd(r1, r2, rfv, n=2000, blk=12, seed=1):
    rng = np.random.default_rng(seed); r1, r2, rfv = np.asarray(r1), np.asarray(r2), np.asarray(rfv); T = len(r1)
    f = lambda a, b, c: (met(a, c)[0] - met(b, c)[0], met(a, c)[1] - met(b, c)[1]); d0 = f(r1, r2, rfv); bs = []
    for _ in range(n):
        ix = np.concatenate([np.arange(s, s + blk) % T for s in rng.integers(0, T, T // blk + 1)])[:T]; bs.append(f(r1[ix], r2[ix], rfv[ix]))
    bs = np.array(bs); p = [2 * min((bs[:, k] <= 0).mean(), (bs[:, k] >= 0).mean()) for k in range(2)]
    return dict(dSharpe=d0[0], dS_lo=np.percentile(bs[:, 0], 2.5), dS_hi=np.percentile(bs[:, 0], 97.5), p_dS=max(p[0], 1 / n), dCalmar=d0[1], dC_lo=np.nanpercentile(bs[:, 1], 2.5), dC_hi=np.nanpercentile(bs[:, 1], 97.5), p_dC=max(p[1], 1 / n))
WF = bsd(wf.values, wfb.values, pd.Series(rf, index=idx).reindex(wf.index).values); WF.update(dict(wf_sharpe=met(wf.values, pd.Series(rf, index=idx).reindex(wf.index).values)[0], blend_sharpe=met(wfb.values, pd.Series(rf, index=idx).reindex(wf.index).values)[0]))
# CSCV / PBO
ok = np.isfinite(M[:, 0]); Rm = RET[ok]; T = Rm.shape[1]; blocks = np.array_split(np.arange(T), 16); rng = np.random.default_rng(3); lg = []
for _ in range(1000):
    isb = rng.choice(16, 8, replace=False); I = np.concatenate([blocks[k] for k in isb]); O = np.concatenate([blocks[k] for k in range(16) if k not in isb])
    shI = np.array([met(Rm[i, I], rf[START:DEND][I])[0] for i in range(len(Rm))]); shO = np.array([met(Rm[i, O], rf[START:DEND][O])[0] for i in range(len(Rm))])
    rk = stats.rankdata(shO)[np.argmax(shI)] / (len(Rm) + 1); lg.append(math.log(rk / (1 - rk)))
PBO = float(np.mean(np.array(lg) <= 0))
def dsr(r, rfv, N, var_sr):
    x = pd.Series(r - rfv).dropna(); sr = x.mean() / x.std(); n = len(x); g = 0.5772
    sr0 = math.sqrt(var_sr) * ((1 - g) * stats.norm.ppf(1 - 1 / N) + g * stats.norm.ppf(1 - 1 / (N * math.e)))
    sk, ku = stats.skew(x), stats.kurtosis(x, fisher=False); return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)))
msr = (log.sharpe / math.sqrt(12)).values; vsr = np.nanvar(msr)
DSR = {k: dsr(RET[i], rf[START:DEND], 336, vsr) for k, i in [('bestSharpe', iS), ('bestCalmar', iC)]}
# noise benchmark: 200 shuffles, same search
nb = []; rng = np.random.default_rng(11)
for s in range(200):
    p = rng.permutation(len(Rv)); Rs = Rv[p]; Ws = base_weights(Rs); Ms, _ = search(Rs, Ws, c6, tr, START, DEND); nb.append(np.nanmax(Ms[:, 0]))
noise_pct = float((np.array(nb) < log.sharpe.iloc[iS]).mean())
# plateau + sensitivity
def neigh(i):
    c = GRID[i]; return [j for j, g in enumerate(GRID) if sum(a != b for a, b in zip(c, g)) == 1]
def excl(r, periods):
    s = pd.Series(r, index=idx[START:DEND]); m = np.ones(len(s), bool)
    for a, b in periods: m &= ~((s.index >= pd.Period(a, 'M')) & (s.index <= pd.Period(b, 'M')))
    return met(s[m].values, rf[START:DEND][m])
SL = []
for name, i in [('bestSharpe', iS), ('bestCalmar', iC), ('EWblend', GRID.index(('EW', 'off', 'off', 'off', 'none')))]:
    nbh = neigh(i); SL.append(dict(candidate=name, config=log.config_id[i], spec='/'.join(GRID[i]), d_sharpe=log.sharpe[i], d_calmar=log.calmar[i], d_cagr=log.cagr[i], d_maxdd=log.maxdd[i],
              neigh_med_sharpe=float(np.nanmedian(log.sharpe.values[nbh])), plateau_ok=bool(abs(np.nanmedian(log.sharpe.values[nbh]) - log.sharpe[i]) <= 0.10),
              sharpe_ex_2000_02_2008_09=excl(RET[i], [('2000-01', '2002-12'), ('2008-01', '2009-12')])[0], dsr=DSR.get(name, np.nan), noise_pct=noise_pct if name == 'bestSharpe' else np.nan))
SL = pd.DataFrame(SL)
# ---- SEALED (opened once) ----
END = len(idx); rS = {n: run(GRID[i], Rv, W, c6, tr)[DEND:END] for n, i in [('bestSharpe', iS), ('bestCalmar', iC), ('EWblend', GRID.index(('EW', 'off', 'off', 'off', 'none')))]}
rfs = rf[DEND:END]; SEAL = []
for n in ['bestSharpe', 'bestCalmar', 'EWblend']:
    m = met(rS[n], rfs); d = bsd(rS[n], rS['EWblend'], rfs) if n != 'EWblend' else {}
    ix20 = np.array([p.year != 2020 for p in idx[DEND:END]]); m20 = met(rS[n][ix20], rfs[ix20])
    SEAL.append(dict(candidate=n, s_sharpe=m[0], s_calmar=m[1], s_cagr=m[2], s_maxdd=m[3], s_sharpe_ex2020=m20[0], **d))
SEAL = pd.DataFrame(SEAL); bm_s = dict(EW_market=met(ewm[DEND:END], rfs), VW_market=met(mkt[DEND:END], rfs), best_single=met(Rv[DEND:END, FAC.index(bestsingle)], rfs))
NT = 376
for r in SEAL.itertuples():
    pass
log.to_csv(f'{D}/partB_configs.csv', index=False); SL.to_csv(f'{D}/partB_shortlist.csv', index=False); SEAL.to_csv(f'{D}/partB_sealed.csv', index=False)
pickle.dump(dict(bench=bench, bench_sealed=bm_s, WF=WF, PBO=PBO, DSR=DSR, noise=nb, noise_pct=noise_pct, bestsingle=bestsingle, sealed_months=f'{idx[DEND]}..{idx[-1]}'), open(f'{D}/partB_meta.pkl', 'wb'))
pd.set_option('display.width', 250)
print(SL.round(3).to_string(index=False)); print(SEAL.round(3).to_string(index=False))
print({k: tuple(round(x, 3) for x in v) for k, v in bench.items()}); print({k: tuple(round(x, 3) for x in v) for k, v in bm_s.items()})
print({k: round(v, 3) for k, v in WF.items()}, 'PBO', round(PBO, 3), 'DSR', {k: round(v, 3) for k, v in DSR.items()}, 'noise best-Sharpe p50/p95', np.round(np.percentile(nb, [50, 95]), 3), 'failed', int((log.status == 'failed').sum()))
