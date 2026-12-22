"""1.6 Proxy v4: distil the frozen score from OSAP signals (cross-fitted), and test how conclusions change with score quality."""
from v8lib import *
import lightgbm as lgb
X = np.load(O + 'mlX.npy', mmap_mode='r'); T = T3(); tp = base8('T3p', 'SP'); A, B_ = ERAS['X2'][1], ERAS['X3'][1]
def flat(tt): t, s = np.where(sp[tt] & np.isfinite(T[tt])); return tt[t], s
def pred(fit, app):
    t, s = flat(fit); Xt = np.stack([X[a, b] for a, b in zip(t, s)]).astype(np.float32); y = T[t, s] - .5; o = {}
    be = np.linalg.solve(Xt.T @ Xt + 300 * np.eye(Xt.shape[1]), Xt.T @ y); m = lgb.train(dict(objective='regression', num_threads=2, verbose=-1, learning_rate=.05, num_leaves=16, feature_fraction=.3, bagging_fraction=.6, bagging_freq=1, min_data_in_leaf=200, seed=1), lgb.Dataset(Xt, y), 400)
    P = {k: np.full(slot.shape, np.nan, np.float32) for k in ('ridge', 'gbm')}
    for q in app: k = np.where(sp[q])[0]; z_ = np.asarray(X[q][k], np.float32); P['ridge'][q, k] = z_ @ be; P['gbm'][q, k] = m.predict(z_)
    return {k: rank_pct(v, sp) for k, v in P.items()} 
c = lambda x, tt: float(np.mean([pd.Series(x[t]).corr(pd.Series(T[t]), method='spearman') for t in tt]))
if __name__ == '__main__':
    r = [dict(proxy='6 rules (v7)', fit='none', test='X2', corr=c(tp, A)), dict(proxy='6 rules (v7)', fit='none', test='X3', corr=c(tp, B_))]; RR = ERAS['R1'][1]; P = pred(B_, np.r_[RR, A]); Q = pred(A, np.r_[RR, B_])
    for k in ('ridge', 'gbm'): r += [dict(proxy=f'distilled {k}', fit='X3', test='X2', corr=c(P[k], A)), dict(proxy=f'distilled {k}', fit='X2', test='X3', corr=c(Q[k], B_))]
    ens = lambda D: rank_pct(D['ridge'] + D['gbm'], sp); r += [dict(proxy='distilled ensemble', fit='X3', test='X2', corr=c(ens(P), A)), dict(proxy='distilled ensemble', fit='X2', test='X3', corr=c(ens(Q), B_))]
    for d in r:
        s = {'6 rules (v7)': tp}.get(d['proxy']); s = s if s is not None else ((P if d['fit'] == 'X3' else Q)[d['proxy'].split()[1]] if 'ensemble' not in d['proxy'] else ens(P if d['fit'] == 'X3' else Q)); tt = ERAS[d['test']][1]; D = run(s, 'SP', tt); m = met(D); M = ref8(d['test']); d |= dict(active=m['active'], active_frozen=M[1]['active'], active_corr=np.corrcoef(D['net'] - D['bench'], M[0]['net'] - M[0]['bench'])[0, 1])
    F = pd.DataFrame(r); F.round(4).to_csv(RD + 'proxy_v4.csv', index=False); print(F.round(3).to_string(index=False)); full = rank_pct(ens(P) + ens(Q), sp); np.save(O8 + 'T3_distilled.npy', full); C = C5c()
    for n, s in (('T3 distilled', full), ('C5 on distilled T3', blend(full, C)), ('T3 6-rule', T3()), ('C5 on 6-rule', C5())): m = met(run(s, 'SP', RR)); print('R1', n, {k: round(m[k], 3) for k in ('active', 'sharpe', 'maxdd')})
    # noise injection: frozen T3 degraded to rank corr rho, X2/X3; does the ranking T3 vs C5 vs index survive?
    out = []; rng = np.random.default_rng(1); from scipy.stats import norm
    for rho in (.35, .44, .6, .7, .85, 1.):
        for e in ('X2', 'X3'):
            tt = ERAS[e][1]; a, b_, d_ = [], [], []
            for i in range(1 if rho == 1 else 25):
                nz = rng.standard_normal(len(permno)); f = np.full(slot.shape, np.nan); 
                for t in tt: nz = .95 * nz + (1 - .95 ** 2) ** .5 * rng.standard_normal(len(permno)); k = np.isfinite(T[t]); f[t, k] = rho * norm.ppf(T[t, k].clip(.001, .999)) + (1 - rho ** 2) ** .5 * nz[slot[t, k]]
                x = rank_pct(f, sp) if rho < 1 else T; m1, m2 = met(run(x, 'SP', tt)), met(run(blend(x, C), 'SP', tt)); a.append(m1['active']); b_.append(m2['active']); d_.append(m2['sharpe'] - m1['sharpe'])
            out.append(dict(rho=rho, era=e, T3_active=np.mean(a), T3_lo=np.quantile(a, .05), T3_hi=np.quantile(a, .95), C5_active=np.mean(b_), dSharpe_C5=np.mean(d_), share_C5_better=np.mean(np.array(d_) > 0)))
    F = pd.DataFrame(out); F.round(4).to_csv(RD + 'proxy_noise.csv', index=False); print(F.round(3).to_string(index=False))
