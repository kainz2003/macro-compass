"""Idea 20: T3, L4, C5 on mid and small caps with 10-30 bp and estimated spreads. Run twice (big and small cube)."""
import sys; sys.path.insert(0, '/home/user/macro-compass/claude/v9_data/scripts')
from g1_costs import *; RD9 = '/home/user/macro-compass/claude/v9_ideas/results/'; B = [('ranks 1001-3000', 1000, 3000)] if SM else [('ranks 501-900', 500, 900), ('ranks 901-1500', 900, 1500)]
for n, a, b in B: UN[n] = g & (rk > a) & (rk <= b)
print('first month', months[np.where(g.any(1))[0][0]], 'names by decade', {y: int(UN[B[0][0]][mi[f'{y}-06']].sum()) for y in (1965, 1985, 2005, 2020)}); spn = None
def one(a):
    u, w, n = a; tt = tr(*w); s, kw = (T3(u), {}) if n == 'T3' else lead(n, u); o = dict(universe=u, window=f'{w[0][:4]}-{w[1][:4]}', line=n)
    for b in (10, 20, 30): D = run(s, u, tt, bp=b, **kw); m = met(D); o |= {f'active_{b}bp': m['active'], f'sharpe_{b}bp': m['sharpe']}
    for k, f in (('est', HC), ('est_x2', 2 * HC)): D2 = run(s, u, tt, bp=0, costf=lambda t, d, f=f: (d * f[t]).sum(), **kw); m2 = met(D2); o |= {f'active_{k}': m2['active'], f'sharpe_{k}': m2['sharpe'], f'maxdd_{k}': m2['maxdd']}
    h = len(tt) // 2; D = run(s, u, tt, bp=0, costf=lambda t, d: (d * HC[t]).sum(), **kw); x = D['net'] - D['bench']; ib = D['bench']; return o | dict(first_half=x[:h].mean() * 12, second_half=x[h:].mean() * 12, t=x.mean() / x.std() * len(x) ** .5, index_sharpe=(ib - rf[tt]).mean() / ib.std() * 12 ** .5, buy_sell=np.nanmean(bsic(s, u, tt)[0]) * 12, turnover=m['turn'])
if __name__ == '__main__':
    F = pd.DataFrame(pmap(one, [(n, w, l) for n, *_ in B for w in (('1963-07', '1995-12'), ('1996-01', '2024-11')) for l in ('T3', 'L4', 'C5')], 2)); F.round(4).to_csv(RD9 + f'smid_{"small" if SM else "main"}.csv', index=False); print(F[['universe', 'window', 'line', 'active_10bp', 'active_30bp', 'active_est', 'active_est_x2', 'sharpe_est', 'index_sharpe', 'maxdd_est', 't', 'first_half', 'second_half', 'buy_sell']].round(3).to_string(index=False))
