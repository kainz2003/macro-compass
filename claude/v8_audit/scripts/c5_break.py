"""Phase 2: pre-declared attempts to falsify C5. Part A plateau grid (logged configs), part B attribution/robustness/drawdown/tilt."""
from v8lib import *
import statsmodels.api as sm
part = sys.argv[1]; ALL = ('R1', 'X2', 'X3')
def kf(name, col=None):
    q = pickle.load(open(O + '../fac/data/all.pkl', 'rb'))['KF'][name]; t = list(q.values())[0].copy(); t.index = t.index if isinstance(t.index, pd.PeriodIndex) else pd.PeriodIndex(t.index.astype(str).str.replace('-', '').str[:6], freq='M'); t = t[~t.index.duplicated()].apply(pd.to_numeric, errors='coerce'); t = t if t.abs().median().median() < .2 else t / 100; return t.reindex(months + 1)
def gj(a):
    p, v, sec, w = a; P = {'GP': 'GP', 'ROA': 'roaq', 'OP': 'OperProf', 'CBOP': 'CBOperProf'}; V = {'BM': 'BM', 'EP': 'EP', 'SP': 'SP', 'CFP': 'cfp'}; m = sp
    x = S(P[p], 'SP', sec); y = S(V[v], 'SP', sec); c = rank_pct(np.round(np.asarray(x, float) * y, 6), m, SEC if sec else None); return ev(f'{1 - w:.0%} T3 + {w:.0%} {p}x{v}{"" if sec else " raw ranks"}', blend(T3(), c, w=[1 - w, w]), 'P2 plateau', 'cheap profitability') | dict(signal=f'{P[p]};{V[v]}')
if part == 'A':
    J = [(p, v, True, .5) for p in ('GP', 'ROA', 'OP', 'CBOP') for v in ('BM', 'EP', 'SP', 'CFP')] + [('GP', 'BM', True, w) for w in (.1, .25, .4, .6, .75, 1.)] + [('GP', 'BM', False, w) for w in (.25, .5, .75)]
    F = pd.DataFrame(pmap(gj, J, 2)); F.to_csv(RD + 'ledger_P2_plateau.csv', index=False); print(F[['config', 'd_sharpe_R1', 'd_sharpe_X2', 'd_sharpe_X3', 'mean_dsh', 'mean_dact', 'd_maxdd_R1', 'mean_dC5', 'tier']].round(3).to_string(index=False)); sys.exit()
FF = kf('F-F_Research_Data_5_Factors_2x3_CSV'); UMD = kf('F-F_Momentum_Factor_CSV').iloc[:, 0]; res, rob = [], []
for e in ('R1', 'X2', 'X3', 'R2', 'R3'):
    u, tt = ERAS[e]; dT, dC = ref8(e)[0], ref8(e, 'C5')[0]; X = pd.DataFrame(FF.iloc[tt][['Mkt-RF', 'SMB', 'HML', 'RMW', 'CMA']].values, columns=['Mkt', 'SMB', 'HML', 'RMW', 'CMA']); X['UMD'] = UMD.iloc[tt].values; X['EWmCW'] = ewret(u)[tt] - bench(u, tt)
    for n, y in (('C5 minus T3', dC['net'] - dT['net']), ('C5 minus index', dC['net'] - dC['bench']), ('T3 minus index', dT['net'] - dT['bench'])):
        k = X.notna().all(axis=1).values & np.isfinite(y); f = sm.OLS(y[k], sm.add_constant(X[k])).fit(cov_type='HAC', cov_kwds=dict(maxlags=3)); mu = X[k].mean() * 12; res.append(dict(era=e, series=n, mean=y[k].mean() * 12, alpha=f.params['const'] * 12, t=f.tvalues['const'], r2=f.rsquared, value_part=(f.params[['HML', 'CMA']] * mu[['HML', 'CMA']]).sum(), profit_part=f.params['RMW'] * mu['RMW'], other=(f.params[['Mkt', 'SMB', 'UMD', 'EWmCW']] * mu[['Mkt', 'SMB', 'UMD', 'EWmCW']]).sum(), b_HML=f.params['HML'], b_RMW=f.params['RMW'], b_CMA=f.params['CMA']))
F = pd.DataFrame(res); F.round(4).to_csv(RD + 'c5_attribution.csv', index=False); print(F.round(3).to_string(index=False))
sc = {u: (T3(u), C5(u)) for u in ('SP', 'L5', 'MID')}; add = lambda t, e, a, s, dd=np.nan: rob.append(dict(test=t, era=e, d_active=a, d_sharpe=s, d_maxdd=dd))
def cmpr(t, e, **kw): u, tt = ERAS[e]; a, b = met(run(sc[u][0], u, tt, **kw)), met(run(sc[u][1], u, tt, **kw)); add(t, e, b['active'] - a['active'], b['sharpe'] - a['sharpe'], b['maxdd'] - a['maxdd'])
names = {}; link = json.load(open(O6 + 'permno_link_v7.json')); [names.setdefault(int(p), t) for t, p in link.items()]; top = []; PX = pickle.load(open(O + '../P_jb.pkl', 'rb'))['adj'] if True else None
for e in ALL + ('R2', 'R3'):
    u, tt = ERAS[e]; cmpr('base', e); cmpr('cost 10 bp', e, bp=10.); cmpr('cost 0 bp', e, bp=0.); cmpr('delay 1 month', e, delay=1); cmpr('exclude 50 largest', e, drop=rk <= 50)
    for n, kw in (('equal weight', dict(wt='ew')), ('cap 5%', dict(cap_w=.05)), ('cap 10%', dict(cap_w=.1)), ('cap 15%', dict(cap_w=.15))): cmpr(n, e, **kw)
    for s in range(12): cmpr(f'drop sector {SECT[s]}', e, drop=SEC == s)
    A, B = run(sc[u][0], u, tt, keepw=True), run(sc[u][1], u, tt, keepw=True); d = B['net'] - A['net']; con = {}
    for i, t in enumerate(tt):
        dw = B['W'][i] - A['W'][i]; j = np.where(np.abs(dw) > 0)[0]
        for q in j:
            if np.isfinite(FW[t, q]): p = int(permno[slot[t, q]]); con[p] = con.get(p, 0) + dw[q] * (FW[t, q] - B['bench'][i])
    c = pd.Series(con).sort_values(ascending=False) / len(tt) * 12; add('drop top-10 contributors (arithmetic)', e, d.mean() * 12 - c.head(10).sum(), np.nan); add('drop top-10 and bottom-10', e, d.mean() * 12 - c.head(10).sum() - c.tail(10).sum(), np.nan); yr = pd.Series(d).groupby(months[tt].year).sum(); add('drop best year', e, (d.sum() - yr.max()) / (len(tt) - 12) * 12, np.nan); top.append((e, {names.get(p, p): round(v * 100, 2) for p, v in c.head(5).items()}, {names.get(p, p): round(v * 100, 2) for p, v in c.tail(5).items()}, int(yr.idxmax()), round(yr.max() * 100, 1)))
    r5 = pd.Series(d).rolling(60).mean().dropna() * 12; add('share of 5y windows C5 > T3', e, (r5 > 0).mean(), np.nan); p, lo, hi = boot(B['net'], A['net'], f_mean); add('bootstrap 5%', e, lo, np.nan); add('bootstrap 95%', e, hi, np.nan)
    o = [met(run(sc[u][1], u, tt[k:]))['active'] - met(run(sc[u][0], u, tt[k:]))['active'] for k in range(0, 36, 3)]; add('start-date dispersion min', e, min(o), np.nan); add('start-date dispersion max', e, max(o), np.nan)
    if e in ('X2', 'X3'):                                       # execution delay 1-5 days: trades of month-end t done k days later
        PXm = PX[~PX.index.duplicated()]; days = PXm.index; per = days.to_period('M')
        for kd in range(1, 6):
            dl = []
            for D in (A, B):
                adj = np.zeros(len(tt)); prev = None
                for i, t in enumerate(tt):
                    if D['turn'][i] > 0 and i > 0:
                        dd = days[per == months[t] + 1]; base_ = days[days < dd[0]][-1]; r = (PXm.loc[dd[kd - 1]] / PXm.loc[base_] - 1); w0 = np.zeros(NS); w2 = D['W'][i - 1] * (1 + np.nan_to_num(FW[tt[i - 1]])); j = np.where((w2 > 0) & (NXT[tt[i - 1]] >= 0))[0]; w0[NXT[tt[i - 1], j]] = w2[j]; w0 /= w0.sum(); q = np.where(np.abs(D['W'][i] - w0) > 1e-9)[0]; adj[i] = -sum((D['W'][i][k_] - w0[k_]) * (r.get(names.get(int(permno[slot[t, k_]]), ''), np.nan) if np.isfinite(r.get(names.get(int(permno[slot[t, k_]]), ''), np.nan)) else 0) for k_ in q)
                dl.append(D['net'] + adj)
            m1, m2 = [met(dict(net=x, bench=A['bench'], turn=A['turn'], tt=tt)) for x in dl]; add(f'delay {kd} days', e, m2['active'] - m1['active'], m2['sharpe'] - m1['sharpe'], m2['maxdd'] - m1['maxdd']); add(f'C5 active, delay {kd} days', e, m2['active'], m2['sharpe'])
R = pd.DataFrame(rob); R.round(5).to_csv(RD + 'c5_break_tests.csv', index=False); print(R.pivot_table(index='test', columns='era', values='d_active', sort=False)[['R1', 'X2', 'X3', 'R2', 'R3']].round(4).to_string()); [print(x) for x in top]
# f) cheap tilt instead of the new component
bmp, opp = kf('Portfolios_Formed_on_BE-ME_CSV')['Hi 30'], kf('Portfolios_Formed_on_OP_CSV')['Hi 30']; o = []
for e in ALL + ('R2', 'R3'):
    u, tt = ERAS[e]; A, B = ref8(e)[0], ref8(e, 'C5')[0]; tiltc = run(C5c(u), u, tt, q=.3, buf=.1, reb=6)['net'] - .0015 / 12; ff_ = (bmp.values[tt] + opp.values[tt]) / 2 - .0025 / 12; ew = np.nan_to_num(ewret(u)[tt])
    for n, x in (('T3', A['net']), ('C5', B['net']), ('T3 50% + value/profit index tilt 50%', (A['net'] + tiltc) / 2), ('T3 50% + French high-value and high-profit portfolios 50%', (A['net'] + ff_) / 2), ('value/profit index tilt alone', tiltc), ('equal-weight index', ew), ('index', A['bench'])):
        if np.isfinite(x).all(): m = met(dict(net=x, bench=A['bench'], turn=x * 0, tt=tt)); o.append(dict(era=e, line=n, **{k: m[k] for k in ('cagr', 'sharpe', 'maxdd', 'active')}))
F = pd.DataFrame(o); F.round(4).to_csv(RD + 'c5_vs_cheap_tilt.csv', index=False); print(F.pivot_table(index='line', columns='era', values=['sharpe', 'maxdd', 'active'], sort=False).round(3).to_string())
# d) 1996-2009 drawdown anatomy
u, tt = ERAS['R1']; A, B = run(T3(), u, tt, keepw=True), run(C5(), u, tt, keepw=True); out = []
for nm, D in (('T3', A), ('C5', B)): c = np.cumprod(1 + D['net']); pk = np.maximum.accumulate(c); lo = int((c / pk - 1).argmin()); hi = int(c[:lo + 1].argmax()); print(nm, 'peak', months[tt[hi]] + 1, 'trough', months[tt[lo]] + 1, round(c[lo] / c[hi] - 1, 3)); W_ = (hi + 1, lo + 1)
BMr, LEV, VOL, SZ = S('BM'), rank_pct(sig('Leverage'), sp), rank_pct(np.array(tvol()), sp), rank_pct(cap, sp); INT = rank_pct(np.nan_to_num(sig('RD')), sp); MO = rank_pct(sig('Mom12m'), sp)
for nm, (a, b) in (('2000-02 bust', (mi['2000-03'] - tt[0], mi['2002-09'] - tt[0])), ('C5 max drawdown', W_)):
    sec = np.zeros(12); nmn = {}; ch = {}
    for i in range(a, b):
        t = tt[i]; dw = B['W'][i] - A['W'][i]; r = np.nan_to_num(FW[t]); s = np.maximum(SEC[t], 0).astype(int); np.add.at(sec, s, dw * (r - B['bench'][i]))
        for q in np.where(np.abs(dw) > 1e-4)[0]: p = int(permno[slot[t, q]]); nmn[p] = nmn.get(p, 0) + dw[q] * (r[q] - B['bench'][i])
        for k, v in (('book/market', BMr), ('leverage', LEV), ('volatility', VOL), ('size', SZ), ('R&D intensity', INT), ('momentum', MO)): ch[k] = ch.get(k, 0) + np.nansum(dw * np.nan_to_num(v[t], nan=.5)) / (b - a)
    n = pd.Series(nmn).sort_values(); tot = n.sum(); print(nm, 'C5 minus T3 total', round(tot, 3), 'sectors', {SECT[k]: round(sec[k], 3) for k in np.argsort(sec)[:4]}, '| best', {SECT[k]: round(sec[k], 3) for k in np.argsort(-sec)[:3]}); print('   worst names', {names.get(p, p): round(v, 3) for p, v in n.head(6).items()}, 'best', {names.get(p, p): round(v, 3) for p, v in n.tail(4).items()}, 'tilts C5-T3', {k: round(v, 3) for k, v in ch.items()}); out.append(dict(window=nm, total=tot, **{f'sec_{SECT[k]}': sec[k] for k in range(12)}, **ch))
pd.DataFrame(out).round(4).to_csv(RD + 'c5_drawdown.csv', index=False)
