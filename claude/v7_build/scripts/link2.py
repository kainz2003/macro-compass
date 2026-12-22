"""Extend ticker->permno links by exact monthly-return fingerprints (panel return vs recovered return, |diff|<0.0006 in >=85% of >=10 months)."""
import numpy as np, pandas as pd, json, pickle, os
O = '/tmp/claude-0/s/649389484484/scratchpad/v7/'; z = np.load(O + 'crsp_rec.npz'); ym = pd.PeriodIndex(z['ym'], freq='M'); R = z['ret']; P = z['permno']
L = pickle.load(open(os.path.expanduser('~/.cache/macro-compass/hist/study/long_panel_1995.pkl'), 'rb')); link = json.load(open(O + '../v6/permno_link.json')); n0 = len(link)
uni = L['uni'].astype(bool); rp = L['rets'].copy(); rp.index = rp.index.to_period('M'); ix = [list(ym).index(p) for p in rp.index if p in ym and p <= pd.Period('2025-11')]; rp = rp.reindex(ym[ix]); Rx = R[ix]
unl = [c for c in uni.columns if uni[c].any() and c not in link]; miss = []
for c in unl:
    v = rp[c].values.astype(np.float32); k = np.isfinite(v) & (np.abs(v) > 1e-6)
    if k.sum() < 10: miss.append(c); continue
    D = np.abs(Rx[k] - v[k][:, None]); f = np.isfinite(D).sum(0); h = (D < 6e-4).sum(0); s = np.where(f >= 10, h / np.maximum(f, 1), 0); j = s.argmax()
    if s[j] >= .85: link[c] = int(P[j])
    else: miss.append(c)
json.dump(link, open(O + '../v6/permno_link_v7.json', 'w')); print('unlinked', len(unl), 'added', len(link) - n0, 'still missing', len(miss), miss[:40])
