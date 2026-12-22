"""Is T3's mid-cap edge structural? Compare with the index of scorable names, by sub-era; monthly vs quarterly; seasoning; liquidity costs."""
from confirm import *
u = 'MID'; tt = ERAS['R3'][1]; T = base_score('T3', u); V = base_score('V5A', u); m = UN[u]; yy = months[tt].year; rows = []
def idx(mask): 
    w = np.where(mask & np.isfinite(cap), np.nan_to_num(cap), 0.)[tt]; return (w * np.nan_to_num(fw[tt])).sum(1) / w.sum(1)
B0 = idx(m); BS = idx(m & np.isfinite(T)); BU = idx(m & ~np.isfinite(T)); old = np.isfinite(lagk(cap, 24)); BO = idx(m & old)
sub = {'all': yy > 0, '1996-02': yy <= 2002, '2003-09': (yy > 2002) & (yy <= 2009), '2010-15': (yy > 2009) & (yy <= 2015), '2016-24': yy > 2015}
S = {'scorable names index': BS, 'unscorable names index': BU, 'seasoned 24m+ index': BO, 'T3': run(T, u, tt)['net'], 'T3 50bp': run(T, u, tt, bp=50.)['net'], 'T3 monthly': run(T, u, tt, reb=1)['net'], 'T3 EW': run(T, u, tt, wt='ew')['net'], 'v5-A': run(V, u, tt)['net'], 'bottom 20% T3': run(-T + 1, u, tt)['net']}
for n, x in S.items():
    for bn, b in (('index', B0), ('scorable', BS)): rows.append(dict(line=n, vs=bn, **{k: (x - b)[q].mean() * 12 for k, q in sub.items()}, t=(x - b).mean() / (x - b).std() * len(tt) ** .5))
F = pd.DataFrame(rows); F.round(4).to_csv(RD + 'chk_mid.csv', index=False); print(F.round(3).to_string(index=False)); print('share scorable by count', round(float((m & np.isfinite(T))[tt].sum() / m[tt].sum()), 3), 'missing next return share', round(float((m & ~np.isfinite(fw))[tt].sum() / m[tt].sum()), 4))
p, lo, hi = boot(S['T3'], BS, f_sh); print('T3 vs scorable index dSharpe', round(p, 3), round(lo, 3), round(hi, 3), 'mean', [round(float(v), 4) for v in boot(S['T3'], BS, f_mean)]); p = boot(S['T3 50bp'], BS, f_mean); print('at 50bp', [round(float(v), 4) for v in p])
sh = lambda x: round((x - rf[tt]).mean() / x.std() * 12 ** .5, 3); dd = lambda x: round((np.cumprod(1 + x) / np.maximum.accumulate(np.cumprod(1 + x)) - 1).min(), 3); spx = idx(UN['SP']); print({n: (sh(x), dd(x), round(np.prod(1 + x) ** (12 / len(x)) - 1, 4)) for n, x in (S | {'MID index': B0, 'S&P index same months': spx}).items()})
