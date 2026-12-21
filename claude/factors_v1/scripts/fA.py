"""factors_v1 Part A (30 factor x sample trials) + business-cycle table (6 trials). Uses fdata.py cache."""
import pickle, io, zipfile, math, json, numpy as np, pandas as pd, statsmodels.api as sm
from scipy import stats
D = '/tmp/claude-0/s/649389484484/scratchpad/fac/data'; X = pickle.load(open(f'{D}/all.pkl', 'rb')); KF, AQ, FR, ETF = X['KF'], X['AQ'], X['FR'], X['ETF']
NTOT = 376; ALPHA = 0.05 / NTOT
def blk(n, kw='value weight', i=0):
    ks = [k for k in KF[n] if kw.lower() in k.lower()]; return KF[n][ks[i]] if ks else list(KF[n].values())[0]
FF3 = blk('F-F_Research_Data_Factors_CSV', ''); FF5 = blk('F-F_Research_Data_5_Factors_2x3_CSV', ''); UMD = blk('F-F_Momentum_Factor_CSV', '').iloc[:, 0]
MKT = FF3['Mkt-RF'] + FF3['RF']; RF = FF3['RF']
me, bm, ep, pr, op, var, dp = [blk(n) for n in ['Portfolios_Formed_on_ME_CSV', 'Portfolios_Formed_on_BE-ME_CSV', 'Portfolios_Formed_on_E-P_CSV', '10_Portfolios_Prior_12_2_CSV', 'Portfolios_Formed_on_OP_CSV', 'Portfolios_Formed_on_VAR_CSV', 'Portfolios_Formed_on_D-P_CSV']]
def avg(*s): return pd.concat(s, axis=1).mean(axis=1)
LO = dict(size=me['Lo 20'], value=avg(bm['Hi 20'], ep['Hi 20']), mom=avg(pr.iloc[:, 8], pr.iloc[:, 9]), quality=op['Hi 20'], lowvol=var['Lo 20'], divyld=dp['Hi 20'])
LSg = dict(size=me['Lo 20'] - me['Hi 20'], value=avg(bm['Hi 20'] - bm['Lo 20'], ep['Hi 20'] - ep['Lo 20']), mom=avg(pr.iloc[:, 8], pr.iloc[:, 9]) - avg(pr.iloc[:, 0], pr.iloc[:, 1]),
           quality=op['Hi 20'] - op['Lo 20'], lowvol=var['Lo 20'] - var['Hi 20'], divyld=dp['Hi 20'] - dp['Lo 20'])
TO = dict(size=(.20, .0030), value=(.35, .0015), mom=(3.0, .0030), quality=(.30, .0010), lowvol=(1.0, .0015), divyld=(.30, .0010))
dLO = {k: t * 2 * c / 12 for k, (t, c) in TO.items()}; dLS = {k: 2 * v for k, v in dLO.items()}
LSn = {k: v.dropna() - dLS[k] for k, v in LSg.items()}; LOn = {k: v.dropna() - dLO[k] for k, v in LO.items()}
PUB = dict(size=1981, value=1992, mom=1993, quality=2013, lowvol=2006, divyld=1984)
OWN = dict(size='SMB', value='HML', quality='RMW', mom='Mom')
# international
dx5 = blk('Developed_ex_US_5_Factors_CSV', ''); dxm = blk('Developed_ex_US_Mom_Factor_CSV', '').iloc[:, 0]; em5 = blk('Emerging_5_Factors_CSV', ''); emm = blk('Emerging_MOM_Factor_CSV', '').iloc[:, 0]
z = zipfile.ZipFile(f'{D}/F-F_International_Indices.zip'); L = z.read('Ind_all.Dat').decode('latin1').splitlines(); rows = []
for l in L[4:]:
    p = l.split()
    if len(p) < 10 or not (p[0].isdigit() and len(p[0]) == 6): break
    rows.append([p[0]] + [float(x) for x in p[1:11]])
ia = pd.DataFrame(rows).set_index(0); ia.index = pd.PeriodIndex(ia.index, freq='M'); ia = ia.where(ia > -99) / 100
bab = AQ['BAB']['Global Ex USA'].dropna()
INTL = {'S3dev': dict(size=dx5['SMB'], value=dx5['HML'], mom=dxm, quality=dx5['RMW'], lowvol=bab, divyld=ia[8] - ia[9]),
        'S4em': dict(size=em5['SMB'], value=em5['HML'], mom=emm, quality=em5['RMW'], lowvol=None, divyld=None)}
REGF = {'S3dev': dx5.join(dxm.rename('Mom')), 'S4em': em5.join(emm.rename('Mom'))}
ETFMAP = dict(size='IWM', value='VLUE', mom='MTUM', quality='QUAL', lowvol='USMV', divyld='VYM')
def nw(y, Xf=None):
    y = pd.Series(y).dropna()
    if Xf is not None:
        Xf = Xf.reindex(y.index).dropna(); y = y.reindex(Xf.index); Xm = sm.add_constant(Xf.values)
    else: Xm = np.ones((len(y), 1))
    r = sm.OLS(y.values, Xm).fit(cov_type='HAC', cov_kwds={'maxlags': 12}); return r.params[0], r.bse[0], r.tvalues[0], r.pvalues[0], len(y)
def mdd(x): w = (1 + x).cumprod(); return float((w / w.cummax() - 1).min())
def dsr(x, N, var_sr):
    x = pd.Series(x).dropna(); sr = x.mean() / x.std(); n = len(x); g = 0.5772
    sr0 = math.sqrt(max(var_sr, 1e-12)) * ((1 - g) * stats.norm.ppf(1 - 1 / N) + g * stats.norm.ppf(1 - 1 / (N * math.e)))
    sk, ku = stats.skew(x), stats.kurtosis(x, fisher=False)
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr ** 2, 1e-9))))
F5US = FF5.drop(columns='RF').join(UMD.rename('Mom'))
REC, SER = [], {}
def trial(fac, smp, x, lo=None, factors=None, own=None):
    tid = f'F1-{fac}-{smp}'
    if x is None or len(x.dropna()) < 60: REC.append(dict(id=tid, factor=fac, sample=smp, grade='INSUFFICIENT', note='no free source' if x is None else f'{len(x.dropna())} months')); return
    x = x.dropna(); h = len(x) // 2; b, se, t, p, n = nw(x)
    r = dict(id=tid, factor=fac, sample=smp, start=str(x.index[0]), end=str(x.index[-1]), n=n, ret=12 * b, ci_lo=12 * (b - 1.96 * se), ci_hi=12 * (b + 1.96 * se), t=t, p=p,
             mde80=12 * 2.8 * se, vol=x.std() * math.sqrt(12), sharpe=x.mean() / x.std() * math.sqrt(12), maxdd=mdd(x), h1=12 * x.iloc[:h].mean(), h2=12 * x.iloc[h:].mean())
    cagr = (1 + x).prod() ** (12 / len(x)) - 1; r['calmar'] = cagr / abs(r['maxdd']) if r['maxdd'] < 0 else np.nan
    if lo is not None:
        lx = lo.reindex(x.index); r['lo_excess'] = 12 * (lx - MKT.reindex(x.index)).mean(); r['lo_sharpe'] = ((lx - RF.reindex(x.index)).mean() / (lx - RF.reindex(x.index)).std()) * math.sqrt(12)
        r['mkt_sharpe'] = ((MKT - RF).reindex(x.index).mean() / (MKT - RF).reindex(x.index).std()) * math.sqrt(12); r['lo_maxdd'] = mdd(lx)
    if factors is not None:
        f = factors.drop(columns=[c for c in [own, 'RF'] if c in factors.columns]); cov = f.reindex(x.index).notna().all(axis=1).mean()
        if cov >= 0.8: a = nw(x, f); r.update(alpha=12 * a[0], alpha_t=a[2], alpha_model='FF5+Mom' + (f' ex {own}' if own else ''))
        else: a = nw(x, (MKT - RF).to_frame()); r.update(alpha=12 * a[0], alpha_t=a[2], alpha_model='CAPM')
    REC.append(r); SER[tid] = x
for f in LSg:
    s = LSn[f]; y = PUB[f]
    trial(f, 'S1pre', s[s.index <= pd.Period(f'{y}-12', 'M')], LOn[f], F5US, OWN.get(f))
    trial(f, 'S2post', s[s.index > pd.Period(f'{y}-12', 'M')], LOn[f], F5US, OWN.get(f))
    for smp in ['S3dev', 'S4em']:
        v = INTL[smp][f]; trial(f, smp, None if v is None else v.dropna() - dLS[f], None, REGF[smp].drop(columns='RF', errors='ignore'), OWN.get(f))
    e, l0 = ETF[ETFMAP[f]]; sp = ETF['SPY'][0]; d = (e - sp).dropna(); d = d[d.index > pd.Period(l0, 'M')]; trial(f, 'S5etf', d, None, F5US, None)
srs = [s.mean() / s.std() for s in SER.values()]; vs = np.var(srs)
for r in REC:
    if r['id'] in SER:
        r['dsr'] = dsr(SER[r['id']], NTOT, vs); r['p_bonf'] = min(1, r['p'] * NTOT)
        same = r['h1'] > 0 and r['h2'] > 0
        r['grade'] = 'REJECTED' if (not same or r['ret'] <= 0) else ('VALIDATED' if (r['ci_lo'] > 0 and r['p'] < ALPHA and r['dsr'] > 0.5) else 'PROMISING')
        r['informative_null'] = bool(r['grade'] != 'VALIDATED' and r['ci_hi'] < 0.02)
A = pd.DataFrame(REC)
dec = {}
for f in LSg:
    a, b = A.set_index('id').get('ret', pd.Series()).get(f'F1-{f}-S1pre'), A.set_index('id').get('ret', pd.Series()).get(f'F1-{f}-S2post')
    dec[f] = b / a if a and a == a and abs(a) > 1e-9 else np.nan
A['decay_ratio'] = A.factor.map(dec).where(A['sample'].isin(['S1pre', 'S2post']))
# ---- business cycle (US, 2000-01+) ----
rec = FR['USREC'].astype(int); rec = rec[rec.index >= pd.Period('1999-01', 'M')]; ph = pd.Series('mid', index=rec.index); ph[rec == 1] = 'recession'
starts = [m for m in rec.index[1:] if rec[m] == 1 and rec[m - 1] == 0]; ends = [m for m in rec.index[:-1] if rec[m] == 1 and rec[m + 1] == 0]
for s in starts:
    for k in range(1, 13):
        if s - k in ph.index and ph[s - k] == 'mid': ph[s - k] = 'late'
for e in ends:
    for k in range(1, 13):
        if e + k in ph.index and rec[e + k] == 0: ph[e + k] = 'early'
ph = ph[ph.index >= pd.Period('2000-01', 'M')]
FID = dict(early=dict(value=2, size=2, lowvol=-2, divyld=0, mom=0, quality=0), mid=dict(mom=2, value=1, divyld=0, size=0, quality=0, lowvol=0),
           late=dict(mom=1, quality=1, value=0, divyld=0, lowvol=0, size=-1), recession=dict(quality=2, lowvol=2, divyld=1, mom=0, size=-2, value=-1))
rng = np.random.default_rng(7); CY, CT = [], []
for f in LOn:
    ex = (LOn[f] - MKT).reindex(ph.index).dropna(); P = ph.reindex(ex.index)
    disp = lambda lab: np.var([ex[lab.values == q].mean() for q in ['early', 'mid', 'late', 'recession'] if (lab.values == q).any()])
    d0 = disp(P); null = [disp(pd.Series(np.roll(P.values, k), index=P.index)) for k in range(1, len(P))]; pv = (1 + sum(n >= d0 for n in null)) / len(P)
    match = []
    for q in ['early', 'mid', 'late', 'recession']:
        e = ex[P == q]; b, se, t, p, n = nw(e) if len(e) > 12 else (e.mean(), np.nan, np.nan, np.nan, len(e))
        hits = (e > 0).astype(float).values; bs = []
        for _ in range(1000):
            idx = np.concatenate([np.arange(s, s + 12) % len(hits) for s in rng.integers(0, len(hits), max(1, len(hits) // 12 + 1))])[:len(hits)]; bs.append(hits[idx].mean())
        epi = (P == q).astype(int).diff().fillna((P == q).astype(int).iloc[0]).eq(1).cumsum()[P == q]; cum = e.groupby(epi.values).apply(lambda s: (1 + s).prod() - 1)
        k, m = int((cum > 0).sum()), len(cum); ci = stats.binomtest(k, m).proportion_ci() if m else None
        CY.append(dict(factor=f, phase=q, months=len(e), excess_ann=12 * e.mean(), ci_lo=12 * (b - 1.96 * se) if se == se else np.nan, ci_hi=12 * (b + 1.96 * se) if se == se else np.nan,
                       hit_m=hits.mean(), hit_lo=np.percentile(bs, 2.5), hit_hi=np.percentile(bs, 97.5), cycles_beaten=f'{k}/{m}', cyc_ci=f'{ci.low:.2f}-{ci.high:.2f}' if ci else '', fidelity=FID[q][f]))
        if FID[q][f] != 0: match.append(np.sign(e.mean()) == np.sign(FID[q][f]))
    CT.append(dict(id=f'F1-CYC-{f}', factor=f, disp_p=pv, p_bonf=min(1, pv * NTOT), fidelity_signs_matched=f'{sum(match)}/{len(match)}', grade='REJECTED' if pv >= 0.05 else ('VALIDATED' if pv < ALPHA else 'PROMISING')))
CY, CT = pd.DataFrame(CY), pd.DataFrame(CT)
A.to_csv(f'{D}/partA.csv', index=False); CY.to_csv(f'{D}/cycle_table.csv', index=False); CT.to_csv(f'{D}/cycle_trials.csv', index=False)
pickle.dump(dict(LOn=LOn, MKT=MKT, RF=RF, me=me, ew=blk('Portfolios_Formed_on_ME_CSV', 'equal weight'), nf=blk('Portfolios_Formed_on_ME_CSV', 'number of firms'), FR=FR, ATS=SER), open(f'{D}/partA_series.pkl', 'wb'))
pd.set_option('display.width', 250)
print(A[['id', 'start', 'n', 'ret', 'ci_lo', 'ci_hi', 't', 'sharpe', 'maxdd', 'alpha', 'alpha_t', 'lo_excess', 'decay_ratio', 'dsr', 'grade']].round(3).to_string(index=False))
print(CT.round(3).to_string(index=False)); print('ph counts', ph.value_counts().to_dict())
