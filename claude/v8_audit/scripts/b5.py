"""Part B2: automated XBRL ratio library. Direction learned walk-forward (sign of past incremental IC only, >= 24 months). Placebo: same ratio with firms permuted."""
from scan import *
from scipy.stats import norm
from itertools import combinations
H = os.path.expanduser('~/.cache/macro-compass/hist/study/'); link = json.load(open(O6 + 'permno_link_v7.json')); T0 = mi['2009-04']; TT = np.arange(mi['2012-01'], mi['2024-11'] + 1); EE = {'X2': ERAS['X2'][1][18:], 'X3': ERAS['X3'][1]}
def panel():
    p = O8 + 'xbrl.pkl'
    if os.path.exists(p): return pickle.load(open(p, 'rb'))
    D = pd.concat([pd.read_pickle(H + f'{t}.pkl.gz')[['date', 'ticker', 'item', 'value']] for t in ('pit_table', 'pit_extra', 'pit_more')]).drop_duplicates(['date', 'ticker', 'item']); out = {}
    for it in ('revenue', 'gross_profit', 'operating_income', 'net_income', 'ocf', 'capex', 'rnd', 'assets', 'debt_combined', 'cash', 'equity', 'dividends', 'buybacks', 'receivables', 'inventory', 'payables', 'liabilities', 'shares_outstanding'):
        W = D[D['item'] == it].pivot(index='date', columns='ticker', values='value'); W.index = W.index.to_period('M'); o = np.full(slot.shape, np.nan, np.float64); col = {}
        for j, tk in enumerate(W.columns):
            if tk in link: col.setdefault(int(np.searchsorted(permno, link[tk])), []).append(j)
        V = W.values
        for r, m in enumerate(W.index):
            if str(m) in mi:
                t = mi[str(m)]
                for q in np.where(sp[t])[0]:
                    for j in col.get(slot[t, q], []):
                        if np.isfinite(V[r, j]): o[t, q] = V[r, j]
        out[it] = o
    out['sga'] = np.where(np.isfinite(out['gross_profit']) & np.isfinite(out['operating_income']), out['gross_profit'] - out['operating_income'] - np.nan_to_num(out['rnd']), np.nan); out['market_cap'] = np.where(sp, cap, np.nan).astype(float); pickle.dump(out, open(p, 'wb')); return out
IT = ['revenue', 'gross_profit', 'operating_income', 'net_income', 'ocf', 'capex', 'rnd', 'sga', 'assets', 'debt_combined', 'cash', 'equity', 'market_cap', 'dividends', 'buybacks', 'receivables', 'inventory', 'payables']; DEN = ['revenue', 'assets', 'market_cap', 'equity', 'gross_profit', 'sga', 'capex', 'payables', 'receivables', 'inventory', 'debt_combined', 'cash', 'rnd', 'dividends', 'buybacks', 'operating_income', 'net_income', 'ocf']
P = None
def f(a):
    global P
    n, d, k, sh = a; P = P or panel(); x = np.where(P[d] > 0, P[n] / np.where(P[d] > 0, P[d], 1), np.nan)
    if k in ('chg', 'acc'): y = x - lagk(x, 12); x = y - lagk(y, 12) if k == 'acc' else y
    if k == 'ownz':
        L_ = [x]; 
        for _ in range(4): L_.append(lagk(L_[-1], 12))
        L_ = np.stack(L_); x = np.where(np.isfinite(L_).sum(0) >= 3, (x - np.nanmean(L_, 0)) / np.maximum(np.nanstd(L_, 0), 1e-9), np.nan)
    r = R_(np.where(sp, x, np.nan))
    if sh:                                                           # firm-permuted placebo, persistent within sector
        rng = np.random.default_rng(sh); pm = rng.standard_normal(len(permno)); z_ = np.full(r.shape, np.nan, np.float32)
        for t in range(T0, NT):
            for s in range(12):
                k_ = np.where(np.isfinite(r[t]) & (SEC[t] == s))[0]
                if len(k_) > 5: z_[t, k_[np.argsort(pm[slot[t, k_]])]] = np.sort(r[t, k_])
        r = z_
    ic = inc_ic(r, np.arange(T0, mi['2024-11'] + 1))[:, 0]; c = pd.Series(ic).expanding(24).mean().shift(2).values; sg = np.sign(c) * ic; o = dict(ratio=f'{n}/{d}', transform=k, placebo=bool(sh), coverage=round(float(np.isfinite(r[TT][sp[TT]]).mean()), 3), sign_now=float(np.sign(c[TT[-1]])))
    for e, tt in EE.items(): m, t = tst(sg[tt]); o |= {f'inc_{e}': m, f't_{e}': t}
    o['inc'], o['t'] = tst(sg[TT]); o['t_fixed_sign'] = tst(ic[TT])[1]; return o
if __name__ == '__main__':
    panel(); PR = []
    for i, n in enumerate(IT):
        for d in IT[i + 1:]: a, b = (n, d) if DEN.index(d) < DEN.index(n) else (d, n); PR.append((a, b))
    PR = [p for p in PR if p != ('dividends', 'buybacks')][:145]; J = [(a, b, k, 0) for a, b in PR for k in ('lvl', 'chg', 'acc', 'ownz')]; q = int(sys.argv[1]); n = len(J); J2 = [(a, b, k, 7 + i) for i, (a, b, k, _) in enumerate(J) if i % 5 == 0]; F = pd.DataFrame(pmap(f, J + J2, 4)); PL = F[F.placebo & (F.coverage > .35)]; F = F[~F.placebo].copy(); F['usable'] = F.coverage >= .35; G = F[F.usable].copy(); p90 = PL.t.quantile(.9); G['q'] = bh(norm.sf(G.t)); G['placebo_pct'] = [(PL.t < v).mean() for v in G.t]; G['lead'] = (G.t > p90) & (G.q <= .10) & (G.inc_X2 > 0) & (G.inc_X3 > 0); F = F.join(G[['q', 'placebo_pct', 'lead']]); F['family'] = 'B2 ratios'
    F.sort_values('t', ascending=False).round(5).to_csv(RD + 'ledger_B05_ratios.csv', index=False); PL.round(5).to_csv(RD + 'placebo_ratios.csv', index=False); print(len(F), 'ratios,', int(F.usable.sum()), 'usable | placebo t: mean', round(PL.t.mean(), 2), 'sd', round(PL.t.std(), 2), '90th', round(p90, 2), '| real t: mean', round(G.t.mean(), 2), 'share above placebo 90th', round((G.t > p90).mean(), 3), 'leads', int(G.lead.sum())); print(G.groupby('transform').t.agg(['mean', 'size', lambda x: (x > p90).mean()]).round(2).to_string()); print(G.sort_values('t', ascending=False).head(20)[['ratio', 'transform', 'coverage', 'sign_now', 'inc_X2', 'inc_X3', 't', 'q', 'placebo_pct', 'lead']].round(4).to_string(index=False))
