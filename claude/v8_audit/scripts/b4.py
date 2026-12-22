"""Part B1: incremental IC of every documented signal vs C5 (R1, X2, X3; plus the spent top-500 1963-95 window as colour)."""
from scan import *
from scipy.stats import norm
R = pd.read_csv(RD + 'signal_registry.csv').set_index('signal'); cov = pd.read_csv(RD7 + 'signal_coverage.csv').set_index('signal'); U = [s for s in R.index if R.direction.notna()[s] and s in cov.index and cov.c1024[s] >= .35 and cov.c9609[s] >= .35]; ALL = np.concatenate([ERAS[e][1] for e in DEV]); st = {k: (pd.Series(ST[k].values).expanding(60).rank(pct=True).shift(0) > .5).values for k in ('credit', 'infl')}
def f(s):
    x = pnoise(int(s[6:])) if s.startswith('noise ') else S(s); o = inc_ic(x, ALL, split=True); r = dict(signal=s)
    for e in DEV: m, t = tst(o[ERAS[e][1], 0]); r |= {f'inc_{e}': m, f't_{e}': t, f'raw_{e}': tst(o[ERAS[e][1], 1])[0]}
    m, t = tst(o[ALL, 0]); r |= dict(inc=m, t=t, big100=tst(o[ALL, 2])[0], rest=tst(o[ALL, 3])[0])
    for k, v in st.items(): r |= {f'{k}_high': tst(o[ALL[v[ALL]], 0])[0], f'{k}_low': tst(o[ALL[~v[ALL]], 0])[0]}
    return r
if __name__ == '__main__':
    ctl(); F = pd.DataFrame(pmap(f, U + [f'noise {i}' for i in range(120)])); N = F.signal.str.startswith('noise'); P = F[N]; F = F[~N].copy(); p90 = P.t.abs().quantile(.9); F['q'] = bh(2 * norm.sf(F.t.abs())); F['same_sign_eras'] = (F[[f'inc_{e}' for e in DEV]] > 0).sum(axis=1); F['placebo_pct'] = [(P.t < v).mean() for v in F.t]; F['lead'] = (F.t > p90) & (F.q <= .10) & (F.same_sign_eras >= 2)
    F['family'] = 'B1 incremental'; F.sort_values('t', ascending=False).round(5).to_csv(RD + 'ledger_B04_incremental.csv', index=False); print(len(F), 'signals; noise |t| 90th', round(p90, 2), 'sd of noise t', round(P.t.std(), 2), 'mean t of signals', round(F.t.mean(), 2), '| leads', int(F.lead.sum()), 'share beyond placebo 90th', round((F.t > p90).mean(), 3)); print(F.sort_values('t', ascending=False).head(22)[['signal', 'inc_R1', 'inc_X2', 'inc_X3', 't', 'q', 'big100', 'rest', 'credit_high', 'credit_low', 'same_sign_eras', 'lead']].round(4).to_string(index=False)); print('wrong-way worst', F.sort_values('t').head(6)[['signal', 't']].round(2).values.tolist())
