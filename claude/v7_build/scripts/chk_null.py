"""How often would a pure-noise candidate (50% or 30% noise + T3) earn PAPER-TRACK on R1-R3? Null for the tier rule."""
from confirm import *
def one(a):
    sd, w = a; rng = np.random.default_rng(1000 + sd); d = []
    for u, e in (('SP', 'R1'), ('L5', 'R2'), ('MID', 'R3')):
        T = base_score('T3', u); n = np.full((slot.shape[0], slot.shape[1]), np.nan); pid = {}; z = rng.standard_normal((len(permno), 5)); y = np.minimum((np.arange(NT) // 72), 13)
        nz = rng.standard_normal((len(permno), 14)); k = slot >= 0; q = np.where(k, nz[np.maximum(slot, 0), np.broadcast_to(y[:, None], slot.shape)], np.nan)
        s = blend(T, rank_pct(q.astype(np.float32), UN[u], SEC), w=[1 - w, w], u=u); tt = ERAS[e][1]; a_, b_ = met(run(s, u, tt)), BASE[u]; d.append((a_['active'] - b_['active'], a_['sharpe'] - b_['sharpe']))
    d = np.array(d); return w, *[bool((d[:, i] > 0).sum() >= 2 and d[:, i].mean() >= th) for i, th in ((0, .005), (1, .05))], d[:, 0].mean(), d[:, 1].mean()
BASE = {u: met(run(base_score('T3', u), u, ERAS[e][1])) for u, e in (('SP', 'R1'), ('L5', 'R2'), ('MID', 'R3'))}
if __name__ == '__main__':
    with Pool(2) as p: Q = pd.DataFrame(p.map(one, [(s, w) for w in (.3, .5) for s in range(150)]), columns=['w', 'act', 'sh', 'mean_dact', 'mean_dsh'])
    Q['pass'] = Q.act | Q.sh; Q.to_csv(RD + 'chk_null_tier.csv', index=False); print(Q.groupby('w')[['act', 'sh', 'pass', 'mean_dact', 'mean_dsh']].mean().round(3).to_string()); c = pd.read_csv(RD + 'confirm.csv').query("window in ['R1','R2','R3']").groupby('line')[['d_active', 'd_sharpe']].mean(); print({l: tuple((Q[Q.w == w][k] < c.loc[l, j]).mean().round(2) for k, j in (('mean_dact', 'd_active'), ('mean_dsh', 'd_sharpe'))) for l, w in (('C1', .3), ('C2', .3), ('C5', .5), ('v5-A', .3))})
