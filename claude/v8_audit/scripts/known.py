"""Phase 1.4 known-answer tests + Phase 1.2 recomputation of every window under three missing-return policies."""
from v8lib import *
import v8lib, polars as pl
part = sys.argv[1]
if part == 'policy':
    r = []
    for e in ('R1', 'X2', 'X3', 'R4', 'R2', 'R3'):
        u, tt = ERAS[e]; SC = {'T3': (T3(u), {}), 'v5-A': (V5(u), {}), 'C5': (C5(u), {}), 'C1': (blend(T3(u), comp(S('BM', u), S('OperProf', u), u), w=[.7, .3], u=u), {}), 'C3': (V5(u), dict(wt='score'))}
        for p in ('zero', 'drop', 'loss'):
            b = bench(u, tt, fwx(p)); r.append(dict(window=e, policy=p, line='index', **{k: v for k, v in met(dict(net=b, bench=b, turn=b * 0, tt=tt)).items() if k in ('cagr', 'sharpe', 'maxdd', 'active')})); x = ewret(u, fwx(p) if p != 'zero' else np.where(g, np.nan_to_num(FW0), np.nan))[tt]; r.append(dict(window=e, policy=p, line='index EW', **{k: v for k, v in met(dict(net=np.nan_to_num(x), bench=b, turn=b * 0, tt=tt)).items() if k in ('cagr', 'sharpe', 'maxdd', 'active')}))
            for n, (s, kw) in SC.items(): m = met(run(s, u, tt, policy=p, **kw)); r.append(dict(window=e, policy=p, line=n, **{k: m[k] for k in ('cagr', 'sharpe', 'maxdd', 'active')}))
    F = pd.DataFrame(r); F.round(4).to_csv(RD + 'policy_windows.csv', index=False); print(F.pivot_table(index=['window', 'line'], columns='policy', values=['active', 'maxdd', 'sharpe']).round(3).to_string())
    miss = {e: [round(float((UN[ERAS[e][0]][ERAS[e][1]] & ~np.isfinite(X[ERAS[e][1]])).sum() / UN[ERAS[e][0]][ERAS[e][1]].sum()), 4) for X in (FW0, FW)] for e in ('R1', 'X2', 'X3', 'R2', 'R3')}; print('missing share before/after fill', miss)
if part == 'osap':
    z = np.load(O + 'crsp_rec.npz'); P, RT, CP = z['permno'], z['ret'], z['cap']; ym = pd.PeriodIndex(z['ym'], freq='M'); ix = {m.year * 100 + m.month: i for i, m in enumerate(ym)}; pp = {int(p): i for i, p in enumerate(P)}; doc = pd.read_csv(O + 'SignalDoc.csv', encoding='latin1').set_index('Acronym'); q = pl.scan_parquet(O + 'PredictorPortsFull.parquet').filter(pl.col('port') == 'LS'); out = []
    CN = [s for s in ('Mom12m', 'AssetGrowth', 'BM', 'Accruals', 'NOA', 'InvestPPEInv', 'GP', 'ShareIss1Y', 'SP', 'MomSeason', 'High52', 'LRreversal') if s in doc.index]; sch = pl.scan_parquet(O + 'Predictors.parquet').collect_schema().names()
    for s in [x for x in CN if x in sch]:
        dd = doc.loc[s]; d = pl.scan_parquet(O + 'Predictors.parquet').select(['permno', 'yyyymm', s]).filter((pl.col('yyyymm') >= 196301) & pl.col(s).is_not_null() & pl.col(s).is_not_nan()).collect().to_pandas(); qn = float(dd['LS Quantile']) if np.isfinite(float(dd['LS Quantile'])) else .2; pub = q.filter(pl.col('signalname') == s).collect().to_pandas(); pub = pd.Series(pub.ret.values / 100, index=pd.PeriodIndex(pub.date, freq='M')); pd_ = int(dd['Portfolio Period']) if np.isfinite(float(dd['Portfolio Period'])) else 1; mine = {}; memb = None
        for m, h in d.groupby('yyyymm'):
            t = ix.get(int(m)); 
            if t is None or t + 1 >= len(ym): continue
            j = np.array([pp.get(int(p), -1) for p in h.permno]); v = h[s].values[j >= 0]; j = j[j >= 0]
            if memb is None or pd_ == 1 or (int(m) % 100 - int(np.nan_to_num(float(dd['Start Month']), nan=6)) + 12) % pd_ == 0: lo, hi = np.quantile(v, [qn, 1 - qn]); memb = (j[v <= lo], j[v >= hi])
            vw = lambda q_: (lambda w_, r_: np.nansum(w_ * r_) / np.nansum(np.where(np.isfinite(r_), w_, np.nan)))(CP[t, q_], RT[t + 1, q_]) if dd['Stock Weight'] == 'VW' else np.nanmean(RT[t + 1, q_]); a, b = vw(memb[1]), vw(memb[0]); mine[ym[t + 1]] = (a - b) * float(dd.Sign)
        x = pd.concat([pd.Series(mine), pub], axis=1, keys=['mine', 'pub']).dropna().loc['1965':'2023']; out.append(dict(signal=s, weight=dd['Stock Weight'], quantile=qn, filter=str(dd['Filter'])[:40], quantile_filter=str(dd['Quantile Filter']), n=len(x), corr=x.mine.corr(x['pub']), mean_mine=x.mine.mean() * 100, mean_pub=x['pub'].mean() * 100))
    F = pd.DataFrame(out).sort_values('corr', ascending=False); F.round(4).to_csv(RD + 'known_osap_ls.csv', index=False); print(F.round(3).to_string(index=False))
if part == 'sanity':
    tr_ = pickle.load(open(O + 'track.pkl', 'rb')) if os.path.exists(O + 'track.pkl') else None; q = pd.read_pickle(os.path.expanduser('~/.cache/macro-compass/hist/study/sp500tr.pkl')); q = q.iloc[:, 0] if isinstance(q, pd.DataFrame) else q; q = q.dropna(); q.index = pd.DatetimeIndex(q.index).tz_localize(None) if getattr(q.index, 'tz', None) is not None else pd.DatetimeIndex(q.index); q = q.groupby(q.index.to_period('M')).last().pct_change(); T_ = tr('1996-01', '2025-10'); b = pd.Series(bench('SP', T_), index=months[T_] + 1); x = pd.concat([b, q], axis=1, keys=['b', 'q']).dropna(); y = x.groupby(x.index.year).apply(lambda v: v.b.corr(v.q) if len(v) > 5 else np.nan); print('S&P rebuild vs SP500TR: full corr', round(x.b.corr(x.q), 5), 'worst year', y.idxmin(), round(y.min(), 4), 'max monthly gap bp', round((x.b - x.q).abs().max() * 1e4, 1), 'annual gap', round((x.b - x.q).mean() * 12, 4))
    rng = np.random.default_rng(0); r = []
    for e in DEV + ('R2', 'R3'):
        u, tt = ERAS[e]; T = T3(u); C = C5(u); bT, iT = bsic(T, u, tt); bC, iC = bsic(C, u, tt); se = lambda i: np.nanstd(i) / np.sqrt(np.isfinite(i).sum())
        rnd = [met(run(np.where(np.isfinite(T), rng.random(T.shape), np.nan), u, tt, reb=3))['active'] for _ in range(25)]; sh = []
        for _ in range(10):
            Y_ = np.array(FW)
            for t in tt: k = np.where(UN[u][t] & np.isfinite(FW[t]))[0]; Y_[t, k] = rng.permutation(FW[t, k])
            sh.append(np.nanmean(bsic(C, u, tt, Y_)[1]))
        L12 = lagk(C, 12); Ts = lagk(T, 12); r.append(dict(window=e, random_active=np.mean(rnd), random_se=np.std(rnd) / 5, ic_T3=np.nanmean(iT), ic_C5=np.nanmean(iC), ic_C5_se=se(iC), ic_shuffled=np.mean(sh), ic_C5_lag12=np.nanmean(bsic(L12, u, tt)[1]), ic_T3_lag12=np.nanmean(bsic(Ts, u, tt)[1]), active_0bp=met(run(C, u, tt, bp=0))['active'], active_3bp=met(run(C, u, tt))['active'], active_10bp=met(run(C, u, tt, bp=10))['active'], ic_perfect=np.nanmean(bsic(FW, u, tt)[1]), active_perfect=met(run(np.where(UN[u], rank_pct(FW, UN[u]), np.nan), u, tt, reb=1))['active']))
    F = pd.DataFrame(r); F.round(5).to_csv(RD + 'known_sanity.csv', index=False); print(F.round(4).T.to_string())
