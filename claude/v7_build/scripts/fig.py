"""Calibration figure, C4 vs its own fixed base on all windows, pooled paired CIs for the candidates."""
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from confirm import *
C = pd.read_csv(RD + 'p3g_calibration.csv'); fig, ax = plt.subplots(1, 2, figsize=(9, 4), sharey=True, constrained_layout=True)
for a, e, t in zip(ax, ('X2', 'X3'), ('2010-15 (in-sample exploration)', '2016-24 (in-sample exploration)')):
    a.plot([.44, .57], [.44, .57], color='#999', lw=1, ls='--')
    for m, c, k in (('logistic', '#1f5fa8', 'o'), ('isotonic', '#c2571a', 's')): q = C[(C.era == e) & (C.model == m)]; a.plot(q.predicted, q.realized, color=c, marker=k, ms=5, lw=1.5, label=m)
    a.set_title(t, fontsize=10); a.set_xlabel('Predicted P(beat S&P 500 in 3 months), by decile'); a.grid(alpha=.25); [a.spines[s].set_visible(False) for s in ('top', 'right')]
ax[0].set_ylabel('Realized share that beat it'); ax[0].legend(frameon=False, title='dashed = perfect calibration'); fig.savefig(RD + 'calibration.png', dpi=130)
r = []
for u, e in (('L5', 'R2'), ('SP', 'R1'), ('SP', 'X2'), ('SP', 'X3'), ('MID', 'R3')):
    tt = ERAS[e][1]; V = base_score('V5A', u); f = run(V, u, tt, cap_w=.1); post = cands(u)['C4'][1]['post']; a = run(V, u, tt, cap_w=.1, post=post); p, lo, hi = boot(a['net'], f['net'], f_sh); rng = np.random.default_rng(5); c = np.load(O + f'plog_{u}.npy'); rnd = []
    for _ in range(60): x = np.where(np.isfinite(c), rng.random(c.shape), np.nan); rnd.append(met(run(V, u, tt, cap_w=.1, post=size_post(x)))['sharpe'])
    A, B_ = met(a), met(f); r.append(dict(window=e, fixed=B_['sharpe'], adaptive=A['sharpe'], d=p, lo=lo, hi=hi, fixed_active=B_['active'], adaptive_active=A['active'], fixed_dd=B_['maxdd'], adaptive_dd=A['maxdd'], pct_vs_random_conf=np.mean(np.array(rnd) < A['sharpe'])))
F = pd.DataFrame(r); F.round(4).to_csv(RD + 'chk_adaptive_vs_fixed.csv', index=False); print(F.round(3).to_string(index=False))
ser = pickle.load(open(O + 'confirm_ser.pkl', 'rb'))
for l in ('v5-A', 'C1', 'C2', 'C3', 'C4', 'C5'): x = np.concatenate([ser[l, e][0] for e in ('R2', 'R1', 'R3')]); y = np.concatenate([ser['T3', e][0] for e in ('R2', 'R1', 'R3')]); print(l, 'pooled R1-R3 paired: active', [round(float(v), 4) for v in boot(x, y, f_mean)], 'Sharpe', [round(float(v), 3) for v in boot(x, y, f_sh)])
