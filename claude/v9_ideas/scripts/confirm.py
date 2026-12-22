"""One-time confirmation of the frozen leads: leave-one-era-out (from the ledger) and 20 random halves of names x odd/even years."""
import sys; from v9lib import *; import v9lib
A = {}
for m in ('t1', 't2', 't3', 't4'): __import__(m); A |= {j[1]: j for j in JOBS}; JOBS.clear()
F = pd.read_csv(RD9 + 'ledger_all.csv'); F['family'] = F.family.astype(str); Z = pd.read_csv(RD9 + 'frozen.csv'); Z['family'] = Z.family.astype(str); UF = {u: UN[u].copy() for u in ('L5', 'SP')}; FULL = {}
def loeo(G):
    o = []
    for e in EE: tr_ = G[[f'd_sharpe_{x}' for x in EE if x != e]].mean(axis=1); r = G.loc[tr_.idxmax()]; o.append(dict(left_out=e, chosen=r.config, d_sharpe=r[f'd_sharpe_{e}'], d_active=r[f'd_active_{e}'], d_maxdd=r[f'd_maxdd_{e}']))
    d = pd.DataFrame(o); return d, dict(mean_dsh=d.d_sharpe.mean(), mean_dact=d.d_active.mean(), eras_better=int((d.d_sharpe > 0).sum()), passed=bool((d.d_sharpe.mean() >= .05 or d.d_active.mean() >= .005) and (d.d_sharpe > 0).sum() >= 3))
SH = lambda n, e, yr: (lambda t: (lambda x: (x - rf[t]).mean() / x.std() * 12 ** .5)(n[yr]))(ERAS[e][1][yr])
def halfrun(cfg, e, half):
    u, tt = ERAS[e]; UN[u] = UF[u] & half[np.maximum(slot, 0)]; s, kw = A[cfg][3](u, e) if cfg != 'T3' else (line('T3', u), {})
    if 'N' in kw: kw = kw | dict(N=np.maximum(np.asarray(kw['N']) // 2, 5))
    try: return kw['custom'](u, tt)['net'] if 'custom' in kw else run(s, u, tt, **kw)['net']
    finally: UN[u] = UF[u]
def split(i):
    v9lib.HALF.append(1); rng = np.random.default_rng(900 + i); h = rng.random(len(permno)) < .5; o = []; yr = {e: np.array([(months[t].year % 2) == 1 for t in ERAS[e][1]]) for e in EE}; b = {(e, k): SH(halfrun('T3', e, x), e, y) for e in EE for k, x, y in (('sel', h, yr[e]), ('con', ~h, ~yr[e]))}; l4 = {e: SH(halfrun('L4 itself', e, ~h), e, ~yr[e]) for e in EE}
    for f in Z.family:
        C = [c for c in F[F.family == f].config if c in A and not ('names, 50% short' in c)]; s = {c: np.mean([SH(halfrun(c, e, h), e, yr[e]) - b[e, 'sel'] for e in EE]) for c in C}; c = max(s, key=s.get); fz = Z[Z.family == f].config.iloc[0]; v = {k: [SH(halfrun(k, e, ~h), e, ~yr[e]) for e in EE] for k in {c, fz}}
        o.append(dict(split=i, family=f, chosen=c, sel_dsh=s[c], con_dsh=np.mean([v[c][j] - b[e, 'con'] for j, e in enumerate(EE)]), con_vs_L4=np.mean([v[c][j] - l4[e] for j, e in enumerate(EE)]), frozen_con_dsh=np.mean([v[fz][j] - b[e, 'con'] for j, e in enumerate(EE)]), frozen_vs_L4=np.mean([v[fz][j] - l4[e] for j, e in enumerate(EE)])))
    return o
if __name__ == '__main__':
    R, D = [], []
    for f in Z.family: d, r = loeo(F[F.family == f].reset_index(drop=True)); D.append(d.assign(family=f)); R.append(dict(family=f, variants=int((F.family == f).sum())) | r)
    P = pd.read_csv(RD9 + 'placebo.csv'); q = [loeo(P[P.idea == 'noise'].sample(10, random_state=k).reset_index(drop=True))[1]['passed'] for k in range(400)]; l = F[F.config == 'L4 itself']; print('noise families of 10 that pass leave-one-era-out:', np.mean(q)); L_ = pd.concat(D); L_.round(4).to_csv(RD9 + 'loeo.csv', index=False); print(L_.round(3).to_string(index=False)); T = pd.DataFrame(R); print(T.round(3).to_string(index=False), flush=True)
    with Pool(4) as p: S_ = pd.DataFrame([x for o in p.imap_unordered(split, range(20)) for x in o])
    S_.round(4).to_csv(RD9 + 'partition.csv', index=False); g_ = S_.groupby('family'); X = pd.DataFrame(dict(con_median=g_.con_dsh.median(), con_pos=g_.con_dsh.apply(lambda x: (x > 0).sum()), con_vs_L4=g_.con_vs_L4.median(), frozen_median=g_.frozen_con_dsh.median(), frozen_pos=g_.frozen_con_dsh.apply(lambda x: (x > 0).sum()), frozen_vs_L4=g_.frozen_vs_L4.median(), frozen_beats_L4=g_.frozen_vs_L4.apply(lambda x: (x > 0).sum()))).reset_index(); X['part_pass'] = (X.con_median > 0) & (X.con_pos >= 15); T = T.merge(X, on='family'); T['verdict'] = np.where(T.passed & T.part_pass, 'SURVIVOR', np.where(T.passed | T.part_pass, 'PARTIAL', 'REJECTED')); T.insert(1, 'setting', [Z[Z.family == f].config.iloc[0] for f in T.family]); T.round(4).to_csv(RD9 + 'confirmation.csv', index=False); print(T.round(3).T.to_string())
