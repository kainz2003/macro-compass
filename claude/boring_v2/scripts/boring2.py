"""boring_v2 run: per PREREG.md. Inputs cached in scratch (bor2/data, bor/data); nothing raw committed."""
import os, io, re, json, zipfile, urllib.request, warnings, math
import numpy as np, pandas as pd, statsmodels.api as sm
from scipy import stats
warnings.filterwarnings('ignore')
S = '/tmp/claude-0/s/649389484484/scratchpad'; D = S + '/bor2'; R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NT = 12; A = 0.05 / NT; DEND, CST = pd.Period('2009-12', 'M'), pd.Period('2013-01', 'M')
def get(u, f):
    p = f'{D}/data/{f}'
    if not os.path.exists(p): open(p, 'wb').write(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=120).read())
    return open(p, 'rb').read()
KF = 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/'
def kfm(name, first_block=True):
    z = zipfile.ZipFile(io.BytesIO(get(KF + name + '.zip', name + '.zip'))); L = z.read(z.namelist()[0]).decode('latin1').splitlines()
    h = next(i for i, l in enumerate(L) if l.startswith(',') or l.lstrip().startswith(',')); cols = [c.strip() for c in L[h].split(',')[1:]]; rows = []
    for l in L[h + 1:]:
        p = l.split(',')
        if not (p[0].strip().isdigit() and len(p[0].strip()) == 6): break
        rows.append([p[0].strip()] + [float(x) for x in p[1:len(cols) + 1]])
    d = pd.DataFrame(rows, columns=['m'] + cols); d.index = pd.PeriodIndex(d.m, freq='M'); return d[cols]
FAC = kfm('F-F_Research_Data_5_Factors_2x3_CSV') / 100; MOM = kfm('F-F_Momentum_Factor_CSV') / 100
FAC = FAC.join(MOM.rename(columns={MOM.columns[0]: 'Mom'}))[['Mkt-RF', 'SMB', 'HML', 'RMW', 'CMA', 'Mom']]
def fred(sid):
    f = f'{S}/bor/data/fred_{sid}.json'; j = json.load(open(f))
    s = pd.to_numeric(pd.Series({o['date']: o['value'] for o in j['observations']}), errors='coerce'); s.index = pd.to_datetime(s.index)
    return s.dropna().resample('ME').last().to_period('M')
G10, BAA, REC = fred('DGS10'), fred('BAA10Y'), fred('USREC')
# ---------- prices -> monthly ----------
P = pd.read_parquet(f'{D}/data/sp_prices.parquet', columns=['date', 'ticker', 'adj_close']).dropna(); P['date'] = pd.to_datetime(P.date)
P = P[P.date >= '1994-01-01']; P['mp'] = P.date.dt.to_period('M')
first_px = pd.read_parquet(f'{D}/data/sp_prices.parquet', columns=['date', 'ticker']).groupby('ticker').date.min().pipe(pd.to_datetime)
mlast = P.groupby(['ticker', 'mp']).adj_close.last().unstack('ticker')
dr = P.sort_values('date').groupby('ticker').adj_close.pct_change(); P['dr'] = dr
vol3 = P.groupby(['ticker', 'mp']).dr.agg(['std', 'size']).reset_index()
vol3 = vol3.pivot(index='mp', columns='ticker', values='std').rolling(3, min_periods=2).mean()  # mean of monthly daily-std, 3m
ret = mlast.pct_change(fill_method=None)
mom = (1 + ret).shift(1).rolling(11, min_periods=9).apply(np.prod, raw=True) - 1
fwd = ret.shift(-1)  # return of m+1 aligned at m
# ---------- membership + identity ----------
mi = pd.read_parquet(f'{D}/data/sp_membership_intervals.parquet'); mi['end'] = mi.end.fillna(pd.Timestamp('2099-01-01'))
months = pd.period_range('1996-01', mlast.index.max() - 1, freq='M'); rows = []
for r in mi.itertuples():
    for m in months[(months.to_timestamp(how='end') >= r.start) & (months.to_timestamp(how='end') < r.end)]: rows.append((m, r.ticker))
U0 = pd.DataFrame(rows, columns=['mp', 'label']).drop_duplicates()
LC = pd.read_parquet(f'{D}/data/label_cik.parquet')[['label', 'cik']].dropna().drop_duplicates('label'); LC['cik'] = LC.cik.astype(int)
SUB = {int(k): v for k, v in json.load(open(f'{D}/data/subs_meta.json')).items()}
U0['cik'] = U0.label.map(LC.set_index('label').cik)
st = lambda df, M_: pd.Series([M_.at[m, t] if (m in M_.index and t in M_.columns) else np.nan for m, t in zip(df.mp, df.label)], index=df.index)
U0['r'] = st(U0, fwd); U0['mom'] = st(U0, mom); U0['vol3'] = st(U0, vol3)
U0 = U0[U0.mp <= mlast.index.max() - 1]
drop_noret = int(U0.r.isna().sum()); U0 = U0.dropna(subset=['r'])
FULL_EW = U0.groupby('mp').r.mean(); FULL_EW.index = FULL_EW.index + 1
# ---------- components ----------
SIC = pd.read_csv(R + '/sic_boringness.csv', dtype={'sic_lo': int, 'sic_hi': int})
def sic_rate(s):
    if s is None or pd.isna(s): return np.nan
    h = SIC[(SIC.sic_lo <= s) & (SIC.sic_hi >= s)]; return int(h.rating.iloc[0]) if len(h) else 3
W = json.load(open(R + '/name_words.json')); BOR = set(W['boring_tokens']) | set(W['states']); EXT = set(W['exciting_tokens'])
LEG = {'inc', 'corp', 'corporation', 'co', 'ltd', 'llc', 'plc', 'lp', 'the', 'nv', 'sa'}
def nscore(n):
    s = str(n).lower(); s2 = re.sub(r'/[a-z]+/?', ' ', s); t = re.findall(r'[a-z]+', s2)
    if not t: return np.nan, 0
    b = sum(x in BOR for x in t); e = sum(1 for x in t if x in EXT or any(x.startswith(p) for p in W['exciting_prefixes'])) + sum(x in s for x in W['exciting_substrings'])
    unp = int(not re.search('[aeiouy]', t[0]) or bool(re.search('[bcdfghjklmnpqrstvwxz]{4,}', t[0])))
    lng = int(len(' '.join(x for x in t if x not in LEG)) > 20)
    return b - e - unp - lng, unp + lng
def pit_name(c, d):
    v = SUB.get(c)
    if v is None: return None
    for f in v['former']:
        fr = pd.Timestamp(f['from'][:10]) if f.get('from') else pd.Timestamp('1900-01-01'); to = pd.Timestamp(f['to'][:10]) if f.get('to') else pd.Timestamp('2100-01-01')
        if fr <= d <= to: return f['name']
    return v['name']
U = U0.dropna(subset=['cik']).copy(); U['cik'] = U.cik.astype(int)
U['sicn'] = U.cik.map(lambda c: pd.to_numeric(SUB.get(c, {}).get('sic'), errors='coerce'))
U['A'] = U.sicn.map(lambda s: sic_rate(s))
U['pname'] = [pit_name(c, m.to_timestamp(how='end')) for c, m in zip(U.cik, U.mp)]
NS = {n: nscore(n) for n in set(U.pname.dropna())}; U['B'] = U.pname.map(lambda n: NS.get(n, (np.nan, 0))[0]); U['pen'] = U.pname.map(lambda n: NS.get(n, (np.nan, 0))[1])
# true age
rit = pd.read_excel(f'{D}/data/IPO-age.xlsx'); rit['perm'] = pd.to_numeric(rit['CRSP Perm'], errors='coerce'); rit['fy'] = pd.to_numeric(rit.Founding, errors='coerce')
rit['od'] = pd.to_datetime(rit['offer date'].astype(str), format='%Y%m%d', errors='coerce'); rit = rit[(rit.fy > 1700) & (rit.fy < 2030)]
perm = pd.concat([pd.read_csv(f'{D}/repos/sp500-data/' + f) for f in ['crsp_permnos.csv', 'pre1996/members_19960102.csv', 'pre1996/membership.csv']])[['label', 'permno']].drop_duplicates('label')
perm['label'] = perm.label.str.replace('_crsp', '', regex=False)
lp = perm.drop_duplicates('label').set_index('label').permno; rf = rit.drop_duplicates('perm').set_index('perm')
wd = pd.read_parquet(f'{D}/data/wikidata_cik.parquet').dropna(subset=['inc']); wd['cik'] = wd.cik.astype(int)
wd['iy'] = pd.to_numeric(wd.inc.str[:4], errors='coerce'); wdy = wd[(wd.iy > 1600)].groupby('cik').iy.min()
lab = U[['label', 'cik']].drop_duplicates('label').set_index('label')
fy, src, od = {}, {}, {}
for l, c in lab.cik.items():
    p = lp.get(l)
    if p in rf.index: fy[l], src[l], od[l] = rf.at[p, 'fy'], 'ritter', rf.at[p, 'od']; continue
    if c in wdy.index: fy[l], src[l] = wdy[c], 'wikidata'; continue
    cand = [first_px.get(l), pd.Timestamp(SUB[c]['first']) if c in SUB and SUB[c].get('first') else None]
    cand = [x for x in cand if x is not None and pd.notna(x)]
    if cand: fy[l], src[l] = min(cand).year + min(cand).dayofyear / 366, 'lower_bound'
U['fy'] = U.label.map(fy); U['age_src'] = U.label.map(src)
U['C'] = U.mp.dt.year + (U.mp.dt.month - 0.5) / 12 - U.fy; U.loc[U.C < 0, 'C'] = 0
lst = {l: min([x for x in [od.get(l), first_px.get(l)] if x is not None and pd.notna(x)], default=pd.NaT) for l in lab.index}
U['list_dt'] = U.label.map(lst); U['yrs_list'] = (U.mp.dt.to_timestamp(how='end') - U.list_dt).dt.days / 365.25
U['recent_ipo'] = (U.yrs_list < 3).astype(float)
U = U.dropna(subset=['A', 'B', 'C'])
U = U[(U.mp + 1 <= DEND) | (U.mp + 1 >= CST)]  # 2010-2012 excluded
def pct(d, c, by='mp'): return d.groupby(by)[c].rank(pct=True, method='average')
def dec(p): return np.ceil(p * 10).clip(1, 10)
for c in 'ABC': U[c + 'p'] = pct(U, c); U[c + 'd'] = dec(U[c + 'p'])
U['cs'] = U[['Ad', 'Bd', 'Cd']].mean(axis=1); U['cp'] = pct(U, 'cs'); U['cd'] = dec(U.cp)
U['cz'] = U.groupby('mp').cs.transform(lambda s: (s - s.mean()) / s.std()); U['rate'] = 0.001
# ---------- engine ----------
def leg(d, mask, minn=30):
    x = d[mask]; n = x.groupby('mp').size(); x = x[x.mp.map(n) >= minn]
    x = x.assign(w=1 / x.mp.map(n)); Wp = x.pivot_table(index='mp', columns='label', values='w', aggfunc='sum').fillna(0)
    full = pd.period_range(Wp.index.min(), Wp.index.max(), freq='M'); Wp = Wp.reindex(full).fillna(0)
    cost = Wp.diff().abs().fillna(Wp).sum(axis=1) * 0.001; g = (x.w * x.r).groupby(x.mp).sum().reindex(full)
    g.index = g.index + 1; cost.index = cost.index + 1; keep = Wp.sum(axis=1).values > 0
    return g[keep], cost[keep]
def ls(d, lm, sm_, minn=30):
    gl, cl = leg(d, lm, minn); gs, cs = leg(d, sm_, minn); g = (gl - gs).dropna(); return g, g - cl.reindex(g.index) - cs.reindex(g.index)
def nw(x, X=None):
    x = pd.Series(x).dropna()
    if X is not None: x = x[x.index.isin(X.dropna().index)]
    Xm = np.ones((len(x), 1)) if X is None else sm.add_constant(X.reindex(x.index).values)
    r = sm.OLS(x.values, Xm).fit(cov_type='HAC', cov_kwds={'maxlags': 12}); return r.params[0], r.bse[0], r.tvalues[0], r.pvalues[0]
def dsr(x, N, var_sr):
    x = pd.Series(x).dropna(); sr = x.mean() / x.std(); n = len(x); g = 0.5772
    sr0 = math.sqrt(max(var_sr, 1e-12)) * ((1 - g) * stats.norm.ppf(1 - 1 / N) + g * stats.norm.ppf(1 - 1 / (N * math.e)))
    sk, ku = stats.skew(x), stats.kurtosis(x, fisher=False)
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr ** 2, 1e-9))))
DES = lambda s: s[s.index <= DEND]; CON = lambda s: s[s.index >= CST]
RES, SER = [], {}
def evaluate(tid, net, gross=None, alpha=True, note=''):
    net = net.dropna(); net = net[(net.index <= DEND) | (net.index >= CST)]; sd, sc = DES(net), CON(net)
    if len(sd) < 120 or len(sc) < 60: RES.append(dict(trial=tid, grade='INSUFFICIENT', note=note + f' months {len(sd)}/{len(sc)}')); return
    rec = dict(trial=tid, n_d=len(sd), n_c=len(sc), period=f'{net.index.min()}..{net.index.max()}')
    for k, s in [('d', sd), ('c', sc), ('all', net)]:
        b, se, t, p = nw(s); rec.update({f'net_{k}': 12 * b, f't_{k}': t})
        a, ase, at, ap = nw(s, FAC) if alpha else (b, se, t, p)
        rec.update({f'alpha_{k}': 12 * a, f'alpha_t_{k}': at, f'alpha_p_{k}': ap, f'alpha_lo_{k}': 12 * (a - 1.96 * ase), f'alpha_hi_{k}': 12 * (a + 1.96 * ase)})
    if gross is not None: rec['gross_all'] = 12 * gross.dropna().mean()
    rec['p_bonf'] = min(1, rec['alpha_p_all'] * NT); rec['mde80'] = 2.8 * (rec['alpha_hi_all'] - rec['alpha_lo_all']) / 3.92
    if not (rec['net_d'] > 0 and rec['net_c'] > 0) or rec['net_all'] <= 0: g = 'REJECTED'
    elif rec['alpha_p_all'] < A and rec['alpha_all'] >= 0.02 and rec['alpha_t_all'] > 0: g = 'VALIDATED'
    else: g = 'PROMISING'
    rec['grade'] = g; rec['informative_null'] = bool(g != 'VALIDATED' and rec['alpha_hi_all'] < 0.02); rec['note'] = note
    RES.append(rec); SER[tid] = net
SURV = 'prices survivorship-free; scored subset under-covers dead firms'
g1, n1 = ls(U, U.cd >= 8, U.cd <= 3); evaluate('B2-T1a', n1, g1, note=SURV)
gl, cl = leg(U, U.cd >= 8); gu, _ = leg(U, U.cd > 0); t1b = (gl - gu).dropna(); evaluate('B2-T1b', t1b - cl.reindex(t1b.index), t1b, note=SURV)
for tid, c in [('B2-T2a', 'Ap'), ('B2-T2b', 'Bp'), ('B2-T2c', 'Cp')]:
    g, n = ls(U, U[c] > 0.7, U[c] <= 0.3); evaluate(tid, n, g, note=SURV)
# T2d KF49
z = zipfile.ZipFile(io.BytesIO(get(KF + 'Siccodes49.zip', 'Siccodes49.zip'))); sl = z.read(z.namelist()[0]).decode('latin1').splitlines()
ind, cur = {}, None
for l in sl:
    m1 = re.match(r'^\s*(\d+)\s+(\S+)\s+', l); m2 = re.match(r'^\s+(\d{4})-(\d{4})', l)
    if m1 and not m2: cur = m1.group(2); ind[cur] = []
    elif m2 and cur: ind[cur] += list(range(int(m2.group(1)), int(m2.group(2)) + 1))
rat = {k: np.mean([sic_rate(s) for s in v]) if v else np.nan for k, v in ind.items()}
K49 = kfm('49_Industry_Portfolios_CSV'); K49 = K49.where(K49 > -99) / 100; K49.columns = [c.strip() for c in K49.columns]
rt = pd.Series({c: rat.get(c, np.nan) for c in K49.columns}).dropna(); rp_ = rt.rank(pct=True); Lg, Sg = rp_[rp_ > 0.7].index, rp_[rp_ <= 0.3].index
kl, ks = K49[Lg], K49[Sg]; ok = (kl.notna().sum(axis=1) >= 5) & (ks.notna().sum(axis=1) >= 5)
wl = kl.notna().div(kl.notna().sum(axis=1), axis=0); ws = ks.notna().div(ks.notna().sum(axis=1), axis=0)
cost49 = (wl.diff().abs().sum(axis=1) + ws.diff().abs().sum(axis=1)) * 0.001
g49 = (kl.mean(axis=1) - ks.mean(axis=1))[ok]; n49 = (g49 - cost49.reindex(g49.index).fillna(0))
evaluate('B2-T2d', n49, g49, note=f'KF49 portfolio level, survivorship-free, industry component only; long {list(Lg)}; short {list(Sg)}; alpha from 1963-07')
evaluate('B2-T3a', n1, g1, note='same series as T1a; ' + SURV)
X = U.copy(); ctl = ['mom', 'vol3']
for c in ctl: X[c] = X.groupby('mp')[c].transform(lambda s: s.clip(s.quantile(.01), s.quantile(.99)))
fm = {}
for mp, x in X.dropna(subset=ctl + ['cz', 'r']).groupby('mp'):
    if len(x) < 100: continue
    b = sm.OLS(x.r.values, sm.add_constant(x[['cz'] + ctl].values)).fit().params[1]
    fm[mp + 1] = b * (x.loc[x.cd >= 8, 'cz'].mean() - x.loc[x.cd <= 3, 'cz'].mean())
evaluate('B2-T3b', pd.Series(fm), alpha=False, note='FM, controls mom+vol only (size/value/prof/inv unavailable pre-2009); gross')
for tid, why in [('B2-T4a', 'no free B/M before 2009'), ('B2-T4b', 'no free GP/A before 2009'), ('B2-T6', 'S&P 500 has no small banks; no market caps')]:
    RES.append(dict(trial=tid, grade='INSUFFICIENT', note='by construction: ' + why))
reg = pd.DataFrame(index=n1.index); sig = n1.index - 1
reg['y10_up'] = (G10.diff(6).reindex(sig) > 0).values; med = BAA.rolling(120, min_periods=60).median()
reg['baa_hi'] = (BAA > med).reindex(sig).values; reg['rec'] = (REC.reindex(n1.index) == 1).values
st_ = []
for c in ['y10_up', 'baa_hi', 'rec']:
    for v in [True, False]:
        s = n1[(reg[c] == v).values]; s = s[(s.index <= DEND) | (s.index >= CST)]; nd, nc = len(DES(s)), len(CON(s))
        if nd < 12 or nc < 12: st_.append(dict(state=f'{c}={v}', n_d=nd, n_c=nc, grade='INSUFFICIENT')); continue
        a, ase, at, ap = nw(s, FAC); md, mc = DES(s).mean() * 12, CON(s).mean() * 12
        g = 'REJECTED' if not (md > 0 and mc > 0 and s.mean() > 0) else ('VALIDATED' if ap < 0.05 / 72 and a * 12 >= 0.02 and at > 0 else 'PROMISING')
        st_.append(dict(state=f'{c}={v}', n_d=nd, n_c=nc, net_d=md, net_c=mc, alpha=12 * a, alpha_t=at, alpha_p=ap, grade=g))
ST = pd.DataFrame(st_); el = ST[ST.grade != 'INSUFFICIENT']
g5 = 'INSUFFICIENT' if el.empty else ('VALIDATED' if (el.grade == 'VALIDATED').any() else ('PROMISING' if (el.grade == 'PROMISING').any() else 'REJECTED'))
RES.append(dict(trial='B2-T5', grade=g5, note='; '.join(f"{r.state}:{r.grade}" for r in ST.itertuples())))
srs = [s.mean() / s.std() for k, s in SER.items()]; vs = np.var(srs)
for r in RES:
    if r['trial'] in SER: r['dsr'] = dsr(SER[r['trial']], len(srs), vs)
RT = pd.DataFrame(RES); RT.to_csv(f'{D}/results.csv', index=False); ST.to_csv(f'{D}/t5_states.csv', index=False)
# ---------- diagnostics ----------
dg = {}
U['sic2'] = U.sicn // 100; U['cpn'] = U.groupby(['mp', 'sic2']).cs.rank(pct=True); _, nn = ls(U, U.cpn > 0.7, U.cpn <= 0.3)
dg['sector_neutral_T1a'] = dict(net_d=12 * DES(nn).mean(), net_c=12 * CON(nn).mean(), alpha=12 * nw(nn, FAC)[0], alpha_t=nw(nn, FAC)[2])
Y = U.dropna(subset=['yrs_list']).copy(); Y['lyl'] = np.log1p(Y.yrs_list.clip(lower=0)); fa = {}
for mp, x in Y.groupby('mp'):
    if len(x) >= 100 and x.recent_ipo.std() > 0: fa[mp + 1] = sm.OLS(x.r.values, sm.add_constant(x[['Cp', 'recent_ipo', 'lyl']].values)).fit().params[1]
    elif len(x) >= 100: fa[mp + 1] = sm.OLS(x.r.values, sm.add_constant(x[['Cp', 'lyl']].values)).fit().params[1]
fa = pd.Series(fa); dg['age_vs_ipo_FM_agepct_coef'] = dict(ann_d=12 * DES(fa).mean(), ann_c=12 * CON(fa).mean(), t_all=nw(fa)[2])
xb = U[~U.sic2.isin([60, 49])]; _, nx = ls(xb, xb.cd >= 8, xb.cd <= 3)
dg['T1a_ex_banks_utils'] = dict(net_d=12 * DES(nx).mean(), net_c=12 * CON(nx).mean(), alpha=12 * nw(nx, FAC)[0], alpha_t=nw(nx, FAC)[2])
sub_ew = U.groupby('mp').r.mean(); sub_ew.index = sub_ew.index + 1; gap = (sub_ew - FULL_EW).dropna()
dg['survivorship_gauge_scoredEW_minus_fullEW'] = dict(ann_d=12 * DES(gap).mean(), ann_c=12 * CON(gap).mean())
X2 = U.dropna(subset=['mom', 'vol3'])
dg['spearman_mom'] = X2.groupby('mp').apply(lambda x: stats.spearmanr(x.cs, x.mom)[0]).mean()
dg['spearman_lowvol'] = X2.groupby('mp').apply(lambda x: stats.spearmanr(x.cs, -x.vol3)[0]).mean()
x = U[U.mp == pd.Period('2005-12', 'M')]; dg['industry_R2_sic2_2005'] = sm.OLS(x.cs.values, pd.get_dummies(x.sic2).astype(float).values).fit().rsquared
for a_, b_ in [('1996-02', '2007-12'), ('2008-01', '2009-12'), ('2013-01', '2030-01')]:
    s = n1[(n1.index >= pd.Period(a_, 'M')) & (n1.index <= pd.Period(b_, 'M'))]; dg[f'T1a_net_{a_}..{b_[:4]}'] = 12 * s.mean()
s = n1[~((n1.index >= pd.Period('1998-01', 'M')) & (n1.index <= pd.Period('2002-12', 'M')))]; dg['T1a_net_ex_dotcom_1998_2002'] = 12 * s.mean(); dg['T1a_alpha_t_ex_dotcom'] = nw(s, FAC)[2]
dg['coverage'] = dict(member_months_1996on=len(U0), scored_member_months=len(U), names_per_month_med_design=float(U[U.mp <= DEND].groupby('mp').size().median()),
                      names_per_month_med_confirm=float(U[U.mp >= CST].groupby('mp').size().median()), dropped_no_next_return=drop_noret,
                      age_src=U.drop_duplicates('label').age_src.value_counts().to_dict(), age_src_member_months=U.age_src.value_counts(normalize=True).round(3).to_dict(),
                      t1a_leg_med=float(U[U.cd >= 8].groupby('mp').size().median()), kf49_rated=len(rt))
json.dump(dg, open(f'{D}/diagnostics.json', 'w'), indent=1, default=float)
pd.set_option('display.width', 260)
cols = ['trial', 'n_d', 'n_c', 'net_d', 'net_c', 'net_all', 'gross_all', 'alpha_d', 'alpha_c', 'alpha_all', 'alpha_lo_all', 'alpha_hi_all', 'alpha_t_all', 'p_bonf', 'mde80', 'dsr', 'grade']
print(RT.reindex(columns=cols).round(3).to_string(index=False)); print(RT[['trial', 'note']].to_string(index=False, max_colwidth=230)); print(ST.round(3).to_string(index=False)); print(json.dumps(dg, default=float))
