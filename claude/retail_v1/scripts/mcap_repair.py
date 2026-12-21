"""Causal market-cap repair (zero trials): implied shares = mcap/close; a month whose implied shares deviate > 3x from the
trailing 12-month median of earlier months is replaced by that median; then names whose turnover (12m dollar volume / mcap)
is < 1% or > 50x the cross-sectional median turnover get mcap = dvol_12m / median turnover. Gate: cap-weighted S&P reconstruction
vs ^SP500TR 2010-07..2015-12 (CAGR gap <= 1%/yr, corr >= 0.99, tracking error <= 2%)."""
import pickle, json, numpy as np, pandas as pd
from compass.hist import study as ST
import sys; sys.path.insert(0, '/home/user/macro-compass/claude/v5_search/scripts')
from v5lib import O, S, portfolio
ctx = pickle.load(open(O + 'ctx.pkl', 'rb')); c1 = ctx['S1']
d = pickle.load(open(O + 's1raw.pkl', 'rb')); F = pickle.load(open(S + 'F.pkl', 'rb')); P = pickle.load(open(S + 'P_jb.pkl', 'rb'))
mask = F['mask']; m = d['mcap'].reindex_like(mask)
close = P['close'].reindex(index=m.index, columns=m.columns)
sh = m / close
ref = sh.shift(1).rolling(12, min_periods=3).median()
bad1 = ((sh / ref > 3) | (sh / ref < 1 / 3)) & ref.notna()
sh2 = sh.mask(bad1, ref)
m2 = sh2 * close
dv = pd.read_pickle(ST.store.path('study', 'dvol.pkl.gz')).reindex_like(mask)
dv12 = dv.rolling(12, min_periods=3).mean() * 12
turn = dv12 / m2
med = turn.where(mask).median(axis=1)
rel = turn.div(med, axis=0)
bad2 = ((rel < 0.01) | (rel > 50)) & mask & dv12.notna()
m3 = m2.mask(bad2, dv12.div(med, axis=0))
m3 = m3.where(m3.notna(), dv12.div(med, axis=0))          # missing mcap -> dollar-volume implied
out = {'flag_spike': int((bad1 & mask).sum().sum()), 'flag_turnover': int(bad2.sum().sum()),
       'max_mcap_pre2016_bn': float(m3.where(mask).loc[:'2015'].max().max() / 1e9)}
sp = c1['sp']
for nm, mc in (('raw', m), ('repaired', m3)):
    cx = dict(c1, mcap=mc)
    for per in (('2010-07', '2015-12'), ('2016-01', '2026-10')):
        mm = mask.loc[per[0]:per[1]].index
        r = portfolio(pd.DataFrame(1.0, index=mask.index, columns=mask.columns).where(mask), cx, mm, 'buy', q=1.0, wt='cap')['gross']
        s = sp.reindex(mm); ok = r.notna() & s.notna()
        cg = lambda x: (1 + x).prod() ** (12 / len(x)) - 1
        out[f'{nm} {per[0]}'] = {'cagr': cg(r[ok]), 'sp_cagr': cg(s[ok]), 'corr': r[ok].corr(s[ok]), 'te': (r[ok] - s[ok]).std() * np.sqrt(12)}
g = out['repaired 2010-07']; out['gate_pass'] = bool(abs(g['cagr'] - g['sp_cagr']) <= 0.01 and g['corr'] >= 0.99 and g['te'] <= 0.02)
pickle.dump(m3, open(O + 'mcap_repaired.pkl', 'wb'))
json.dump(out, open('/home/user/macro-compass/claude/retail_v1/mcap_repair.json', 'w'), indent=1, default=float)
print(json.dumps(out, indent=1, default=float))
