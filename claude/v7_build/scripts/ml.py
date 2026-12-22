"""ML family: ridge, elastic net, gradient boosting, random forest on all EDGAR/price-computable OSAP signals (cross-sectional ranks, top-1500 + S&P).
Walk-forward: refit every 2 years on all months <= first prediction month - horizon - 2 (purge + embargo). Targets sector-relative."""
from cells import *
import lightgbm as lgb, sys, time
from sklearn.linear_model import ElasticNet
from x1 import use, sgn, IB, ev, B
cov = pd.read_csv(RD + 'signal_coverage.csv').set_index('signal'); FE = [s for s in use if IB(s) and cov.c8095[s] >= .5]
def frank(x):
    o = np.full(x.shape, 0, np.float32)
    for t in range(NT):
        k = np.where(np.isfinite(x[t]) & g[t])[0]
        if len(k) > 50: a = x[t, k].argsort(kind='stable').argsort().astype(np.float32); o[t, k] = a / (len(k) - 1) - .5
    return o
p = O + 'mlX.npy'
if not os.path.exists(p):
    X = np.lib.format.open_memmap(p, mode='w+', dtype=np.float16, shape=(NT, NS, len(FE)))
    for j, s in enumerate(FE): X[:, :, j] = frank(sig(s))
    X.flush(); json.dump(FE, open(O + 'mlX.json', 'w'))
X = np.load(p, mmap_mode='r'); FE = json.load(open(O + 'mlX.json'))
def demean(y):
    o = np.full(y.shape, np.nan, np.float32)
    for t in range(NT):
        k = np.isfinite(y[t]) & g[t]; s = SEC[t][k].astype(int)
        if k.sum() > 100: v = np.clip(y[t, k], *np.quantile(y[t, k], [.01, .99])); n = np.bincount(s, minlength=12); m = np.bincount(s, v, 12) / np.maximum(n, 1); o[t, k] = v - m[s]
    return o
def targets():
    q = O + 'mlY.pkl'
    if os.path.exists(q): return pickle.load(open(q, 'rb'))
    T = {}; vol = np.array(tvol())
    for h in (1, 3, 6, 12): T[f'h{h}'] = (demean(fwdk(h) if h > 1 else np.where(np.isfinite(fw), fw, np.nan)), h)
    f3 = fwdk(3); T['h3 vol-adj'] = (demean(f3 / np.where(vol > 0, vol, np.nan)), 3); f6 = fwdk(6); T['h6 avoid -15%'] = (demean(-np.where(np.isfinite(f6), (f6 < -.15) * 1., np.nan)), 6)
    pickle.dump(T, open(q, 'wb')); return T
def fitpred(model, y, h, years, step=2, shuffle=False, n=220000, seed=0, imp=None):
    rng = np.random.default_rng(seed); P = np.full(slot.shape, np.nan, np.float32); start = mi['1970-01']
    for y0 in range(years[0], years[1] + 1, step):
        a = mi[f'{y0}-01']; end = a - h - 2; T_, S_ = np.where(np.isfinite(y[start:end + 1])); T_ = T_ + start; k = rng.choice(len(T_), min(n, len(T_)), replace=False); o = np.argsort(T_[k]); T2, S2 = T_[k][o], S_[k][o]
        Xt = np.asarray(X[start:end + 1][T2 - start, S2] if False else np.stack([X[t][S2[T2 == t]] for t in np.unique(T2)]) if False else np.concatenate([X[t][S2[T2 == t]] for t in np.unique(T2)]), np.float32); yt = y[T2, S2].astype(np.float32); sd = yt.std(); yt = yt / sd
        if shuffle: yt = rng.permutation(yt)
        if model == 'ridge': A = Xt.T @ Xt + 3000 * np.eye(Xt.shape[1]); be = np.linalg.solve(A, Xt.T @ yt); f = lambda z: z @ be; im = np.abs(be)
        elif model == 'enet': m = ElasticNet(alpha=.0015, l1_ratio=.5, fit_intercept=False, max_iter=300, precompute=True).fit(Xt, yt); f = m.predict; im = np.abs(m.coef_)
        else:
            pr = dict(objective='regression', num_threads=4, verbose=-1, seed=1, max_bin=63, feature_fraction=.3, bagging_fraction=.5, bagging_freq=1, min_data_in_leaf=1500, lambda_l2=20.)
            pr |= dict(learning_rate=.05, num_leaves=12) if model == 'gbm' else dict(boosting='rf', num_leaves=60)
            m = lgb.train(pr, lgb.Dataset(Xt, yt), 160 if model == 'gbm' else 120); f = m.predict; im = m.feature_importance('gain')
        if imp is not None: imp.append(im / im.sum())
        for t in range(a, min(a + 12 * step, NT)): k = np.where(g[t])[0]; P[t, k] = f(np.asarray(X[t][k], np.float32))
    return P
if __name__ == '__main__':
    T = targets(); rows, IM, t0 = [], {}, time.time(); print('features', len(FE))
    for tn, (y, h) in T.items():
        for md in ('ridge', 'enet', 'gbm', 'rf'):
            if tn in ('h3 vol-adj', 'h6 avoid -15%') and md in ('enet', 'rf'): continue
            im = []; P = fitpred(md, y, h, (2010, 2024), imp=im); IM[md, tn] = np.array(im); s = rank_pct(P, sp, SEC); np.save(O + f'ml_{md}_{tn.replace(" ", "")}.npy', s); ics = [bsic(s, 'SP', ERAS[e][1]) for e in ('X2', 'X3')]
            for n, q in (('alone', s), ('50% + T3', blend(B['T3'], s)), ('50% + v5-A', blend(B['v5-A'], s))): r = ev(f'{md} {tn} {n}', q, 'ML', 'regularized pooling of many weak signals'); r |= dict(ic_X2=ics[0][1], ic_X3=ics[1][1], bs_X2=ics[0][0], bs_X3=ics[1][0]); rows.append(r)
    ens = rank_pct(mean_rank([np.load(O + f'ml_{m}_h{h}.npy') for m in ('ridge', 'enet', 'gbm', 'rf') for h in (3, 6, 12)], 12), sp)
    for n, q in (('alone', ens), ('50% + T3', blend(B['T3'], ens)), ('50% + v5-A', blend(B['v5-A'], ens))): rows.append(ev(f'ensemble 4 models x h3/6/12 {n}', q, 'ML', 'model averaging'))
    np.save(O + 'ml_ens.npy', ens); lk = {md: [round(bsic(rank_pct(fitpred(md, T['h3'][0], 3, (2010, 2024), shuffle=True), sp, SEC), 'SP', ERAS[e][1])[1], 4) for e in ('X2', 'X3')] for md in ('ridge', 'gbm')}
    F = pd.DataFrame(rows); F.to_csv(RD + 'ledger_ML.csv', index=False); print('leakage test IC with shuffled labels', lk, '| sec', round(time.time() - t0)); print(F[F.config.str.endswith('alone')][['config', 'ic_X2', 'ic_X3', 'bs_X2', 'bs_X3', 'd_sharpe_X2', 'd_sharpe_X3', 'tier']].round(3).to_string(index=False)); print(F[~F.config.str.endswith('alone')][['config', 'd_active_X2', 'd_active_X3', 'd_sharpe_X2', 'd_sharpe_X3', 'd_maxdd_X2', 'd_maxdd_X3', 'tier']].round(3).to_string(index=False))
    I_ = pd.DataFrame({f'{m}|{t}': v.mean(0) for (m, t), v in IM.items()}, index=FE); I_.round(5).to_csv(RD + 'ml_importance.csv'); print('top features', I_.mean(axis=1).nlargest(12).round(3).to_dict()); print('rank stability of importance between refits', {f'{m}|{t}': round(np.mean([pd.Series(v[i]).corr(pd.Series(v[i + 1]), method='spearman') for i in range(len(v) - 1)]), 2) for (m, t), v in IM.items() if t == 'h3'})
