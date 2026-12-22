"""Track 2 confirmation: the single opening of R1, R2 (2nd), R3, R4 for the five frozen candidates + v5-A reference."""
from p4 import *
from sklearn.linear_model import LogisticRegression
import x1
def pc(name, s): return None
def logit_conf(u, start, first):
    p = O + f'plog_{u}.npy'
    if os.path.exists(p): return np.load(p)
    S5, S3, SI = base_score('V5A', u), base_score('T3', u), inf_v6(u); m = UN[u]; cur = S5; H = [S5]
    for _ in range(11): cur = lagk(cur, 1); H.append(cur)
    H = np.stack(H); n = np.isfinite(H).sum(0); stab = np.where(n >= 6, np.nanmean(np.where(np.isfinite(H), H > .8, np.nan), 0), np.nan); P7 = np.stack(list(core_parts(u, True).values())); comp = np.where(np.isfinite(S5), -np.nanstd(P7, 0), np.nan); vr, sz = rank_pct(np.array(tvol()), m), rank_pct(cap, m); y1 = Y(u, 1); ics = np.full((NT, 12), np.nan)
    for t in range(start, NT):
        for s in range(12):
            k = m[t] & (SEC[t] == s) & np.isfinite(S5[t]) & np.isfinite(y1[t]); ics[t, s] = np.corrcoef(pd.Series(S5[t, k]).rank(), pd.Series(y1[t, k]).rank())[0, 1] if k.sum() >= 8 else np.nan
    r = pd.DataFrame(ics).shift(1).rolling(36, min_periods=18).mean(); sic = r.mul(.3).add(r.mean(axis=1) * .7, axis=0).values
    X = np.stack([np.nan_to_num(v, nan=.5) for v in (S5, S3, SI, rank_pct(stab, m), rank_pct(comp, m), vr, sz, vr * S5)] + [np.nan_to_num(np.take_along_axis(np.nan_to_num(sic), np.maximum(SEC, 0).astype(int), 1)) * 10], -1); Z = fwdk(3); w = np.where(m, np.nan_to_num(cap), 0); bm = (w * np.nan_to_num(fw)).sum(1) / np.maximum(w.sum(1), 1e-9); b3 = np.array([np.prod(1 + bm[t:t + 3]) - 1 for t in range(NT)]); lab = np.where(np.isfinite(Z) & m, (Z > b3[:, None]) * 1., np.nan); P = np.full(slot.shape, np.nan)
    for y in range(first, 2026):
        a, b = mi[f'{y}-01'], min(mi.get(f'{y}-12', NT - 1), NT - 1); q = np.arange(start, a - 3); k = np.isfinite(lab[q]) & np.isfinite(S5[q])
        if k.sum() < 5000: continue
        lr = LogisticRegression(C=.05, max_iter=300).fit(X[q][k], lab[q][k])
        for t in range(a, b + 1):
            j = np.isfinite(S5[t]); 
            if j.any(): P[t, j] = lr.predict_proba(X[t, j])[:, 1]
    np.save(p, P); return P
def size_post(c):
    def post(t, w, b):
        j = np.where(w > 0)[0]; x = c[t, j]
        if not np.isfinite(x).any(): return w
        r = pd.Series(np.where(np.isfinite(x), x, np.nanmedian(x))).rank(pct=True).values; o = w.copy(); o[j] *= np.clip(np.exp(1.39 * (2 * r - 1)), .5, 2); return o / o.sum()
    return post
def cands(u):
    T, V = base_score('T3', u), base_score('V5A', u); m = UN[u]; Q = lambda s: rnk(s, u, True); BM, OP, GP = Q('BM'), Q('OperProf'), Q('GP')
    lg = {'SP': (mi['1996-01'], 2002), 'L5': (18, 1972), 'MID': (mi['1996-01'], 2002)}[u]
    return {'T3': (T, {}), 'v5-A': (V, {}), 'C1': (blend(T, rank_pct(BM * OP, m, SEC), w=[.7, .3], u=u), {}), 'C2': (blend(T, rank_pct(BM + OP, m, SEC), w=[.7, .3], u=u), {}), 'C3': (V, dict(wt='score')), 'C4': (V, dict(cap_w=.10, post=size_post(logit_conf(u, *lg)))), 'C5': (blend(T, rank_pct(GP * BM, m, SEC), u=u), {})}
WIN = ('X2', 'X3', 'R1', 'R2', 'R3', 'R4')
if __name__ == '__main__':
    rows, ser = [], {}
    for u in ('SP', 'L5', 'MID'):
        C = cands(u)
        for e in WIN:
            if ERAS[e][0] != u: continue
            tt = ERAS[e][1]; base = None
            for n, (s, kw) in C.items():
                D = run(s, u, tt, **kw); m = met(D); bs, ic = bsic(s, u, tt); ser[n, e] = (D['net'], D['bench'], tt); base = m if n == 'T3' else base; w = dict(line=n, window=e, **m, buy_sell=bs, ic=ic, d_active=m['active'] - base['active'], d_sharpe=m['sharpe'] - base['sharpe'], d_maxdd=m['maxdd'] - base['maxdd'])
                if n != 'T3': p, lo, hi = boot(D['net'], ser['T3', e][0], f_sh); w |= dict(ds_lo=lo, ds_hi=hi)
                rows.append(w)
            b = ser['T3', e][1]; rows.append(dict(line='index (cap-weighted)', window=e, **met(dict(net=b, bench=b * 0, turn=b * 0, tt=tt)))); ew = np.nan_to_num(ewret(u)[tt]); rows.append(dict(line='index (equal weight)', window=e, **met(dict(net=ew, bench=b, turn=b * 0, tt=tt))))
    F = pd.DataFrame(rows); F.to_csv(RD + 'confirm.csv', index=False); pickle.dump(ser, open(O + 'confirm_ser.pkl', 'wb'))
    print(F[F.window.isin(['R1', 'R2', 'R3', 'R4'])][['window', 'line', 'cagr', 'sharpe', 'maxdd', 'active', 'ir', 'buy_sell', 'd_active', 'd_sharpe', 'ds_lo', 'ds_hi', 'd_maxdd']].round(3).to_string(index=False)); V = []
    for n in ('v5-A', 'C1', 'C2', 'C3', 'C4', 'C5'):
        q = F[(F.line == n)].set_index('window'); x = {}
        for k, th in (('d_active', .005), ('d_sharpe', .05)): v = q.loc[['R1', 'R2', 'R3'], k]; x[k] = f'{(v > 0).sum()}/3 mean {v.mean():+.3f}'; x[k + '_ok'] = bool((v > 0).sum() >= 2 and v.mean() >= th)
        V.append(dict(line=n, **x, verdict='PAPER-TRACK CANDIDATE' if x['d_active_ok'] or x['d_sharpe_ok'] else 'WATCHLIST'))
    V = pd.DataFrame(V); V.to_csv(RD + 'verdict.csv', index=False); print(V.to_string(index=False))
