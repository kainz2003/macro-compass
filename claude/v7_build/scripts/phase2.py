"""Phase 2 diagnosis (0 configurations): corrected lines, factor attribution by era/year, residual alpha location, dot-com gap, crash anatomy."""
from v7lib import *
KF = pickle.load(open(O + '../fac/data/all.pkl', 'rb'))['KF']; G = lambda k: list(KF[k].values())[0].copy()
f5 = G('F-F_Research_Data_5_Factors_2x3_CSV'); mo = G('F-F_Momentum_Factor_CSV'); va = G('Portfolios_Formed_on_VAR_CSV')
for x in (f5, mo, va): x.index = pd.PeriodIndex(x.index, freq='M')
sc = lambda x: x / 100 if x.abs().max().max() > 2 else x
f5, mo, va = sc(f5), sc(mo), sc(va); FX = f5[['Mkt-RF', 'SMB', 'HML', 'RMW', 'CMA']].join(mo.iloc[:, 0].rename('MOM')); FX['LVOL'] = va['Lo 20'] - va['Hi 20']; FX = FX.shift(-1).reindex(months)
rows, att, yr, loc, ser = [], [], [], [], {}
for e in ('R1', 'X2', 'X3'):
    u, tt = ERAS[e]; EW = ewret(u)[tt]
    for nm, w, kw in (('T3', 'T3', {}), ('v5-A', 'V5A', {}), ('v4 EW', 'T3', dict(wt='ew', reb=1, buf=0)), ('T3 proxy', 'T3p', {}), ('v5-A proxy', 'V5Ap', {})):
        s = base_score(w, u); D = run(s, u, tt, keepw=True, **kw); m = met(D); b, ic = bsic(s, u, tt); ser[nm, e] = D; bm = met(dict(D, net=D['bench'])); rows.append(dict(line=nm, era=e, **m, buy_sell=b, ic=ic, bench_cagr=bm['cagr'], bench_sharpe=bm['sharpe'], bench_maxdd=bm['maxdd']))
        a = pd.Series(D['net'] - D['bench'], index=months[tt]); X = FX.reindex(a.index).copy(); X['EWmCW'] = EW - D['bench']; k = X.notna().all(axis=1); A = np.c_[np.ones(k.sum()), X[k].values]; y = a[k].values; be, *_ = np.linalg.lstsq(A, y, rcond=None); u_ = y - A @ be; se = np.sqrt(np.diag(np.linalg.inv(A.T @ A) * u_.var(ddof=0) * len(y) / (len(y) - A.shape[1])))
        att.append(dict(line=nm, era=e, active=y.mean() * 12, alpha=be[0] * 12, alpha_t=be[0] / se[0], R2=1 - u_.var() / y.var(), **{f'{c}_contr': be[i + 1] * X[k][c].mean() * 12 for i, c in enumerate(X)}, **{f'{c}_b': be[i + 1] for i, c in enumerate(X)}))
        if nm in ('T3', 'v5-A'):
            for y_, q in a.groupby(a.index.year): yr.append(dict(line=nm, year=y_, active=q.sum()))
            ac = np.zeros((12, 3)); wa = np.zeros((12, 3))                    # Brinson-like selection contribution by sector x size bucket (vs sector-bucket cap return)
            for i, t in enumerate(tt):
                m_ = UN[u][t] & np.isfinite(cap[t]); b_ = np.where(m_, cap[t], 0); b_ /= b_.sum(); x = np.nan_to_num(fw[t]); bk = np.digitize(rk[t], [51, 201]); wt_ = D['W'][i]; wt_ = wt_ / wt_.sum()
                for s_ in range(12):
                    for z_ in range(3):
                        j = m_ & (SEC[t] == s_) & (bk == z_)
                        if j.any() and b_[j].sum() > 0: ac[s_, z_] += ((wt_[j] - b_[j]) * (x[j] - (b_ * x).sum())).sum(); wa[s_, z_] += (wt_[j] - b_[j]).sum()
            for s_ in range(12):
                for z_ in range(3): loc.append(dict(line=nm, era=e, sector=SECT[s_], bucket=['top50', '51-200', '201+'][z_], contr=ac[s_, z_] / len(tt) * 12, act_w=wa[s_, z_] / len(tt)))
R, A, Y, Lc = map(pd.DataFrame, (rows, att, yr, loc)); R.round(4).to_csv(RD + 'p2_lines.csv', index=False); A.round(4).to_csv(RD + 'p2_attribution.csv', index=False); Y.round(4).to_csv(RD + 'p2_years.csv', index=False); Lc.round(5).to_csv(RD + 'p2_location.csv', index=False)
print(R[['line', 'era', 'cagr', 'bench_cagr', 'sharpe', 'bench_sharpe', 'maxdd', 'bench_maxdd', 'active', 'ir', 'buy_sell', 'ic']].round(3).to_string(index=False))
print(A[A.line.isin(['T3', 'v5-A'])][['line', 'era', 'active', 'alpha', 'alpha_t', 'R2'] + [c for c in A if c.endswith('_contr')]].round(3).to_string(index=False))
print('selection contribution by bucket\n', Lc[Lc.line == 'T3'].pivot_table(index='bucket', columns='era', values='contr', aggfunc='sum').round(3).to_string()); print(Lc[Lc.line == 'T3'].pivot_table(index='sector', columns='era', values='contr', aggfunc='sum').round(3).T.to_string())
# dot-com gap v5-A vs T3
names = {int(v): k for k, v in json.load(open(O6 + 'permno_link_v7.json')).items()}; u, tt = ERAS['R1']
def gap(a, b):
    r = {}; sec = np.zeros(12)
    for i, t in enumerate(tt):
        if not (mi[a] <= t <= mi[b]): continue
        d = ser['v5-A', 'R1']['W'][i] / ser['v5-A', 'R1']['W'][i].sum() - ser['T3', 'R1']['W'][i] / ser['T3', 'R1']['W'][i].sum(); c = d * np.nan_to_num(fw[t]); 
        for s in np.where(d != 0)[0]: p = int(permno[slot[t, s]]); r[p] = r.get(p, 0) + c[s]; sec[SEC[t, s]] += c[s]
    x = pd.Series(r).sort_values(); return x, pd.Series(sec, SECT).round(3)
x, s = gap('2000-02', '2002-08'); print('dot-com v5-A minus T3 sum', round(x.sum(), 3), 'worst', {names.get(p, p): round(v, 3) for p, v in x.head(6).items()}, 'best', {names.get(p, p): round(v, 3) for p, v in x.tail(5).items()}, 'sectors', s[s.abs() > .01].to_dict())
# ROA IC by CAPE tercile and sector-relative vs universe-wide
cp = ST.cape.values; q = pd.Series(cp).expanding(60).rank(pct=True).values; out = []
for e in ('R1', 'X2', 'X3'):
    u, tt = ERAS[e]
    for nm, ind in (('sector-relative', True), ('universe-wide', False)):
        r = rnk('roaq', u, ind); ics = np.array([bsic(r, u, [t])[1] if np.isfinite(r[t]).sum() > 50 else np.nan for t in tt]); hi = q[tt] > .9; out.append((e, nm, round(np.nanmean(ics), 4), 'CAPE>90pct', round(np.nanmean(ics[hi]), 4) if hi.any() else None, 'else', round(np.nanmean(ics[~hi]), 4) if (~hi).any() else None, round(hi.mean(), 2)))
print(*out, sep='\n')
# crash anatomy
for nm in ('T3', 'v5-A'):
    for lab, a, b, e in (('dotcom', '2000-08', '2002-08', 'R1'), ('gfc', '2007-10', '2009-01', 'R1'), ('2020', '2020-01', '2020-02', 'X3'), ('2022', '2021-12', '2022-08', 'X3')):
        D = ser[nm, e]; k = [i for i, t in enumerate(D['tt']) if mi[a] <= t <= mi[b]]; cm = lambda v: np.prod(1 + v[k]) - 1; mg = sum((D['W'][i] / D['W'][i].sum() * np.nan_to_num(fw[D['tt'][i]]))[rk[D['tt'][i]] <= 10].sum() for i in k); allc = D['net'][k].sum(); mx = np.mean([(D['W'][i] / D['W'][i].sum()).max() for i in k])
        print(nm, lab, 'line', round(cm(D['net']), 3), 'index', round(cm(D['bench']), 3), 'mega-cap(top10) share of sum', round(mg / allc, 2), 'avg largest weight', round(mx, 3))
mw = {(nm, e): (round(float(np.mean([(w / w.sum()).max() for w in ser[nm, e]['W']])), 3), round(float(np.max([(w / w.sum()).max() for w in ser[nm, e]['W']])), 3)) for nm in ('T3', 'v5-A') for e in ('R1', 'X2', 'X3')}; print('avg/max single weight', mw); pickle.dump({k: {a: v[a] for a in ('net', 'bench', 'turn', 'tt')} for k, v in ser.items()}, open(O + 'p2_ser.pkl', 'wb'))
