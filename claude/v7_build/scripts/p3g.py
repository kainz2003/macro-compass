"""3G: confidence measures, calibration, sizing rules, variable gross/N, sector and factor weights, meta-allocation, optimizer; random-confidence placebo.
Base book: v5-A, cap weight, 10% name cap (fixed baseline). Everything walk-forward; regime inputs lag the 1-month label."""
from cells import *
from sklearn.linear_model import LogisticRegression
from sklearn.isotonic import IsotonicRegression
S5, S3, SI = base_score('V5A', 'SP'), base_score('T3', 'SP'), inf_v6('SP'); T0 = mi['1996-01']; KW = dict(cap_w=.10)
# ---- confidence measures
parts = np.stack(list(core_parts('SP', True).values())); hist = np.stack([lagk(S5, 0)] + [None] * 0); cur = S5.copy(); H = [S5]
for k in range(11): cur = lagk(cur, 1); H.append(cur)
H = np.stack(H); n_ = np.isfinite(H).sum(0)
raw = {'magnitude': mean_rank(list(parts), 3), 'score rank': S5, 'stability': np.where(n_ >= 6, np.nanmean(np.where(np.isfinite(H), H > .8, np.nan), 0), np.nan), 'low rank volatility': np.where(n_ >= 6, -np.nanstd(H, 0), np.nan),
       'scorer agreement': np.where(np.isfinite(S5), (S5 > .9) * 1. + (np.nan_to_num(S3) > .9) + (np.nan_to_num(SI) > .9), np.nan) + .01 * np.nan_to_num(S5), 'component agreement': np.where(np.isfinite(S5), -np.nanstd(parts, 0), np.nan)}
vr, szr = rank_pct(np.array(tvol()), sp), rank_pct(cap, sp); Y1 = np.where(sp & np.isfinite(fw), fw, np.nan); bm = np.array([np.nansum(np.where(sp[t], cap[t], 0) * np.nan_to_num(fw[t])) / max(np.nansum(np.where(sp[t], cap[t], 0)), 1e-9) for t in range(NT)]); Z3 = fwdk(3); b3 = np.array([np.prod(1 + bm[t:t + 3]) - 1 for t in range(NT)]); lab = np.where(np.isfinite(Z3) & sp, (Z3 > b3[:, None]) * 1., np.nan)
ic_s = np.full((NT, 12), np.nan)
y1 = Y('SP', 1)
for t in range(T0, NT):
    for s in range(12):
        k = sp[t] & (SEC[t] == s) & np.isfinite(S5[t]) & np.isfinite(y1[t]); ic_s[t, s] = np.corrcoef(pd.Series(S5[t, k]).rank(), pd.Series(y1[t, k]).rank())[0, 1] if k.sum() >= 8 else np.nan
ics = pd.DataFrame(ic_s).shift(1); ric = ics.rolling(36, min_periods=18).mean(); pool = ric.mean(axis=1); sic = ric.mul(.3).add(pool * .7, axis=0).values          # sector IC, shrunk 70% to pooled
X = np.stack([np.nan_to_num(v, nan=.5) for v in (S5, S3, SI, rank_pct(raw['stability'], sp), rank_pct(raw['component agreement'], sp), vr, szr, vr * S5)] + [np.nan_to_num(np.take_along_axis(np.nan_to_num(sic), np.maximum(SEC, 0).astype(int), 1)) * 10], -1)
plog, piso = np.full(slot.shape, np.nan), np.full(slot.shape, np.nan)
for y in range(2002, 2026):
    a, b = mi[f'{y}-01'], min(mi.get(f'{y}-12', NT - 1), NT - 1); tr_ = np.arange(T0, a - 3); m = np.isfinite(lab[tr_]) & np.isfinite(S5[tr_]); lr = LogisticRegression(C=.05, max_iter=300).fit(X[tr_][m], lab[tr_][m]); iso = IsotonicRegression(out_of_bounds='clip').fit(S5[tr_][m], lab[tr_][m])
    for t in range(a, b + 1): k = np.isfinite(S5[t]); plog[t, k] = lr.predict_proba(X[t, k])[:, 1]; piso[t, k] = iso.predict(S5[t, k])
raw['calibrated logistic'] = plog; raw['calibrated isotonic'] = piso + 1e-6 * np.nan_to_num(S5)
CAL, CONF = [], []
for e in ('X2', 'X3'):
    tt = ERAS[e][1]; m = np.isfinite(plog[tt]) & np.isfinite(lab[tt]); o = lab[tt][m]
    for n, p in (('logistic', plog[tt][m]), ('isotonic', piso[tt][m])):
        q = pd.qcut(pd.Series(p).rank(method='first'), 10, labels=False); base = o.mean(); CAL += [dict(era=e, model=n, decile=int(d) + 1, predicted=p[q == d].mean(), realized=o[q == d].mean(), brier=((p - o) ** 2).mean(), brier_const=((base - o) ** 2).mean()) for d in range(10)]
    pr = np.where(np.isfinite(S5), S5 > .8, False)
    for n, c in raw.items():
        g3 = [[], [], []]; h3 = [[], [], []]
        for t in tt:
            k = np.where(pr[t] & np.isfinite(c[t]) & np.isfinite(fw[t]))[0]
            if len(k) < 30: continue
            r = pd.Series(c[t, k]).rank(pct=True, method='first').values; b = np.minimum((r * 3).astype(int), 2)
            for j in range(3): v = fw[t, k[b == j]] - bm[t]; g3[j].append(v.mean()); h3[j].append((v > 0).mean())
        CONF.append(dict(era=e, measure=n, low=np.mean(g3[0]) * 12, mid=np.mean(g3[1]) * 12, high=np.mean(g3[2]) * 12, high_minus_low=(np.mean(g3[2]) - np.mean(g3[0])) * 12, t=(lambda d: d.mean() / d.std() * len(d) ** .5)(np.array(g3[2]) - np.array(g3[0])), hit_low=np.mean(h3[0]), hit_high=np.mean(h3[2])))
CAL, CONF = pd.DataFrame(CAL), pd.DataFrame(CONF); CAL.round(4).to_csv(RD + 'p3g_calibration.csv', index=False); CONF.round(4).to_csv(RD + 'p3g_confidence_test.csv', index=False)
print(CAL.groupby(['era', 'model'])[['brier', 'brier_const']].first().round(5).to_string()); print(CAL.pivot_table(index=['era', 'model'], columns='decile', values='realized').round(3).to_string()); print(CONF[['era', 'measure', 'low', 'high', 'high_minus_low', 't', 'hit_low', 'hit_high']].round(3).to_string(index=False))
# ---- sizing rules on the selected book: c = percentile of confidence inside the book
v = np.array(tvol()); v = np.where(np.isfinite(v), v, np.nanmedian(np.where(sp, v, np.nan), 1)[:, None])
def rule(c, kind, f=None):
    def post(t, w, b):
        j = np.where(w > 0)[0]; x = c[t, j]; r = pd.Series(np.where(np.isfinite(x), x, np.nanmedian(x) if np.isfinite(x).any() else .5)).rank(pct=True, method='average').values; o = w.copy()
        if kind == 'linear': o[j] *= .5 + r
        elif kind == 'capped exp': o[j] *= np.clip(np.exp(1.39 * (2 * r - 1)), .5, 2)
        elif kind == 'double-down': o[j] *= np.where(r > .9, 2., np.where(r <= .1, .5, 1.))
        elif kind == 'risk budget': o[j] = (.5 + r) / v[t, j]
        else: ed = np.maximum(r - .3, 0) / v[t, j] ** 2; o[j] = (1 - 2 * f) * w[j] / w[j].sum() + 2 * f * ed / ed.sum()
        return o / o.sum()
    return post
L = Ledger('3G'); L.test('BASE v5-A cap 10% (fixed)', S5, 'fixed-weight baseline', **KW); RU = [('linear', None), ('capped exp', None), ('double-down', None), ('risk budget', None), ('kelly 0.10', .1), ('kelly 0.25', .25)]
for n, c in raw.items():
    for k, f in RU: L.test(f'size by {n} | {k}', S5, 'bet more where the model is more reliable', post=rule(c, k, f), **KW)
# random-confidence placebo (not counted): persistent noise through the same machinery
rng = np.random.default_rng(5); PL = []
def noise(rng, rho=.95):
    o = np.full(slot.shape, np.nan, np.float32); f = rng.standard_normal(len(permno)).astype(np.float32)
    for t in range(NT): f = rho * f + (1 - rho ** 2) ** .5 * rng.standard_normal(len(permno)).astype(np.float32); o[t] = np.where(g[t], f[np.maximum(slot[t], 0)], np.nan)
    return o
for i in range(40):
    z0 = noise(rng)
    for k, f in RU:
        r = {}
        for e in ('X2', 'X3'): u, tt = ERAS[e]; r[e] = met(run(S5, u, tt, post=rule(z0, k, f), **KW))['sharpe']
        PL.append(dict(rule=k, **r))
PL = pd.DataFrame(PL); PL.round(4).to_csv(RD + 'p3g_random_confidence.csv', index=False)
# ---- market-level confidence
tot = pd.Series(np.nanmean(ic_s, 1)).shift(1).rolling(36, min_periods=18).mean(); hit = pd.Series([np.nanmean(np.where((S5[t] > .8), fw[t] > bm[t], np.nan)) if sp[t].any() else np.nan for t in range(NT)]).shift(1).rolling(12).mean(); spr = pd.Series(pickle.load(open(O + 'gates.pkl', 'rb'))['score spread'])
def q01(x): x = pd.Series(np.where(np.arange(NT) >= T0, x, np.nan)); return x.expanding(36).rank(pct=True).fillna(.5).values
RG = {'rolling IC': q01(tot), 'score spread': q01(spr), 'hit rate': q01(hit)}
for n, c in RG.items():
    for lo in (.5, 0.): L.test(f'active share by {n}, floor {lo}', S5, 'more active risk when the model works', active=np.clip(lo + (1 - lo) * 1.5 * c, lo, 1), **KW)
    L.test(f'variable N 10-40 by {n}', S5, 'concentrate when confident', N=np.round(40 - 30 * c).astype(int), wt='ew', cap_w=.10, reb=3)
# ---- sector tilts by shrunk IC / spread
sps = np.full((NT, 12), np.nan)
for t in range(T0, NT):
    for s in range(12):
        k = sp[t] & (SEC[t] == s) & np.isfinite(S5[t]) & np.isfinite(fw[t])
        if k.sum() >= 10: r = pd.Series(S5[t, k]).rank(pct=True).values; f = fw[t, k]; sps[t, s] = f[r > .66].mean() - f[r <= .33].mean()
sps = pd.DataFrame(sps).shift(1).rolling(36, min_periods=18).mean(); sps = sps.mul(.3).add(sps.mean(axis=1) * .7, axis=0).values; SW = []
for n, x in (('IC', sic), ('spread', sps)):
    for a in (1., .5):
        rs = pd.DataFrame(x).rank(axis=1, pct=True).fillna(.5).values; f = np.exp(np.log(2) * a * (2 * rs - 1)); L.test(f'sector tilt by trailing {n} (x{2**a:.1f}/{2**-a:.1f})', S5, 'signal works better in some sectors', mult=np.take_along_axis(f, np.maximum(SEC, 0).astype(int), 1), **KW)
        if a == 1: SW.append(pd.DataFrame(f, index=[str(m) for m in months], columns=SECT).iloc[T0::12].assign(by=n))
pd.concat(SW).round(3).to_csv(RD + 'p3g_sector_weights.csv')
# ---- factor weights inside the rules half
P7 = core_parts('SP', True); nm = list(P7); pic = pd.DataFrame({n: [bsic(P7[n], 'SP', [t])[1] if t >= T0 and np.isfinite(P7[n][t]).sum() > 100 else np.nan for t in range(NT)] for n in nm}).shift(1); infl_t = terc(ST.infl.values)
def comb(W): a = np.stack([np.nan_to_num(P7[n] - .5) * W[:, i][:, None] for i, n in enumerate(nm)]).sum(0); return rank_pct(np.where(sp & np.isfinite(S5), a, np.nan), sp)
eq = np.ones((NT, 7)); sh = lambda m: np.clip(.5 + .5 * np.nan_to_num((m.div(m.abs().mean(axis=1), axis=0)).values, nan=1.), 0, 2); FW = {'fixed equal': eq, 'IC 36m': sh(pic.rolling(36, min_periods=24).mean()), 'IC 60m': sh(pic.rolling(60, min_periods=24).mean()), 'IC exp-weighted (hl 24m)': sh(pic.ewm(halflife=24, min_periods=24).mean())}
mc_ = np.ones((NT, 7))
for t in range(T0 + 60, NT): h = pic.values[T0:t + 1]; k = infl_t[T0 - 1:t] == infl_t[t]; m0 = np.nanmean(h, 0); m1 = np.nanmean(h[k], 0) if k.sum() > 11 else m0; mm = .5 * m0 + .5 * np.nan_to_num(m1, nan=0); mc_[t] = np.clip(.5 + .5 * mm / np.nanmean(np.abs(mm)), 0, 2)
FW['IC by inflation state'] = mc_
for n, w in FW.items(): L.test(f'rules factor weights: {n}', comb(w), 'pay-offs drift slowly', **KW)
pd.DataFrame(FW['IC 60m'], index=[str(m) for m in months], columns=nm).iloc[T0::12].round(3).to_csv(RD + 'p3g_factor_weights.csv')
# ---- EW/CW switch, meta-allocation, optimizer
top10 = pd.Series([np.sort(np.where(sp[t], np.nan_to_num(cap[t]), 0))[-10:].sum() / max(np.where(sp[t], np.nan_to_num(cap[t]), 0).sum(), 1e-9) for t in range(NT)]); gd = pickle.load(open(O + 'gates.pkl', 'rb'))
def sw(c):
    def post(t, w, b): return w if c[t] < .8 else (w > 0) / (w > 0).sum()
    return post
L.test('equal-weight when mega-cap concentration > 80th pct', S5, 'concentrated markets mean-revert', post=sw(q01(top10)), **KW); L.test('equal-weight when dispersion > 80th pct', S5, 'dispersion favours breadth', post=sw(q01(gd['dispersion'])), **KW)
SL = {}; ex = tr('1998-01', '2025-11')
for n, (s, kw) in {'cap v5-A': (S5, KW), 'equal-weight v4': (S3, dict(wt='ew', reb=1, buf=0)), 'INF': (SI, KW)}.items(): SL[n] = pd.Series(run(s, 'SP', ex, **kw)['net'], index=ex)
SL = pd.DataFrame(SL); vol3 = SL.shift(1).rolling(36, min_periods=24).std(); shp = (SL.shift(1).rolling(36, min_periods=24).mean() / vol3); MA = {'equal': SL * 0 + 1 / 3, 'risk parity': 1 / vol3, 'shrunk Sharpe': (.7 + .3 * shp.rank(axis=1)).where(shp.notna())}
for n, w in MA.items():
    w = w.div(w.sum(axis=1), axis=0).fillna(1 / 3).clip(lower=.1); w = w.div(w.sum(axis=1), axis=0); row = dict(block='3G', config=f'meta-allocation: {n}', mechanism='diversify across sleeves', live=1); d = {}
    for e in ('X2', 'X3'): tt = ERAS[e][1]; D = dict(net=(w * SL).sum(axis=1).loc[tt].values, bench=bench('SP', tt), turn=np.zeros(len(tt)), tt=tt); m, d[e] = delta(D, e); row |= {f'{k}_{e}': round(float(v_), 5) for k, v_ in (m | d[e]).items()}
    row['tier'] = tier(d); row['min_dsh'] = min(d[e]['d_sharpe'] for e in d); L.rows.append(row)
# optimizer: max alpha - risk - cost, shrunk covariance (Ledoit-Wolf), sector +/-5pt, name +/-3pt, TE budget by risk aversion
from sklearn.covariance import ledoit_wolf
RH = [rt]; 
for k in range(35): RH.append(lagk(RH[-1], 1))
RH = np.stack(RH)
def opt(t, w, b):
    j = np.where((b > 0) & np.isfinite(S5[t]))[0]; R = np.nan_to_num(RH[:, t, j]); C_, _ = ledoit_wolf(R); a = (S5[t, j] - .5) * .012; bb = b[j] / b[j].sum(); x = bb.copy(); s = SEC[t, j]; lam = 12.
    for it in range(200):
        gr = a - lam * C_ @ (x - bb); x = x + .15 * (gr - gr.mean()); x = np.clip(x, np.maximum(bb - .03, 0), bb + .03)
        for q in range(12): m = s == q; ex_ = x[m].sum() - bb[m].sum(); x[m] -= (np.sign(ex_) * max(abs(ex_) - .05, 0)) / max(m.sum(), 1)
        x = np.maximum(x, 0); x /= x.sum()
    o = np.zeros(NS); o[j] = x; return o
L.test('optimizer: alpha - risk - cost, sector +/-5pt', S5, 'mean-variance with shrunk covariance', post=opt, wt='tilt'); d = L.save(); b0 = d.iloc[0]
d['dS_base_X2'], d['dS_base_X3'] = d.sharpe_X2 - b0.sharpe_X2, d.sharpe_X3 - b0.sharpe_X3
for i, r in d.iterrows():
    if ' | ' in r.config: q = PL[PL.rule == r.config.split(' | ')[1]]; d.loc[i, 'pct_rand_X2'], d.loc[i, 'pct_rand_X3'] = (q.X2 < r.sharpe_X2).mean(), (q.X3 < r.sharpe_X3).mean()
d.to_csv(RD + 'ledger_3G.csv', index=False); print('configs', len(d), 'LEAD', (d.tier == 'LEAD').sum(), '| beat fixed base Sharpe in both eras', ((d.dS_base_X2 > 0) & (d.dS_base_X3 > 0)).sum()); print(d[['config', 'sharpe_X2', 'sharpe_X3', 'maxdd_X2', 'maxdd_X3', 'dS_base_X2', 'dS_base_X3', 'pct_rand_X2', 'pct_rand_X3', 'tier']].round(3).sort_values('dS_base_X3', ascending=False).iloc[list(range(16)) + list(range(-6, 0))].to_string(index=False)); print(d[~d.config.str.contains(' \\| ')][['config', 'sharpe_X2', 'sharpe_X3', 'maxdd_X2', 'maxdd_X3', 'dS_base_X2', 'dS_base_X3', 'tier']].round(3).to_string(index=False))
