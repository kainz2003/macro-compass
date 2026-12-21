"""boring_v1: runs all 12 pre-registered sub-trials + required diagnostics. Inputs: cached Russell panel (smallcap_edge_v1),
cached SEC entities, Ken French + FRED (downloaded to scratch, never committed)."""
import os, io, re, json, zipfile, urllib.request, warnings, math
import numpy as np, pandas as pd, statsmodels.api as sm
from scipy import stats
warnings.filterwarnings('ignore')
S = '/tmp/claude-0/s/649389484484/scratchpad'; D = S + '/bor'; R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NT = 12; A = 0.05 / NT
def get(u, f):
    p = f'{D}/data/{f}'
    if not os.path.exists(p):
        open(p, 'wb').write(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read())
    return open(p, 'rb').read()
# ---- factors ----
KF = 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/'
def kfm(name):
    z = zipfile.ZipFile(io.BytesIO(get(KF + name + '.zip', name + '.zip'))); L = z.read(z.namelist()[0]).decode('latin1').splitlines()
    h = next(i for i, l in enumerate(L) if l.startswith(',')); cols = [c.strip() for c in L[h].split(',')[1:]]; rows = []
    for l in L[h + 1:]:
        p = l.split(',')
        if not (p[0].strip().isdigit() and len(p[0].strip()) == 6): break
        rows.append([p[0].strip()] + [float(x) for x in p[1:len(cols) + 1]])
    d = pd.DataFrame(rows, columns=['m'] + cols); d.index = pd.PeriodIndex(d.m, freq='M'); return d[cols] / 100
F5 = kfm('F-F_Research_Data_5_Factors_2x3_CSV'); MOM = kfm('F-F_Momentum_Factor_CSV'); FAC = F5.join(MOM.rename(columns={MOM.columns[0]: 'Mom'}))
FAC = FAC[['Mkt-RF', 'SMB', 'HML', 'RMW', 'CMA', 'Mom']]
B = zipfile.ZipFile(io.BytesIO(get(KF + 'ME_Breakpoints_CSV.zip', 'ME_Breakpoints_CSV.zip'))); bl = []
for l in B.read(B.namelist()[0]).decode('latin1').splitlines():
    p = l.split(',')
    if len(p) > 20 and p[0].strip().isdigit() and len(p[0].strip()) == 6: bl.append([p[0].strip(), float(p[5]), float(p[11])])
BP = pd.DataFrame(bl, columns=['m', 'p20', 'p50']); BP.index = pd.PeriodIndex(BP.m, freq='M')
def fred(sid):
    j = json.loads(get(f'https://api.stlouisfed.org/fred/series/observations?series_id={sid}&api_key={os.environ["FRED_API_KEY"]}&file_type=json', f'fred_{sid}.json'))
    s = pd.Series({o['date']: o['value'] for o in j['observations']}); s = pd.to_numeric(s, errors='coerce'); s.index = pd.to_datetime(s.index)
    return s.dropna().resample('ME').last().to_period('M')
G10, BAA, REC = fred('DGS10'), fred('BAA10Y'), fred('USREC')
# ---- panel ----
import sys; sys.path.insert(0, S + '/sc2'); from harness import build_returns
F = pd.read_parquet(S + '/sc2/features.parquet'); F['r'] = build_returns(F, 'P'); F = F.dropna(subset=['r', 'mcap'])
F['mp'] = pd.PeriodIndex(F.m.astype(str), freq='M'); F['cik'] = pd.to_numeric(F.cik, errors='coerce')
F['me'] = F.mcap / (1e6 if F.mcap.median() > 1e5 else 1)
F = F.join(BP[['p20', 'p50']], on='mp'); F['small'] = F.me < F.p50; F['rate'] = np.where(F.small, 0.002, 0.001)
F['sicn'] = pd.to_numeric(F.sic, errors='coerce')
# ---- scores ----
SIC = pd.read_csv(R + '/sic_boringness.csv', dtype={'sic_lo': int, 'sic_hi': int})
def sic_rate(s):
    if pd.isna(s): return 3
    h = SIC[(SIC.sic_lo <= s) & (SIC.sic_hi >= s)]; return int(h.rating.iloc[0]) if len(h) else 3
F['A'] = F.sicn.map({s: sic_rate(s) for s in F.sicn.dropna().unique()}).fillna(3)
W = json.load(open(R + '/name_words.json')); BOR = set(W['boring_tokens']) | set(W['states']); EXT = set(W['exciting_tokens'])
LEG = {'inc', 'corp', 'corporation', 'co', 'ltd', 'llc', 'plc', 'lp', 'the', 'nv', 'sa'}
def nscore(n):
    s = str(n).lower(); s2 = re.sub(r'/[a-z]+/?', ' ', s); t = re.findall(r'[a-z]+', s2)
    if not t: return np.nan, 0
    b = sum(x in BOR for x in t); e = sum(1 for x in t if x in EXT or any(x.startswith(p) for p in W['exciting_prefixes'])) + sum(x in s for x in W['exciting_substrings'])
    unp = int(not re.search('[aeiouy]', t[0]) or bool(re.search('[bcdfghjklmnpqrstvwxz]{4,}', t[0])))
    lng = int(len(' '.join(x for x in t if x not in LEG)) > 20)
    return b - e - unp - lng, unp + lng
E = pd.read_parquet(S + '/sc2/entities.parquet'); E['cik'] = E.cik.astype(int); E = E.drop_duplicates('cik').set_index('cik')
pit = {}
for c, row in E.iterrows():
    iv = [(pd.Timestamp(f['from'][:10]) if f.get('from') else pd.Timestamp('1900-01-01'), pd.Timestamp(f['to'][:10]), f['name']) for f in json.loads(row.former)] if row.former not in ('[]', None, '') else []
    pit[c] = (row['name'], iv)
names, nsrc = [], []
for c, mp, comp in zip(F.cik, F.mp, F.company):
    d = mp.to_timestamp(how='end'); v = pit.get(c)
    if v is None: names.append(comp); nsrc.append('russell'); continue
    n = next((x[2] for x in v[1] if x[0] <= d <= x[1]), v[0]); names.append(n); nsrc.append('sec_pit')
F['pname'] = names; F['nsrc'] = nsrc
NS = {n: nscore(n) for n in set(names)}; F['B'] = F.pname.map(lambda n: NS[n][0]); F['pen'] = F.pname.map(lambda n: NS[n][1])
F['first'] = pd.to_datetime(F.cik.map(E.per_first), errors='coerce')
F['C'] = (F.mp.dt.to_timestamp(how='end') - F['first']).dt.days / 365.25
F.loc[F.C < 0, 'C'] = 0
U = F[(F.me > F.p20)].dropna(subset=['A', 'B', 'C']).copy()
def pct(d, c, by='mp'): return d.groupby(by)[c].rank(pct=True, method='average')
def dec(p): return np.ceil(p * 10).clip(1, 10)
for c in 'ABC': U[c + 'p'] = pct(U, c); U[c + 'd'] = dec(U[c + 'p'])
U['cs'] = U[['Ad', 'Bd', 'Cd']].mean(axis=1); U['cp'] = pct(U, 'cs'); U['cd'] = dec(U.cp)
U['cz'] = U.groupby('mp').cs.transform(lambda s: (s - s.mean()) / s.std())
U['rm'] = U.mp + 1  # return month
# ---- portfolio engine ----
def leg(d, mask, w='ew'):
    x = d[mask]; n = x.groupby('mp').size(); x = x[x.mp.map(n) >= 30]
    wt = 1 / x.mp.map(n) if w == 'ew' else x.me / x.groupby('mp').me.transform('sum')
    x = x.assign(w=wt); Wp = x.pivot_table(index='mp', columns='cik', values='w', aggfunc='sum').fillna(0)
    Rt = x.pivot_table(index='mp', columns='cik', values='rate', aggfunc='first').reindex_like(Wp).ffill().fillna(0.0015)
    full = pd.period_range(Wp.index.min(), Wp.index.max(), freq='M'); Wp = Wp.reindex(full).fillna(0); Rt = Rt.reindex(full).ffill().bfill()
    cost = (Wp.diff().abs().fillna(Wp) * Rt).sum(axis=1)
    g = (x.w * x.r).groupby(x.mp).sum(); g = g.reindex(full)
    g.index = g.index + 1; cost.index = cost.index + 1; return g, cost
def ls(d, lm, sm_, w='ew'):
    gl, cl = leg(d, lm, w); gs, cs = leg(d, sm_, w); g = (gl - gs).dropna(); return g, (g - cl.reindex(g.index) - cs.reindex(g.index))
def nw(x, X=None):
    x = pd.Series(x).dropna()
    Xm = np.ones((len(x), 1)) if X is None else sm.add_constant(X.reindex(x.index).values)
    r = sm.OLS(x.values, Xm).fit(cov_type='HAC', cov_kwds={'maxlags': 12}); return r.params[0], r.bse[0], r.tvalues[0], r.pvalues[0]
def dsr(x, N, var_sr):
    x = pd.Series(x).dropna(); sr = x.mean() / x.std(); n = len(x); g = 0.5772
    sr0 = math.sqrt(max(var_sr, 1e-12)) * ((1 - g) * stats.norm.ppf(1 - 1 / N) + g * stats.norm.ppf(1 - 1 / (N * math.e)))
    sk, ku = stats.skew(x), stats.kurtosis(x, fisher=False)
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr ** 2, 1e-9))))
DES = lambda s: s[s.index <= pd.Period('2012-12', 'M')]; CON = lambda s: s[s.index >= pd.Period('2013-01', 'M')]
RES, SER = [], {}
def evaluate(tid, net, gross=None, alpha=True, note=''):
    net = net.dropna(); sd, sc = DES(net), CON(net)
    if len(sd) < 24 or len(sc) < 24: RES.append(dict(trial=tid, grade='INSUFFICIENT', note=note + f' months {len(sd)}/{len(sc)}')); return
    rec = dict(trial=tid, n_d=len(sd), n_c=len(sc))
    for k, s in [('d', sd), ('c', sc), ('all', net)]:
        b, se, t, p = nw(s); rec.update({f'net_{k}': 12 * b, f't_{k}': t})
        if alpha:
            a, ase, at, ap = nw(s, FAC); rec.update({f'alpha_{k}': 12 * a, f'alpha_t_{k}': at, f'alpha_p_{k}': ap, f'alpha_lo_{k}': 12 * (a - 1.96 * ase), f'alpha_hi_{k}': 12 * (a + 1.96 * ase)})
        else:
            rec.update({f'alpha_{k}': 12 * b, f'alpha_t_{k}': t, f'alpha_p_{k}': p, f'alpha_lo_{k}': 12 * (b - 1.96 * se), f'alpha_hi_{k}': 12 * (b + 1.96 * se)})
    if gross is not None: rec['gross_all'] = 12 * gross.dropna().mean()
    rec['p_bonf'] = min(1, rec['alpha_p_all'] * NT)
    if not (rec['net_d'] > 0 and rec['net_c'] > 0) or rec['net_all'] <= 0: g = 'REJECTED'
    elif rec['alpha_p_all'] < A and rec['alpha_all'] >= 0.02 and rec['alpha_t_all'] > 0: g = 'VALIDATED'
    else: g = 'PROMISING'
    rec['grade'] = g; rec['informative_null'] = bool(g != 'VALIDATED' and rec['alpha_hi_all'] < 0.02); rec['note'] = note
    RES.append(rec); SER[tid] = net
# T1
g1, n1 = ls(U, U.cd >= 8, U.cd <= 3); evaluate('B1-T1a', n1, g1)
gv, nv = ls(U, U.cd >= 8, U.cd <= 3, 'vw'); evaluate('VW T1a (reported, not a trial)', nv, gv)
gl, cl = leg(U, U.cd >= 8); gu, cu = leg(U, U.cd > 0); t1b = (gl - gu).dropna(); evaluate('B1-T1b', t1b - cl.reindex(t1b.index), t1b)
for tid, c in [('B1-T2a', 'Ap'), ('B1-T2b', 'Bp'), ('B1-T2c', 'Cp')]:
    g, n = ls(U, U[c] > 0.7, U[c] <= 0.3); evaluate(tid, n, g)
evaluate('B1-T3a', n1, g1, note='same series as T1a; FF5+Mom alpha')
# T3b Fama-MacBeth
X = U.assign(lme=np.log(U.me)).copy(); ctl = ['lme', 'bm', 'gpa', 'ag', 'mom12_1', 'vol3']
for c in ctl: X[c] = X.groupby('mp')[c].transform(lambda s: s.clip(s.quantile(.01), s.quantile(.99)))
fm = {}
for mp, x in X.dropna(subset=ctl + ['cz', 'r']).groupby('mp'):
    if len(x) < 100: continue
    b = sm.OLS(x.r.values, sm.add_constant(x[['cz'] + ctl].values)).fit().params[1]
    spread = x.loc[x.cd >= 8, 'cz'].mean() - x.loc[x.cd <= 3, 'cz'].mean(); fm[mp + 1] = b * spread
evaluate('B1-T3b', pd.Series(fm), alpha=False, note='FM coef x z-spread (gross)')
# T4
for tid, c in [('B1-T4a', 'bm'), ('B1-T4b', 'gpa')]:
    x = U.dropna(subset=[c]).copy(); x['bt'] = pd.cut(pct(x, 'cs'), [0, 1 / 3, 2 / 3, 1], labels=False); x['ft'] = pd.cut(pct(x, c), [0, 1 / 3, 2 / 3, 1], labels=False)
    cells = []
    for k in range(3):
        xx = x[x.ft == k]; g, n = ls(xx, xx.bt == 2, xx.bt == 0); cells.append(n); SER[f'{tid}_cell{k}'] = n
    evaluate(tid, pd.concat(cells, axis=1).mean(axis=1, skipna=False), note='cells: ' + ', '.join(f'{12*s.mean():.3f}' for s in cells))
# T5 regimes on T1a net
reg = pd.DataFrame(index=n1.index); sig = n1.index - 1
reg['y10_up'] = (G10.diff(6).reindex(sig) > 0).values; med = BAA.rolling(120, min_periods=60).median()
reg['baa_hi'] = (BAA > med).reindex(sig).values; reg['rec'] = (REC.reindex(n1.index) == 1).values
st, best = [], None
for c in ['y10_up', 'baa_hi', 'rec']:
    for v in [True, False]:
        s = n1[reg[c] == v]; nd, nc = len(DES(s)), len(CON(s))
        if nd < 12 or nc < 12: st.append(dict(state=f'{c}={v}', n_d=nd, n_c=nc, grade='INSUFFICIENT')); continue
        a, ase, at, ap = nw(s, FAC); md, mc = DES(s).mean() * 12, CON(s).mean() * 12
        g = 'REJECTED' if not (md > 0 and mc > 0 and s.mean() > 0) else ('VALIDATED' if ap < 0.05 / 72 and a * 12 >= 0.02 and at > 0 else 'PROMISING')
        st.append(dict(state=f'{c}={v}', n_d=nd, n_c=nc, net_d=md, net_c=mc, alpha=12 * a, alpha_t=at, alpha_p=ap, grade=g))
ST = pd.DataFrame(st); el = ST[ST.grade != 'INSUFFICIENT']
g5 = 'INSUFFICIENT' if el.empty else ('VALIDATED' if (el.grade == 'VALIDATED').any() else ('PROMISING' if (el.grade == 'PROMISING').any() else 'REJECTED'))
RES.append(dict(trial='B1-T5', grade=g5, note='; '.join(f"{r.state}:{r.grade}" for r in ST.itertuples())))
# T6 banks
bk = F[F.sicn.isin([6021, 6022, 6035, 6036])].dropna(subset=['B']).copy()
bk = bk[bk.me <= bk.groupby('mp').me.transform('median')]; bk['plain'] = (bk.B >= 1) & (bk.pen == 0); bk['fancy'] = bk.B <= 0
cnt = bk.groupby('mp')[['plain', 'fancy']].sum(); okm = cnt[(cnt.plain >= 30) & (cnt.fancy >= 30)].index
bb = bk[bk.mp.isin(okm)]
if len(okm):
    g6, n6 = ls(bb, bb.plain, bb.fancy); bb = bb.assign(eqr=bb.equity / bb.assets, lme=np.log(bb.me)).replace([np.inf, -np.inf], np.nan); fm6 = {}
    for mp, x in bb.dropna(subset=['lme', 'bm', 'roa', 'eqr']).groupby('mp'):
        x = x[x.plain | x.fancy]; fm6[mp + 1] = sm.OLS(x.r.values, sm.add_constant(x[['plain', 'lme', 'bm', 'roa', 'eqr']].astype(float).values)).fit().params[1]
    evaluate('B1-T6', n6, g6, note=f'qualifying months {len(okm)}; FM plain coef {12*np.mean(list(fm6.values())):.3f}/yr t {nw(pd.Series(fm6))[2]:.2f}')
else: RES.append(dict(trial='B1-T6', grade='INSUFFICIENT', note=f'0 months with >=30 per leg; median plain/fancy per month {cnt.plain.median():.0f}/{cnt.fancy.median():.0f}'))
RES.append(dict(trial='B1-T7', grade='INSUFFICIENT', note='no LLM API key of our own in environment; not substituted'))
# DSR across runnable trial series
srs = [s.mean() / s.std() for k, s in SER.items() if k.startswith('B1-') and '_cell' not in k]; vs = np.var(srs); Nr = len(srs)
for r in RES:
    if r['trial'] in SER: r['dsr'] = dsr(SER[r['trial']], Nr, vs)
RT = pd.DataFrame(RES); RT.to_csv(f'{D}/results.csv', index=False); ST.to_csv(f'{D}/t5_states.csv', index=False)
# ---- diagnostics ----
dg = {}
for c, lab in [('lme', 'size'), ('bm', 'value'), ('gpa', 'profitability')]:
    dg['spearman_' + lab] = X.dropna(subset=[c]).groupby('mp').apply(lambda x: stats.spearmanr(x.cs, x[c])[0]).mean()
dg['spearman_lowvol'] = X.dropna(subset=['vol3']).groupby('mp').apply(lambda x: stats.spearmanr(x.cs, -x.vol3)[0]).mean()
x = U[U.mp == U.mp.max()]; dg['industry_R2_sic2'] = sm.OLS(x.cs.values, pd.get_dummies(x.sicn // 100).astype(float).values).fit().rsquared
U['sic2'] = U.sicn // 100; U['cpn'] = U.groupby(['mp', 'sic2']).cs.rank(pct=True); _, nn = ls(U, U.cpn > 0.7, U.cpn <= 0.3)
dg['sector_neutral_T1a_net'] = 12 * nn.mean(); dg['sector_neutral_alpha_t'] = nw(nn, FAC)[2]
xb = U[~(U.sic2.isin([60]) | U.sic2.isin([49]))]; _, nx = ls(xb, xb.cd >= 8, xb.cd <= 3); dg['T1a_ex_banks_utils_net'] = 12 * nx.mean(); dg['T1a_net'] = 12 * n1.mean()
for a_, b_ in [('2010-08', '2012-12'), ('2013-01', '2018-12'), ('2019-01', '2024-07')]:
    s = n1[(n1.index >= pd.Period(a_, 'M')) & (n1.index <= pd.Period(b_, 'M'))]; dg[f'T1a_net_{a_}..{b_}'] = 12 * s.mean()
dg['coverage'] = dict(rows_panel=len(F), rows_universe=len(U), months=int(U.mp.nunique()), names_per_month=float(U.groupby('mp').size().median()),
                      name_src_sec_pit=float((U.nsrc == 'sec_pit').mean()), age_topcoded_share=float((U['first'] < '1997-01-01').mean()),
                      t1a_leg_n_median=float(U[U.cd >= 8].groupby('mp').size().median()), banks_months_ok=len(okm))
json.dump(dg, open(f'{D}/diagnostics.json', 'w'), indent=1, default=float)
pd.set_option('display.width', 250)
cols = ['trial', 'n_d', 'n_c', 'net_d', 'net_c', 'net_all', 'gross_all', 't_all', 'alpha_all', 'alpha_lo_all', 'alpha_hi_all', 'alpha_t_all', 'alpha_p_all', 'p_bonf', 'dsr', 'grade', 'informative_null']
print(RT.reindex(columns=cols).round(3).to_string(index=False)); print(RT[['trial', 'note']].dropna().to_string(index=False)); print(ST.round(3).to_string(index=False)); print(json.dumps(dg, default=float))
