"""3C constructions (33), 3F top-N (30), 3E overlays (10)."""
from cells import *
SC = {'T3': base_score('T3', 'SP'), 'v5-A': base_score('V5A', 'SP'), 'INF': inf_v6('SP')}; t10 = rk <= 10
def sleeve(t, w, b): p = np.where(t10[t], b, 0); return p + (1 - p.sum()) * w / w.sum()
if __name__ == '__main__':
    L = Ledger('3C')
    for n, s in SC.items():
        x10 = np.where(t10, np.nan, s)
        for c, kw in {'cap 5%': dict(cap_w=.05), 'cap 10%': dict(cap_w=.10), 'cap 15%': dict(cap_w=.15), 'equal weight': dict(wt='ew'), 'benchmark tilt': dict(wt='tilt'), 'inverse vol': dict(wt='iv'), 'score-weighted cap': dict(wt='score'), 'sqrt cap': dict(wt='sqrt')}.items(): L.test(f'{n} | {c}', s, 'single-name risk is unrewarded', **kw)
        L.test(f'{n} | ex-top10 book', x10, 'edge outside mega-caps'); L.test(f'{n} | two-sleeve: passive top10 + active 490', x10, 'edge outside mega-caps', post=sleeve); L.test(f'{n} | two-sleeve, active sleeve sqrt-cap', x10, 'edge outside mega-caps', post=sleeve, wt='sqrt')
    L.test('v5-A | cap (uncapped)', SC['v5-A'], 'v5-A reference'); L.test('INF | cap (uncapped)', SC['INF'], 'INF reference'); d = L.save(); print(d[['config', 'sharpe_X2', 'sharpe_X3', 'maxdd_X2', 'maxdd_X3', 'd_active_X2', 'd_active_X3', 'd_sharpe_X2', 'd_sharpe_X3', 'tier']].round(3).to_string(index=False))
    F = Ledger('3F')
    for n, s in SC.items():
        for N in (5, 10, 15, 20, 25, 30, 40, 50, 75, 100): F.test(f'{n} top-{N}', s, 'conviction in the extreme tail', N=N, reb=1, wt='ew')
    d = F.save(); print(d[['config', 'cagr_X2', 'cagr_X3', 'sharpe_X2', 'sharpe_X3', 'maxdd_X2', 'maxdd_X3', 'tier']].round(3).to_string(index=False))
    # overlays on T3 (rest in bills), X2/X3; and on the index 1926-95 / 1963-95 (index overlays were already seen in v6)
    mk = ST.mkt; r_ = (1 + mk).cumprod(); cp = pd.read_pickle(O + '../v6/macro.pkl')['CAPE']; cp.index = cp.index.to_period('M'); cp = cp.dropna(); full = pd.read_pickle(O + 'states.pkl'); lv = (1 + full.mkt).cumprod(); cpi = (1 + full.infl.fillna(0) / 100) ** (1 / 12); last = cp.index[-1]; ext = [p for p in full.index if p > last and p <= full.mkt.last_valid_index()]
    for p in ext: cp[p] = cp[p - 1] * (1 + full.mkt[p] - .0125 / 12) / cpi[p] / 1.03 ** (1 / 12)               # imputed after 2023-10 (labelled): price growth less inflation less 3% real E10 growth
    pc = cp.sort_index().expanding(120).rank(pct=True); al = lambda x: x.reindex(full.index).values; vol6 = full.mkt.rolling(6).std(); tgt = vol6.expanding(60).median(); tr10 = (lv > lv.rolling(10).mean()).astype(float)
    fut = (1 + full.mkt).rolling(12).apply(np.prod, raw=True).shift(-12) - 1; wf = pd.Series(np.nan, full.index); xx = (1 / cp.reindex(full.index))
    for i in range(240, len(full)):
        a, b = xx.values[:i - 12], fut.values[:i - 12]; k = np.isfinite(a) & np.isfinite(b); be = np.polyfit(a[k], b[k], 1) if k.sum() > 120 else (0, .08); s2 = np.nanvar(full.mkt.values[max(0, i - 120):i]) * 12; wf.iloc[i] = np.clip((.5 * np.polyval(be, xx.values[i]) + .5 * np.nanmean(b) - np.nan_to_num(full.rf.values[i]) * 12) / (3 * s2), .5, 1) if np.isfinite(xx.values[i]) else 1
    OV = {'CAPE +/-10%': 1 - .2 * (pc - .5).clip(0), 'CAPE +/-25%': 1 - .5 * (pc - .5).clip(0), 'CAPE full (v6)': 1 - pc.clip(0, 1) * .8 + .2, 'CAPE walk-forward mean-variance': wf, 'vol-managed (cap 1)': (tgt / vol6).clip(.3, 1), 'vol-managed (cap 1.3)': (tgt / vol6).clip(.3, 1.3), 'trend 10m, half out': .5 + .5 * tr10, 'trend 10m, full out': tr10}
    OV['CAPE full (v6)'] = OV['CAPE full (v6)'].clip(0, 1); rows = []
    def ov(net, r, ww):
        ww = np.nan_to_num(ww, nan=1.); return ww * net + (1 - ww) * r - np.abs(np.diff(np.r_[ww[0], ww])) * 3e-4
    pp = full.index
    for n, w in OV.items():
        w = w.reindex(pp)
        for e in ('X2', 'X3', 'index 1926-95', 'index 1996-2009'):
            if e[0] == 'X': D = ref(e)[0]; net, idx = D['net'], months[D['tt']]; rr = rf[D['tt']]
            else: a, b = ('1927-01', '1995-12') if '26' in e else ('1996-01', '2009-12'); idx = pd.period_range(a, b, freq='M'); net = full.mkt.shift(-1).reindex(idx).values; rr = full.rf.shift(-1).reindex(idx).fillna(0).values
            x = ov(net, rr, w.reindex(idx).values); f = lambda y: ((y - rr).mean() / y.std() * 12 ** .5, (np.cumprod(1 + y) / np.maximum.accumulate(np.cumprod(1 + y)) - 1).min(), np.prod(1 + y) ** (12 / len(y)) - 1); a, b = f(x), f(net); mvx = rr + (x - rr) * net.std() / x.std(); rows.append(dict(config=n, window=e, sharpe=a[0], sharpe_base=b[0], cagr=a[2], cagr_base=b[2], maxdd=a[1], maxdd_base=b[1], maxdd_matched_vol=f(mvx)[1], pct_reduced=float((w.reindex(idx) < .99).mean())))
    # drawdown dial and vol dial on the active bet (rest = index)
    for n, mode in (('drawdown dial on active bet', 'dd'), ('active bet scaled by trailing 12m active vol', 'vol')):
        for e in ('X2', 'X3'):
            D, m0 = ref(e); a = pd.Series(D['net'] - D['bench']); c = a.cumsum(); act = (np.where((c - c.cummax()).shift(1).fillna(0) < -.05, .5, 1.) if mode == 'dd' else (a.rolling(12).std().expanding(12).median() / a.rolling(12).std()).shift(1).clip(.4, 1).fillna(1).values); x = D['bench'] + act * a.values; m = met(dict(D, net=x)); rows.append(dict(config=n, window=e, sharpe=m['sharpe'], sharpe_base=m0['sharpe'], cagr=m['cagr'], cagr_base=m0['cagr'], maxdd=m['maxdd'], maxdd_base=m0['maxdd'], pct_reduced=float((act < .99).mean())))
    E = pd.DataFrame(rows); E.round(4).to_csv(RD + 'ledger_3E.csv', index=False); print(E.pivot_table(index='config', columns='window', values=['sharpe', 'maxdd_matched_vol'], sort=False).round(3).to_string()); print(E[E.config == 'CAPE full (v6)'][['window', 'sharpe_base', 'maxdd_base', 'maxdd', 'cagr', 'cagr_base']].round(3).to_string(index=False))
