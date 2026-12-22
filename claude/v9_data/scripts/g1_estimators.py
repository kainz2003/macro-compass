"""Gap 1a: known-answer test of two third-party Corwin-Schultz codes (+ Abdi-Ranaldo, Roll) and estimates on real daily highs/lows (Yahoo cache)."""
import os, sys, json, gzip, glob, importlib.util, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
from multiprocessing import Pool
L = os.environ['L']; H = os.path.expanduser('~/.cache/macro-compass/hist/'); RD = '/home/user/macro-compass/claude/v9_data/results/'
def load(p, n): s = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(s); sys.modules[n] = m; s.loader.exec_module(m); return m
RL = load(L + '/tp/RiskLabAI_RiskLabAI.py/src/RiskLabAI/features/microstructural_features/corwin_schultz.py', 'rl'); EL = load(L + '/tp/mariasfondrini_etf-liquidity-lab/src/spreads.py', 'el')
def est(h, l, c):
    """monthly means of: CS daily floor at zero (the usual choice), CS signed then floored per month, CS signed; Abdi-Ranaldo signed-squared; Roll"""
    a = EL.corwin_schultz(h, l, clip_negative=True); s = EL.corwin_schultz(h, l, clip_negative=False); e = (np.log(h) + np.log(l)) / 2; lc = np.log(c); ar = 4 * (lc - e) * (lc - e.shift(-1)); g = h.index.to_period('M'); m = pd.DataFrame(dict(cs_dayfloor=a.groupby(g).mean(), cs_signed=s.groupby(g).mean(), ar2=ar.groupby(g).mean())); m['cs_monthfloor'] = m.cs_signed.clip(lower=0); m['ar'] = np.sqrt(m.ar2.clip(lower=0)); r = RL.corwin_schultz_estimator(h, l, 1); m['risklab'] = (r['Spread'] if hasattr(r, 'columns') and 'Spread' in r else (r.iloc[:, 0] if hasattr(r, 'columns') else r)).groupby(g).mean(); return m
def sim(a):
    sp, vol, sd = a; rng = np.random.default_rng(sd); D, K = 1260, 390; x = np.cumsum(rng.standard_normal((D, K)).ravel() * vol / K ** .5).reshape(D, K); q = rng.choice([-1, 1], (D, K)) * np.log(1 + sp / 2); p = np.exp(4 + x + q); i = pd.bdate_range('2010-01-01', periods=D); m = est(pd.Series(p.max(1), i), pd.Series(p.min(1), i), pd.Series(p[:, -1], i)); o = m.mean(); o['ar_pooled'] = max(m.ar2.mean(), 0) ** .5; return dict(true_bp=sp * 1e4, daily_vol=vol) | {k: round(o[k] * 1e4, 1) for k in ('cs_dayfloor', 'risklab', 'cs_monthfloor', 'cs_signed', 'ar', 'ar_pooled')}
def real(f):
    try:
        b = json.loads(json.load(gzip.open(f))['body'])['chart']['result'][0]; q = b['indicators']['quote'][0]; i = pd.to_datetime(b['timestamp'], unit='s').normalize(); d = pd.DataFrame({k: q[k] for k in ('high', 'low', 'close', 'volume')}, index=i).astype(float).dropna(); d = d[(d.low > 0) & (d.high >= d.low) & (d.volume > 0)]; d = d[~d.index.duplicated()]
        if len(d) < 300 or b['meta'].get('instrumentType') != 'EQUITY': return None
        m = est(d.high, d.low, d.close); g = d.index.to_period('M'); m['dv'] = (d.close * d.volume).groupby(g).mean(); m['px'] = d.close.groupby(g).mean(); m['vol'] = np.log(d.close).diff().groupby(g).std(); m['ticker'] = os.path.basename(f).split('.')[0]; return m[m.index >= '1996-01']
    except Exception: return None
if __name__ == '__main__':
    with Pool(3) as p:
        S = pd.DataFrame(p.map(sim, [(s / 1e4, v, i) for s in (0, 5, 20, 50, 100, 300) for v in (.01, .03) for i in range(3)])).groupby(['true_bp', 'daily_vol']).mean().round(1).reset_index(); S.to_csv(RD + 'g1_known_answer.csv', index=False); print(S.to_string(index=False))
        fs = sorted(x for x in glob.glob(H + 'ext/yahoo_d/*.json.gz')); fs = list(np.random.default_rng(0).permutation(fs)[:2400]); M = pd.concat([x for x in p.imap_unordered(real, fs, 40) if x is not None])
    M.to_pickle(L + '/v9/spread_yahoo.pkl'); M['era'] = np.where(M.index.year < 2001, '1996-2000', np.where(M.index.year < 2010, '2001-09', '2010-26')); M['bucket'] = pd.cut(M.dv, [0, 1e5, 1e6, 5e6, 2e7, 1e8, 1e13], labels=['<0.1m', '0.1-1m', '1-5m', '5-20m', '20-100m', '>100m']); G = M.groupby(['era', 'bucket'])
    T = pd.DataFrame({k: G[k].mean() * 1e4 for k in ('cs_dayfloor', 'cs_monthfloor', 'cs_signed')}); T['ar_pooled'] = np.sqrt(G.ar2.mean().clip(lower=0)) * 1e4; T['median_ar_firm'] = M.groupby(['era', 'bucket', 'ticker']).ar2.mean().clip(lower=0).pow(.5).groupby(['era', 'bucket']).median() * 1e4; T['daily_vol'] = G.vol.median(); T['tickers'] = G.ticker.nunique(); T = T.round(4); T.to_csv(RD + 'g1_spreads_by_volume.csv'); print(T.round(1).to_string())
