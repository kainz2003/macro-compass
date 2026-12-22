"""Placebo for the v8 tier rule: T3 (or C5) blended with persistent noise."""
from v8lib import *
def one(a):
    sd, w, b = a; rng = np.random.default_rng(sd); f = rng.standard_normal(len(permno)); o = np.full(slot.shape, np.nan, np.float32); rho = .97
    for t in range(NT): f = rho * f + (1 - rho ** 2) ** .5 * rng.standard_normal(len(permno)); o[t] = np.where(g[t], f[np.maximum(slot[t], 0)], np.nan)
    B = {'T3': T3, 'C5': C5}[b](); r = ev(f'noise {sd} {w:.0%} + {b}', blend(B, rank_pct(o, sp, SEC), w=[1 - w, w]), f'{w}|{b}', '', bs=False); return r
if __name__ == '__main__':
    F = pd.DataFrame(pmap(one, [(s, w, b) for b in ('T3', 'C5') for w in (.3, .5) for s in range(120)])); F.to_csv(RD + 'placebo_noise.csv', index=False); print(F.groupby('family').agg(lead=('tier', lambda x: (x == 'LEAD').mean()), dsh=('mean_dsh', 'mean'), p90=('mean_dsh', lambda x: x.quantile(.9)), beatsC5=('mean_dC5', lambda x: (x > 0).mean())).round(3).to_string())
