"""Frozen v8 leads, written for any universe u. Returns (score, engine kwargs)."""
from v8lib import *
if os.environ.get('V7_DIR'): UN['SML'] = g & (rk > 1500) & (rk <= 3000); ERAS['H3'] = ('SML', tr('1996-01', '2024-11'))
ERAS['H2'] = ('MID', tr('1963-07', '1995-12'))
rk_ = lambda x, u: rank_pct(np.asarray(x, np.float64), UN[u], SEC)
def tilt(a, b, w, u): w = np.broadcast_to(np.asarray(w, float), (NT,))[:, None]; return rank_pct(np.round(np.where(np.isfinite(a), (1 - w) * a + w * np.nan_to_num(b, nan=.5), np.nan), 6), UN[u])
def band(d):
    def post(t, w, b): s = np.maximum(SEC[t], 0).astype(int); bs = np.bincount(s, b, 12); w = w / w.sum(); ws = np.bincount(s, w, 12); tg = np.where(ws > 0, np.clip(ws, np.maximum(bs - d, 0), bs + d), 0); tg /= tg.sum(); return w * (tg / np.where(ws > 0, ws, 1))[s]
    return post
def CB30(u): return blend(T3(u), comp(S('CBOperProf', u), S('BM', u), u), w=[.7, .3], u=u)
def lead(n, u):
    if n == 'C5': return C5(u), {}
    if n == 'L1': return CB30(u), (dict(N=40) if u == 'SP' else dict(q=.08, buf=.08))                    # 40 of about 500 names = 8%
    if n == 'L2': return tilt(C5(u), 1 - rk_(sig('BetaFP'), u), .2, u) if u != 'SP' else blend(C5(), 1 - rk_(sig('BetaFP'), u), w=[.8, .2]), dict(post=band(.05), cap_w=.1)
    if n == 'L3':
        d = rank_pct(mean_rank([S('IdioVol3F', u)] + [1 - rk_(sig(s), u) for s in ('BetaFP', 'BookLeverage', 'VarCF')], 2), UN[u]); q = pd.Series(ST['credit'].values).expanding(60).rank(pct=True).values; return tilt(CB30(u), d, np.where(np.nan_to_num(q) > .7, .4, 0.), u), {}
    if n == 'L4':
        v = sig('IdioVolCAPM') * direction('IdioVolCAPM'); H = [v]
        for _ in range(4): H.append(lagk(H[-1], 12))
        H = np.stack(H); z_ = np.where(np.isfinite(H).sum(0) >= 3, (v - np.nanmean(H, 0)) / np.nanstd(H, 0), np.nan); return blend(T3(u), rk_(z_, u), w=[.7, .3], u=u), {}
    if n == 'L5': r = lambda x: 1 + np.nan_to_num(x); r3 = r(rt) * r(lagk(rt, 1)) * r(lagk(rt, 2)) - 1; s = C5(u); return np.where(r3 < -.25, s * .3, s), {}
NM = dict(C5='C5 (reference)', L1='T3 70% + cash profitability x B/M 30%, 40 names', L2='C5 80% + low beta 20%, sectors +/-5%, 10% cap', L3='T3/cash-profit blend, 40% safety when credit spreads are wide', L4='T3 70% + volatility vs own 5-year history 30%', L5='C5, demote names down more than 25% in 3 months')
if __name__ == '__main__':
    want = dict(L1='CB30 top-40', L2='C5 + 20% low beta, sector +/-5% and 10% cap', L3='CB30 + 40% safety when credit spread high', L4='IdioVolCAPM vs own 5y history 30% + T3', L5='C5 exit names down >25% in 3m'); import glob; F = pd.concat([pd.read_csv(f) for f in glob.glob(RD + 'ledger_*.csv')]).set_index('config')
    def f(n): s, kw = lead(n, 'SP'); r = ev(want[n], s, 'frozen', '', bs=False, **kw); return n, [(r[f'sharpe_{e}'], float(F.loc[want[n], f'sharpe_{e}'])) for e in DEV]
    for n, x in pmap(f, list(want)): assert all(abs(a - b) < 6e-4 for a, b in x), (n, x); print(n, 'reproduces development rows', x)
