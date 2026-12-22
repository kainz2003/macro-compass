"""Placebos: T3 with 30% persistent noise (60) and T3 with random list-size schedules (40). Not trials: they set the bar."""
from v9lib import *
def noise(u, sd):
    rng = np.random.default_rng(sd); z = np.zeros(len(permno)); o = np.full(slot.shape, np.nan)
    for t in range(NT): z = .97 * z + rng.standard_normal(len(permno)) * .243; o[t] = np.where(g[t], z[np.maximum(slot[t], 0)], np.nan)
    return blend(line('T3', u), rk_(o, u), w=[.7, .3], u=u)
def nsched(sd): rng = np.random.default_rng(sd); z = 0; o = []; [o.append(z := .95 * z + rng.standard_normal() * .312) for _ in range(NT)]; return (100 * np.exp(.55 * np.array(o))).clip(20, 250)
if __name__ == '__main__':
    for n in LINES: [line(n, u) for u in ('L5', 'SP')]
    for i in range(60): add('noise', f'noise {i}', 'noise', lambda u, e, i=i: (noise(u, 100 + i), {}))
    for i in range(40): add('random N', f'random N {i}', 'noise', lambda u, e, i=i: (line('T3', u), dict(N=nsched(i))))
    F = runall('placebo', 3); print(F.groupby('idea').mean_dsh.quantile([.1, .5, .9, .95]).unstack().round(3).to_string()); print('pass LEAD', F.groupby('idea').tier.apply(lambda x: (x == 'LEAD').mean()).to_dict()); print('T3 ref', {e: {k: round(float(ref9(e)[1][k]), 3) for k in ('sharpe', 'active', 'maxdd')} for e in EE})
