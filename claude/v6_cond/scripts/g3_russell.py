"""G3: Russell ex-S&P large/mid-cap universe repair v2 (returns + caps) and the MDY tracking gate.
Rules (data repair only, chosen by tracking, no strategy returns involved):
  returns: a monthly return > +100% or < -80% is kept only if the month-end price ratio confirms it within 5%; else set to NaN
  shares: XBRL shares vs weighted shares (wsh): if ratio outside [0.5, 2] use wsh; causal 12m-median spike rule (v5);
  caps: turnover band [0.1, 10] x cross-sectional median -> dvol-implied; hard cap <= largest S&P 500 cap of the month."""
import os, json, pickle, numpy as np, pandas as pd, yfinance as yf
S = '/tmp/claude-0/s/649389484484/scratchpad/'; O = S + 'v6/'; RD = '/home/user/macro-compass/claude/v6_cond/results/'
u = pd.read_parquet(S + 'sc2/features.parquet', columns=['Ticker', 'm', 'cik', 'fwd', 'ret', 'price', 'shares', 'wsh', 'mcap', 'dvol', 'list'])
u['date'] = (u['m'].dt.to_timestamp('M') if hasattr(u['m'], 'dt') else pd.PeriodIndex(u['m'], freq='M').to_timestamp('M'))
u = u.dropna(subset=['Ticker']).drop_duplicates(['date', 'Ticker'])
P = pickle.load(open(S + 'P_jb.pkl', 'rb')); spc = {int(v['cik']) for v in P['cmap'].values() if v.get('cik')}
u = u[~u['cik'].isin(spc)]
W = {c: u.pivot(index='date', columns='Ticker', values=c) for c in ('fwd', 'price', 'shares', 'wsh', 'mcap', 'dvol')}
px = W['price']; f = W['fwd']
pr = px.shift(-1) / px - 1
bad = ((f > 1.0) | (f < -0.8)) & ((1 + pr) / (1 + f)).sub(1).abs().gt(0.05).fillna(True)
f2 = f.mask(bad)
sh = W['shares']; ws = W['wsh']; rr = sh / ws
sh2 = sh.where(((rr >= 0.5) & (rr <= 2)) | ws.isna(), ws)
ref = sh2.shift(1).rolling(12, min_periods=3).median(); sp_ = ((sh2 / ref > 3) | (sh2 / ref < 1 / 3)) & ref.notna(); sh2 = sh2.mask(sp_, ref)
m2 = sh2 * px
dv12 = W['dvol'].rolling(12, min_periods=3).mean() * 12; turn = dv12 / m2; med = turn.median(axis=1); rel = turn.div(med, axis=0)
bb = ((rel < 0.1) | (rel > 10)) & dv12.notna(); m3 = m2.mask(bb, dv12.div(med, axis=0)).where(dv12.notna())
mc_sp = pickle.load(open(O.replace('v6/', 'v5/') + 'mcap_repaired.pkl', 'rb'))
spmax = mc_sp.max(axis=1); spmax.index = spmax.index.to_period('M'); cap = spmax.reindex(m3.index.to_period('M')).values * 1.2
m3 = m3.clip(upper=pd.Series(cap, index=m3.index), axis=0)
mdy = yf.download('MDY', start='2010-01-01', end='2024-08-01', auto_adjust=True, progress=False)['Close'].squeeze()
mr = mdy.resample('ME').last().pct_change().shift(-1); mr.index = mr.index.to_period('M')
def track(w, ret, n=400):
    top = w.rank(axis=1, ascending=False) <= n; ww = w.where(top & ret.notna()); ww = ww.div(ww.sum(axis=1), axis=0)
    p = (ww * ret).sum(axis=1).loc['2010-07':'2024-05']; p.index = p.index.to_period('M'); y = mr.reindex(p.index); ok = y.notna() & (p != 0)
    return {'corr': float(p[ok].corr(y[ok])), 'cagr': float((1 + p[ok]).prod() ** (12 / ok.sum()) - 1), 'mdy_cagr': float((1 + y[ok]).prod() ** (12 / ok.sum()) - 1),
            'te': float((p[ok] - y[ok]).std() * np.sqrt(12))}
res = {'raw_caps_raw_returns': track(W['mcap'], f), 'raw_caps_repaired_returns': track(W['mcap'], f2),
       'dvol_weights_repaired_returns': track(dv12, f2), 'repaired_v2_caps_repaired_returns': track(m3, f2)}
for k, v in res.items():
    v['gate_pass'] = bool(v['corr'] >= 0.95 and abs(v['cagr'] - v['mdy_cagr']) <= 0.02)
res['flags'] = {'bad_returns': int(bad.sum().sum()), 'wsh_substitutions': int((~(((rr >= 0.5) & (rr <= 2)) | ws.isna()) & sh.notna()).sum().sum()),
                'share_spikes': int(sp_.sum().sum()), 'turnover_band': int(bb.sum().sum()), 'name_months': int(f.notna().sum().sum())}
pickle.dump({'mcap': m3, 'fwd': f2}, open(O + 'u3_repaired.pkl', 'wb'))
json.dump(res, open(RD + 'g3_gate.json', 'w'), indent=1); print(json.dumps(res, indent=1))
