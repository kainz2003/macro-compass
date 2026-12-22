"""Gap 5: macro states as published at each month end vs revised series; T3, C5, L4 active return by state."""
from g1_costs import *
PS = os.path.expanduser('~/.cache/macro-compass/hist/pitstore/'); Sg = pd.read_pickle(BIG + 'states.pkl'); FR = pickle.load(open(BIG + '../v9/first.pkl', 'rb')) if os.path.exists(BIG + '../v9/first.pkl') else {}
def asof(n, f):
    d = pd.read_parquet(PS + n + '.parquet').sort_values('available_from'); o = {}; ref = d.obs_date.values; r = d.realtime_start.min()
    for m in pd.period_range('1971-06', '2025-11', freq='M'):
        x = d[d.available_from <= m.end_time].drop_duplicates('obs_date', keep='last').set_index('obs_date').value.sort_index(); o[m] = f(x) if len(x) > 13 else np.nan
    return pd.Series(o)
V = pd.DataFrame(dict(d_un=asof('UNRATE', lambda x: x.iloc[-1] - x.asof(x.index[-1] - pd.DateOffset(years=1))), ip=asof('INDPRO', lambda x: (x.iloc[-1] / x.asof(x.index[-1] - pd.DateOffset(years=1)) - 1) * 100))); rev = pd.DataFrame(dict(d_un=Sg.d_un, ip=(Sg.ip / Sg.ip.shift(12) - 1) * 100)).reindex(V.index); nf = pd.read_parquet(PS + 'NFCI.parquet'); print('NFCI real vintages:', nf.realtime_start.nunique(), nf.availability_basis.value_counts().to_dict()); o, q = [], []
for k, cut in (('d_un', 0.), ('ip', 0.)):
    a, b = V[k], rev[k]; j = a.notna() & b.notna(); o.append(dict(state=k, months=int(j.sum()), corr=a[j].corr(b[j]), mean_abs_diff=(a - b)[j].abs().mean(), months_state_differs=float(((a > cut) != (b > cut))[j].mean())))
D = pd.DataFrame(o)
def one(a):
    e, n = a; u, tt = ERAS[e]; s, kw = (T3(u), {}) if n == 'T3' else lead(n, u); r = run(s, u, tt, **kw); x = r['net'] - r['bench']; ix = pd.PeriodIndex([months[t] for t in tt], freq='M'); z = []
    for k in ('d_un', 'ip'):
        for nm, S_ in (('revised', rev), ('as published', V)): h = (S_[k].reindex(ix) > 0).values; ok = S_[k].reindex(ix).notna().values; hi, lo = x[ok & h], x[ok & ~h]; z.append(dict(window=e, line=n, state=k, source=nm, months_high=len(hi), active_high=hi.mean() * 12, active_low=lo.mean() * 12, t_diff=(hi.mean() - lo.mean()) / np.sqrt(hi.var() / len(hi) + lo.var() / len(lo))))
    return z
R = pd.DataFrame([y for z in pmap(one, [(e, n) for e in ('H2', 'R1', 'X2', 'X3') for n in ('T3', 'C5', 'L4')], 2) for y in z]); D.round(4).to_csv(RDD + 'g5_vintages.csv', index=False); R.round(4).to_csv(RDD + 'g5_by_state.csv', index=False); print(D.round(3).to_string(index=False)); P_ = R.pivot_table(index=['window', 'line', 'state'], columns='source', values=['active_high', 'active_low', 't_diff']); print(P_.round(3).to_string())
