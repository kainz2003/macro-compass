"""G1/G3 fix: recover firm-level market caps and monthly returns for the whole CRSP universe from public OSAP signals.
cap_t   = mean_{12m}(vol*prc) / VolMkt_t, with vol*prc from exp(DolVol_{t+2})  (DolVol is the log dollar volume lagged 2 months)
return  : Mom6m_t = prod r_{t-5..t-1}, Mom12m_t = prod r_{t-11..t-1}  ->  1+r_t = (1+Mom12m_{t+6})/(1+Mom6m_{t+6})/(1+Mom6m_t),
          and at the end of a firm's life r_t = (1+r_{t-5}) (1+Mom6m_{t+1})/(1+Mom6m_t) - 1.
These are RECONSTRUCTED values (labelled so); the final delisting-month return is not recoverable and is reported as missing.
Signals dated t use data to the end of month t. Recovered r_t uses later-dated rows only to back out a past return."""
import os, numpy as np, polars as pl, pandas as pd
O = '/tmp/claude-0/s/649389484484/scratchpad/v7/'
U = 'https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/Data-Release-2026.10/Firm%20Level%20Characteristics/'
f = O + 'core.parquet'
if not os.path.exists(f):
    pl.scan_parquet(U + 'Predictors.parquet').select(['permno', 'yyyymm', 'Mom6m', 'Mom12m', 'DolVol', 'VolMkt', 'MomSeasonShort', 'IndMom', 'IndRetBig', 'ShareVol']).collect().write_parquet(f)
d = pl.read_parquet(f).to_pandas(); d['m'] = (d.yyyymm // 100) * 12 + d.yyyymm % 100 - 1
m0, m1 = d.m.min(), d.m.max(); P = np.sort(d.permno.unique()); pi = np.searchsorted(P, d.permno.values); mi = (d.m - m0).values
def W(c):
    a = np.full((m1 - m0 + 1, len(P)), np.nan, np.float32); a[mi, pi] = d[c].values; return a
def lead(a, k):
    b = np.full_like(a, np.nan); b[:-k] = a[k:]; return b
def lag(a, k):
    b = np.full_like(a, np.nan); b[k:] = a[:-k]; return b
m6, m12 = W('Mom6m'), W('Mom12m'); alive = np.zeros_like(m6, bool); alive[mi, pi] = True
with np.errstate(all='ignore'):
    r = (1 + lead(m12, 6)) / (1 + lead(m6, 6)) / (1 + m6) - 1
    r[~np.isfinite(r)] = np.nan; src = np.where(np.isfinite(r), 1, 0).astype(np.int8)
    ss = lead(W('MomSeasonShort'), 11)                                      # return lagged 11 months, dated back: independent check
    ok = np.isfinite(r) & np.isfinite(ss); print('return check vs MomSeasonShort: n', ok.sum(), 'share |diff|<1e-3', (np.abs(r - ss)[ok] < 1e-3).mean(), 'corr', np.corrcoef(r[ok], ss[ok])[0, 1])
    fill = ~np.isfinite(r) & np.isfinite(ss); r[fill] = ss[fill]; src[fill] = 2
    for i in range(6, r.shape[0] - 1):                                      # forward recursion for the last months of life
        x = (1 + r[i - 5]) * (1 + m6[i + 1]) / (1 + m6[i]) - 1; g = ~np.isfinite(r[i]) & np.isfinite(x) & alive[i]; r[i, g] = x[g]; src[i, g] = 3
    L2 = lead(W('DolVol'), 2).astype(float); dv = np.exp(L2); vm = W('VolMkt').astype(float); print('sign VolMkt>0', (vm[np.isfinite(vm)] > 0).mean(), 'DolVol median', np.nanmedian(L2))
    s = np.nancumsum(np.where(np.isfinite(dv), dv, 0), 0); n = np.cumsum(np.isfinite(dv), 0)
    s12 = s.copy(); s12[12:] -= s[:-12]; n12 = n.copy(); n12[12:] -= n[:-12]
    cap = np.where((n12 >= 12) & (vm > 0), s12 / n12 / vm, np.nan)
    # implied-share consistency: log(cap) - cumulative log return should move slowly; a value > 1.5x off the trailing 24m median of accepted
    # values is rejected and rolled forward with returns (stock splits do not matter: returns are split-adjusted)
    lr = np.cumsum(np.where(np.isfinite(r), np.log1p(np.maximum(r, -.99)), 0), 0); k = np.log(cap) - lr
    med = np.full_like(k, np.nan); lead_med = np.full_like(k, np.nan)
    import warnings; warnings.simplefilter('ignore')
    for i in range(k.shape[0]):
        med[i] = np.nanmedian(k[max(0, i - 12):i + 13], 0)                  # centred 25m median: error detection on historical share data, not a signal
    bad = np.abs(k - med) > np.log(1.5); print('rejected cap share', bad[np.isfinite(cap)].mean()); cap[bad] = np.nan
# firms in their last 2 months lack lead(DolVol): roll the cap forward with the recovered return (labelled 2)
csrc = np.isfinite(cap).astype(np.int8)
for i in range(cap.shape[0] - 2, -1, -1):                               # early life / rejected months: back out from the next cap (labelled 3)
    g = ~np.isfinite(cap[i]) & np.isfinite(cap[i + 1]) & alive[i] & np.isfinite(r[i + 1]) & (r[i + 1] > -.95); cap[i, g] = cap[i + 1, g] / (1 + r[i + 1, g]); csrc[i, g] = 3
for i in range(1, cap.shape[0]):
    g = ~np.isfinite(cap[i]) & np.isfinite(cap[i - 1]) & alive[i] & np.isfinite(r[i]); cap[i, g] = cap[i - 1, g] * (1 + r[i, g]); csrc[i, g] = 2
idx = pd.PeriodIndex([pd.Period(year=(m0 + k) // 12, month=(m0 + k) % 12 + 1, freq='M') for k in range(m1 - m0 + 1)])
np.savez_compressed(O + 'crsp_rec.npz', ret=r.astype(np.float32), cap=cap.astype(np.float32), alive=alive, src=src, csrc=csrc, permno=P, ym=np.array([str(x) for x in idx]))
last = alive & ~lead(alive.astype(np.float32), 1).astype(bool)
print(idx[0], idx[-1], len(P), 'ret cover', np.isfinite(r)[alive].mean(), 'cap cover', np.isfinite(cap)[alive].mean(), 'by src', {k: int((src == k).sum()) for k in (1, 2, 3)})
import pickle
KF = pickle.load(open('/tmp/claude-0/s/649389484484/scratchpad/fac/data/all.pkl', 'rb')); ff = list(KF['KF']['F-F_Research_Data_Factors_CSV'].values())[0]
ff.index = ff.index.to_period('M') if not isinstance(ff.index, pd.PeriodIndex) else ff.index
def vw(maskf):
    out = []
    for i in range(1, len(idx)):
        c = cap[i - 1]; k = maskf(c) & np.isfinite(r[i]); out.append((np.nansum(c[k] * r[i][k]) / np.nansum(c[k]) if k.sum() > 50 else np.nan))
    return pd.Series(out, index=idx[1:])
def topn(a, b):
    def f(c):
        rk = np.full(len(c), 1e9); g = np.isfinite(c); rk[g] = (-c[g]).argsort().argsort() + 1; return (rk >= a) & (rk <= b)
    return f
V = pd.DataFrame({'all': vw(lambda c: np.isfinite(c)), 'top500': vw(topn(1, 500)), 'mid': vw(topn(501, 1500))}); V['kf_mkt'] = (ff['Mkt-RF'] + ff['RF']).reindex(V.index)
from compass.hist import candidate as C
me = pd.date_range('1988-01-31', '2026-10-31', freq='ME'); sp = C.sp500_tr(me); sp.index = sp.index.to_period('M'); V['sp'] = sp.reindex(V.index)
V.to_pickle(O + 'track.pkl')
for a, b in (('1945', '1962'), ('1963', '1979'), ('1980', '1995'), ('1996', '2009'), ('2010', '2025')):
    x = V.loc[a:b]; print(a, b, 'n', x['all'].count(), 'all~KF', round(x['all'].corr(x.kf_mkt), 4), 'top500~KF', round(x.top500.corr(x.kf_mkt), 4), 'top500~SP', round(x.top500.corr(x.sp), 4), 'ann means', (x.mean() * 12).round(4).to_dict())
