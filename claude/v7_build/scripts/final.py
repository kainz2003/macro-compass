"""Final evidence: placebos, stress, delisting sensitivity, DSR, calendar years, rolling 5y, after-tax, concentration."""
from confirm import *
import glob
from scipy.stats import norm
U = {'SP': cands('SP'), 'L5': cands('L5'), 'MID': cands('MID')}; ser = pickle.load(open(O + 'confirm_ser.pkl', 'rb')); LN = ['T3', 'v5-A', 'C1', 'C3', 'C4', 'C5']; WW = ['R2', 'R1', 'X2', 'X3', 'R3']
def plc(a):
    kind, e, sd = a; u, tt = ERAS[e]; m = UN[u]; s = U[u]['T3'][0]; rng = np.random.default_rng(sd); o = np.full(slot.shape, np.nan, np.float32); fac = [rank_pct_c(u, k) for k in ('mom', 'val', 'size')]
    for t in tt:
        k = np.where(m[t] & np.isfinite(s[t]))[0]
        if len(k) < 50: continue
        if kind == 'factor-matched': A = np.c_[np.ones(len(k)), np.stack([np.nan_to_num(f[t, k], nan=.5) for f in fac], 1)]; b = np.linalg.lstsq(A, s[t, k], rcond=None)[0]; fi = A @ b; o[t, k] = fi + rng.permutation(s[t, k] - fi)
        else:
            z_ = SEC[t, k].astype(int) * 3 + np.minimum((fac[2][t, k] * 3).astype(int), 2)
            for q in np.unique(z_): j = k[z_ == q]; o[t, j] = rng.permutation(s[t, j])
    mm = met(run(o, u, tt)); return kind, e, mm['active'], mm['sharpe']
_R = {}
def rank_pct_c(u, k):
    if (u, k) not in _R: _R[u, k] = rank_pct({'mom': sig('Mom12m'), 'val': sig('BM'), 'size': cap}[k] if k != 'size' else cap, UN[u])
    return _R[u, k]
def aftertax(u, s, kw, tt, st=.24, lt=.15):
    D = run(s, u, tt, keepw=True, **kw); V, B_, A = {}, {}, {}; tot = 1.; carry = 0.; prev = None
    for i, t in enumerate(tt):
        w = D['W'][i] / D['W'][i].sum(); tx = 0.
        if prev is None: V = {slot[t, j]: w[j] for j in np.where(w > 0)[0]}; B_ = dict(V); A = {k: 0 for k in V}
        elif D['turn'][i] > 0:
            tot = sum(V.values()); tg = {slot[t, j]: w[j] * tot for j in np.where(w > 0)[0]}
            for p_ in list(V):
                n = tg.get(p_, 0.); 
                if n < V[p_] - 1e-12: f = 1 - n / V[p_]; gn = f * (V[p_] - B_[p_]); tx += gn * (st if A[p_] < 12 else lt); B_[p_] *= 1 - f
                if n <= 0: B_.pop(p_); A.pop(p_)
            for p_, n in tg.items():
                if p_ not in B_: B_[p_] = n; A[p_] = 0
                elif n > V.get(p_, 0): old = V[p_]; B_[p_] += n - old
            V = tg
        pay = max(tx + carry, 0); carry = min(tx + carry, 0); dv = tot * 0; T_ = sum(V.values()); scale = 1 - (pay + D['turn'][i] * 2 * 3e-4 * T_ + T_ * .015 / 12 * lt) / T_; prev = 1
        rr = {slot[t, j]: (np.nan_to_num(fw[t, j])) for j in np.where(w > 0)[0]}; V = {k: v * scale * (1 + rr.get(k, 0.)) for k, v in V.items()}; B_ = {k: v * scale for k, v in B_.items()}; A = {k: a + 1 for k, a in A.items()}
    return sum(V.values()) ** (12 / len(tt)) - 1
sig_mom = sig('Mom12m')
if __name__ == '__main__':
    n = {os.path.basename(f)[7:-4]: len(pd.read_csv(f)) for f in glob.glob(RD + 'ledger_*.csv')}; n['3A'] = 112; n['3B'] += 182; n['3D'] += 8; n['3E'] = 10; NC = sum(n.values()); print('configs', n, 'total', NC, 'cumulative', 2033 + NC)
    for u in ('SP', 'L5', 'MID'): [rank_pct_c(u, k) for k in ('mom', 'val', 'size')]
    with Pool(4) as p: Q = pd.DataFrame(p.map(plc, [(k, e, s) for k in ('factor-matched', 'cell-shuffled') for e in WW for s in range(100)], chunksize=5), columns=['kind', 'window', 'active', 'sharpe'])
    Q.to_csv(RD + 'final_placebo.csv', index=False); P_ = []
    for l in LN:
        for e in WW:
            a, b, tt = ser[l, e]; x = (a - b).mean() * 12
            for k in ('factor-matched', 'cell-shuffled'): q = Q[(Q.kind == k) & (Q.window == e)]; P_.append((l, k, e, (q.active < x).mean() * 100))
    P_ = pd.DataFrame(P_, columns=['line', 'placebo', 'window', 'pct']); P_.to_csv(RD + 'final_placebo_pct.csv', index=False); print(P_.pivot_table(index=['line', 'placebo'], columns='window', values='pct')[WW].round(0).to_string()); print('placebo median active', Q.pivot_table(index='kind', columns='window', values='active', aggfunc='median')[WW].round(3).to_string())
    # stress
    S = []
    for l in LN:
        for e in WW:
            u, tt = ERAS[e]; s, kw = U[u][l]; f = lambda **k: met(run(s, u, tt, **(kw | k))); b0 = f(); set_delay(s); dl = f(delay=1); r10 = f(bp=10.); yy = months[tt].year; a, b, _ = ser[l, e]; k = ~np.isin(yy, [2000, 2001, 2002, 2008, 2009, 2020, 2022]); rng = np.random.default_rng(1); row = dict(line=l, window=e, base=b0['active'], bp10=r10['active'], delay1m=dl['active'], ex_crisis=(a - b)[k].mean() * 12, turnover=b0['turn'], aftertax_cagr=aftertax(u, s, kw, tt))
            D = run(s, u, tt, keepw=True, **kw); t12 = np.nan_to_num(sig_mom); hit = 0.; ne = 0
            for i, t in enumerate(tt): j = np.where((D['W'][i] > 0) & ~np.isfinite(fw[t]))[0]; bad = t12[t, j] < -.4; hit += (D['W'][i][j] / D['W'][i].sum() * np.where(bad, -.55, 0)).sum(); ne += len(j)
            hb = 0.; 
            for t in tt: w = np.where(UN[u][t], np.nan_to_num(cap[t]), 0); w = w / w.sum(); j = np.where((w > 0) & ~np.isfinite(fw[t]))[0]; hb += (w[j] * np.where(t12[t, j] < -.4, -.55, 0)).sum()
            row |= dict(delist_adj=b0['active'] + (hit - hb) / len(tt) * 12, exits=ne, max_w=max((w / w.sum()).max() for w in D['W']), avg_max_w=np.mean([(w / w.sum()).max() for w in D['W']])); S.append(row)
    S = pd.DataFrame(S); S.round(4).to_csv(RD + 'final_stress.csv', index=False); print(S.round(3).to_string(index=False))
    # DSR on pooled out-of-exploration windows and on X2+X3; trial variance from the exploration ledger
    X = pd.read_csv(RD + 'ledger_X1.csv'); vs = np.var((X.ir_X3 / 12 ** .5).dropna()); eg = .5772; N = 2033 + NC; e0 = vs ** .5 * ((1 - eg) * norm.ppf(1 - 1 / N) + eg * norm.ppf(1 - 1 / (N * np.e)))
    def dsr_(x): s = x.mean() / x.std(); sk = pd.Series(x).skew(); ku = pd.Series(x).kurt() + 3; return norm.cdf((s - e0) * (len(x) - 1) ** .5 / (1 - sk * s + (ku - 1) / 4 * s * s) ** .5)
    print('expected max monthly IR under null', round(e0, 3)); print('DSR active', {l: {g_: round(dsr_(np.concatenate([ser[l, e][0] - ser[l, e][1] for e in es])), 3) for g_, es in {'X2+X3': ('X2', 'X3'), 'R1': ('R1',), 'R2': ('R2',), 'R3': ('R3',)}.items()} for l in LN})
    # calendar years, rolling 5y on S&P 1996-2025
    Yk = {}; R5 = {}
    for l in LN + ['index']:
        x = pd.concat([pd.Series((ser['T3', e][1] if l == 'index' else ser[l, e][0]), index=months[ERAS[e][1]] + 1) for e in ('R1', 'X2', 'X3', 'R4')]).sort_index(); Yk[l] = x.groupby(x.index.year).apply(lambda v: np.prod(1 + v) - 1); R5[l] = x
    Yk = pd.DataFrame(Yk); Yk.round(4).to_csv(RD + 'final_calendar_years.csv'); d = pd.DataFrame(R5); d = d[~d.index.duplicated()]; r5 = (1 + d).rolling(60).apply(np.prod, raw=True) ** .2 - 1; r5.round(4).to_csv(RD + 'final_rolling5y.csv'); print('share of calendar years beating index', (Yk[LN].gt(Yk['index'], axis=0)).mean().round(2).to_dict(), 'rolling 5y windows beating index', r5.dropna()[LN].gt(r5.dropna()['index'], axis=0).mean().round(2).to_dict())
    a, b, tt = ser['T3', 'R3']; yy = months[tt].year; print('T3 on MID active by sub-era', {f'{p}-{q}': round((a - b)[(yy >= p) & (yy <= q)].mean() * 12, 4) for p, q in ((1996, 2002), (2003, 2009), (2010, 2015), (2016, 2024))}, 'boot CI Sharpe vs MID index', [round(float(v), 3) for v in boot(a, b, f_sh)], 'mean', [round(float(v), 3) for v in boot(a, b, f_mean)]); a, b, tt = ser['T3', 'R2']; print('T3 on R2 mean CI', [round(float(v), 3) for v in boot(a, b, f_mean)])
