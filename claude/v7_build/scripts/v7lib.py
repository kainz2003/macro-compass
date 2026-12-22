"""v7 engine: slot-based [month, slot] arrays. Separate from frozen v4. All scores at month t use data known at t; fw[t] = return of month t+1."""
import json, os, pickle, sys, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
O = os.environ.get('V7_DIR', '/tmp/claude-0/s/649389484484/scratchpad/v7/'); O6 = O + '../v6/'; RD = '/home/user/macro-compass/claude/v7_build/results/'; VD = '/home/user/macro-compass/claude/v7_build/'
SECT = ['NoDur', 'Durbl', 'Manuf', 'Enrgy', 'Chems', 'BusEq', 'Telcm', 'Utils', 'Shops', 'Hlth', 'Money', 'Other']
z = np.load(O + 'cube.npz'); slot, sp, rk, cap, fw, rt, indg, permno = (z[k] for k in ('slot', 'sp', 'rk', 'cap', 'fw', 'rt', 'indg', 'permno')); months = pd.PeriodIndex(z['months'], freq='M')
NT, NS = slot.shape; NAMES = json.load(open(O + 'signames.json')); SIG = np.load(O + 'sig.npy', mmap_mode='r'); g = slot >= 0
if os.environ.get('V7_ELIG', '1') == '1':                                               # drop securities that never have a return (funds, ADRs, REITs); re-rank by cap. S&P members unaffected
    _R = np.load(O + 'crsp_rec.npz'); _e = np.isfinite(_R['ret']).sum(0 if _R['ret'].shape[1] == len(_R['permno']) else 1) > 0; _ok = np.isin(slot, _R['permno'].astype(slot.dtype)) if False else (g & _e[np.searchsorted(_R['permno'], permno)][np.maximum(slot, 0)])
    rk = np.array(rk); _c = np.where(_ok, np.nan_to_num(cap, nan=-1.), -2.); rk = np.where(_ok & (_c > 0), (-_c).argsort(1, kind='stable').argsort(1, kind='stable') + 1, 10 ** 6).astype(np.int64)
ST = pd.read_pickle(O + 'states.pkl').reindex(months); rf = ST['rf'].shift(-1).fillna(0).values; mi = {str(m): i for i, m in enumerate(months)}
def tr(a, b): return np.arange(mi[a], min(mi[b], NT - 1) + 1)
ERAS = {'X2': ('SP', tr('2010-07', '2015-12')), 'X3': ('SP', tr('2016-01', '2024-11')), 'R1': ('SP', tr('1996-01', '2009-12')), 'R2': ('L5', tr('1963-07', '1995-12')), 'R3': ('MID', tr('1996-01', '2024-11')), 'R4': ('SP', tr('2024-12', '2025-11'))}
UN = {'SP': sp, 'L5': g & (rk <= 500), 'MID': g & (rk > 500) & (rk <= 1500)}
# --- permno slot links between months
def _links():
    nxt = np.full(slot.shape, -1, np.int32)
    for t in range(NT - 1):
        pos = np.full(len(permno), -1, np.int32); s = np.where(g[t + 1])[0]; pos[slot[t + 1, s]] = s; q = np.where(g[t])[0]; nxt[t, q] = pos[slot[t, q]]
    return nxt
NXT = _links()
def lagk(a, k):
    """value k months earlier for the same permno (nan if it was outside the cube)"""
    o = np.array(a, np.float32)
    for _ in range(k):
        n = np.full(o.shape, np.nan, np.float32)
        for t in range(NT - 1):
            s = np.where(NXT[t] >= 0)[0]; n[t + 1, NXT[t, s]] = o[t, s]
        o = n
    return o
def sector():
    p = O + 'sector.npy'
    if os.path.exists(p): return np.load(p)
    ctx = pickle.load(open(O6 + 'w1.pkl', 'rb')); F = pickle.load(open(O + '../F.pkl', 'rb')); link = json.load(open(O6 + 'permno_link_v7.json')); src = ctx['ind_src']; known = {}
    for tk, pm in link.items():
        v = F['ind'].get(tk) if tk in F['ind'].index and isinstance(F['ind'].get(tk), str) else (ctx['ind'].get(tk) if str(src.get(tk, '')).lower().find('imput') < 0 else None)
        if isinstance(v, str) and v in SECT: known[int(pm)] = SECT.index(v)
    lab = np.full(len(permno), -1); lab[[np.searchsorted(permno, p) for p in known]] = list(known.values()); base = lab.copy(); out = None
    for _ in range(4):
        vote = np.zeros((len(permno), 12), np.float32); out = np.full(slot.shape, -1, np.int8)
        for t in range(NT):
            s = np.where(g[t] & (indg[t] >= 0))[0]; G = indg[t, s]; L = lab[slot[t, s]]; k = L >= 0; c = np.zeros((G.max() + 1, 12)); np.add.at(c, (G[k], L[k]), 1); best = np.where(c.sum(1) > 0, c.argmax(1), -1)
            out[t, s] = best[G]; ok = best[G] >= 0; np.add.at(vote, (slot[t, s][ok], best[G][ok]), 1)
        lab = np.where(base >= 0, base, np.where(vote.sum(1) > 0, vote.argmax(1), -1))
    s = np.where(g, lab[np.maximum(slot, 0)], -1); out = np.where((s >= 0), s, 11).astype(np.int8); out[~g] = -1
    print('sector: known permnos', len(known), 'labelled share', (s[g] >= 0).mean()); np.save(p, out); return out
SEC = sector()
# --- transforms
def rank_pct(x, m, by=None, min_n=6):
    """cross-sectional percentile in (0,1), optionally inside groups; nan where missing"""
    o = np.full(x.shape, np.nan, np.float32); v = np.where(m & np.isfinite(x), x, np.nan)
    for t in range(x.shape[0]):
        s = np.where(np.isfinite(v[t]))[0]
        if len(s) < 20: continue
        if by is None: grp = [s]
        else: b = by[t, s]; grp = [s[b == k] for k in np.unique(b)]
        for q in grp:
            if len(q) < (min_n if by is not None else 20): continue
            y = v[t, q]; r = pd.Series(y).rank().values; o[t, q] = (r - .5) / len(q)
    return o
_C = {}
def sig(name): return np.array(SIG[NAMES.index(name)])
def rnk(name, u, ind=True, sign=1):
    k = (name, u, ind)
    if k not in _C: _C[k] = rank_pct(sig(name), UN[u], SEC if ind else None)
    return _C[k] if sign > 0 else 1 - _C[k]
def mean_rank(L, min_k):
    a = np.stack(L); n = np.isfinite(a).sum(0); return np.where(n >= min_k, np.nanmean(a, 0), np.nan)
def ewret(u): m = UN[u]; return np.array([np.nanmean(np.where(m[t], fw[t], np.nan)) if m[t].sum() > 50 else np.nan for t in range(NT)])
def bear(u): e = pd.Series(ewret(u)).shift(1); return ((1 + e).rolling(24).apply(np.prod, raw=True) - 1 < 0).values
CORE = [('PctAcc', -1), ('cfpEP', 1), ('ShareIss1Y', -1), ('NetPayoutYield', 1), ('GP', 1), ('Mom12m', 1)]
def _rawcore(n):
    if n == 'cfpEP': a, b = sig('cfp'), sig('EP'); return np.where(b > 0, a / b, np.nan)
    if n == 'NetPayoutYield': a, b = sig('NetPayoutYield'), sig('PayoutYield'); return np.where(np.isfinite(a), a, b)
    return sig(n)
def core_parts(u, roa=False):
    k = ('core', u, roa)
    if k in _C: return _C[k]
    P = {}; br = bear(u)
    for n, s in CORE + ([('roaq', 1)] if roa else []):
        r = rank_pct(_rawcore(n) * s, UN[u], SEC)
        if n == 'Mom12m': r[br] = np.nan
        P[n] = r
    _C[k] = P; return P
def _frozen(name, u):
    """frozen v4-based scores mapped from tickers to slots (S&P, 2010-07+)"""
    c = pickle.load(open(O6 + 'ctx_all.pkl', 'rb')); link = json.load(open(O6 + 'permno_link_v7.json')); d = c[name]; ii = d.index.to_period('M'); o = np.full(slot.shape, np.nan, np.float32); col = {}
    for j, tk in enumerate(d.columns):
        if tk in link: col.setdefault(int(np.searchsorted(permno, link[tk])), []).append(j)
    V = d.values
    for r, m in enumerate(ii):
        if str(m) in mi and str(m) >= '2010-07':
            t = mi[str(m)]; s = np.where(sp[t])[0]
            for q in s:
                for j in col.get(slot[t, q], []):
                    if np.isfinite(V[r, j]): o[t, q] = V[r, j]
    return o
def base_score(w, u):
    """w in T3, V5A (frozen from 2010-07 on S&P, OSAP proxy otherwise) or T3p, V5Ap (proxy throughout)"""
    p = O + f'score_{w}_{u}.npy'
    if os.path.exists(p): return np.load(p)
    s = rank_pct(mean_rank(list(core_parts(u, w.startswith('V5A')).values()), 3), UN[u])
    if u == 'SP' and not w.endswith('p'):
        f = rank_pct(_frozen('score_t3' if w == 'T3' else 'score_v5a', u), UN[u]); a = mi['2010-07']; s[a:] = f[a:]
    np.save(p, s); return s
def blend(*xs, w=None, u='SP'):
    w = w or [1 / len(xs)] * len(xs); a = np.stack([np.nan_to_num(x, nan=.5) * k for x, k in zip(xs, w)]).sum(0); a = np.where(np.isfinite(xs[0]), a, np.nan); return rank_pct(a, UN[u])
# --- engine
def capped(w, c):
    w = w / w.sum(); c = max(c, 1.0001 / len(w))
    for _ in range(30):
        o = w > c + 1e-12
        if not o.any(): break
        ex = (w[o] - c).sum(); w = w.copy(); w[o] = c; f = w < c - 1e-12; w[f] += ex * w[f] / w[f].sum()
    return w
VOLT = None
def tvol():
    global VOLT
    if VOLT is None: v = sig('IdioVol3F'); VOLT = np.where(np.isfinite(v) & (v > 0), v, np.nan)
    return VOLT
def bench(u, tt):
    m = UN[u]; r = np.empty(len(tt))
    for i, t in enumerate(tt): w = np.where(m[t] & np.isfinite(cap[t]), cap[t], 0); x = np.nan_to_num(fw[t]); r[i] = (w * x).sum() / w.sum()
    return r
def run(score, u, tt, q=.2, buf=.2, reb=3, wt='cap', cap_w=None, N=None, mult=None, active=None, post=None, bp=3., delay=0, keepw=False, k=None):
    """long-only list book. wt cap|ew|iv|score|tilt; mult[t,s] confidence multiplier; active[t] share in the book (rest = index);
    N: int or [t] array; post(t, idx, w)->w. Returns dict(net, bench, turn, W)."""
    m = UN[u]; held = np.zeros(NS, bool); w = np.zeros(NS); net, trn = np.empty(len(tt)), np.empty(len(tt)); B = bench(u, tt); W = []; vol = tvol() if wt == 'iv' else None; caphit = []
    for i, t in enumerate(tt):
        cost = 0.
        if i == 0 or months[t].month % reb == 0 or reb == 1:
            td = max(t - delay, 0); sc = score[t] if delay == 0 else SD[t]
            b = np.where(m[t] & np.isfinite(cap[t]), cap[t], 0.); b /= b.sum(); s = np.where((b > 0) & np.isfinite(sc), sc, -1.); c = np.where(s >= 0)[0]
            if len(c) >= 30:
                if wt == 'tilt':
                    pr = np.zeros(NS); pr[c] = (pd.Series(s[c]).rank(pct=True).values - .5) * 2; nw = np.maximum(b * (1 + (k or 1.) * pr), 0); nw /= nw.sum(); sel = nw > 0
                else:
                    pr = np.full(NS, -1.); pr[c] = pd.Series(s[c]).rank(pct=True).values; n = int(round(q * len(c))) if N is None else int(N if np.isscalar(N) else N[t]); n = min(max(n, 1), len(c)); thr = 1 - n / len(c) - (buf if N is None else min(buf, n / len(c)))
                    kp = np.where(held & (pr >= thr))[0]; kp = kp[np.argsort(-pr[kp])][:n]; rest = np.setdiff1d(c, kp); new = rest[np.argsort(-pr[rest])][:n - len(kp)]; ix = np.concatenate([kp, new]); sel = np.zeros(NS, bool); sel[ix] = True; nw = np.zeros(NS)
                    if wt == 'cap': nw[ix] = b[ix]
                    elif wt == 'ew': nw[ix] = 1.
                    elif wt == 'iv': v = vol[t, ix]; v = np.where(np.isfinite(v), v, np.nanmedian(v)); nw[ix] = 1 / v
                    elif wt == 'score': nw[ix] = b[ix] * (pr[ix] - (1 - n / len(c)) + .02).clip(.02)
                    elif wt == 'sqrt': nw[ix] = np.sqrt(b[ix])
                if mult is not None: f = np.nan_to_num(mult[t], nan=1.); nw = nw * f
                nw /= nw.sum()
                if post is not None: nw = post(t, nw, b)
                if cap_w: j = nw > 0; nw[j] = capped(nw[j], cap_w); caphit.append((nw[j] >= cap_w - 1e-9).mean())
                if active is not None: a = active[t]; nw = a * nw + (1 - a) * b
                cost = np.abs(nw - w).sum(); w, held = nw, sel
        r = fw[t]; ok = np.isfinite(r); x = np.where(ok, r, 0.); gross = (w * x).sum() / max(w.sum(), 1e-9); net[i] = gross - cost * bp / 1e4; trn[i] = cost / 2
        if keepw: W.append(w.copy())
        w2 = w * (1 + x); n2 = np.zeros(NS); h2 = np.zeros(NS, bool); j = np.where((w2 > 0) & (NXT[t] >= 0))[0]; n2[NXT[t, j]] = w2[j]; j = np.where(held & (NXT[t] >= 0))[0]; h2[NXT[t, j]] = True; w = n2 / max(w2.sum(), 1e-9); held = h2
    return dict(net=net, bench=B, turn=trn, W=W, tt=tt, caphit=np.mean(caphit) if caphit else 0.)
SD = None
def set_delay(score):
    global SD
    SD = lagk(score, 1)
def met(D):
    n, b, r = D['net'], D['bench'], rf[D['tt']]; c = np.cumprod(1 + n); dd = (c / np.maximum.accumulate(np.r_[1, c])[1:] - 1).min(); cg = c[-1] ** (12 / len(n)) - 1; a = n - b
    return dict(cagr=cg, sharpe=(n - r).mean() / n.std() * 12 ** .5, maxdd=dd, calmar=cg / -dd, active=a.mean() * 12, ir=a.mean() / a.std() * 12 ** .5 if a.std() > 0 else 0, vol=n.std() * 12 ** .5, turn=D['turn'].mean() * 12)
def bsic(score, u, tt):
    bs, ic = [], []
    for t in tt:
        s = np.where(UN[u][t], score[t], np.nan); k = np.isfinite(s) & np.isfinite(fw[t])
        if k.sum() < 50: continue
        r = pd.Series(s[k]).rank(pct=True).values; f = fw[t, k]; bs.append(f[r > .8].mean() - f[r <= .2].mean()); ic.append(np.corrcoef(r, pd.Series(f).rank().values)[0, 1])
    return np.mean(bs) * 12, np.mean(ic)
_REF = {}
def ref(e, w='T3'):
    if (e, w) not in _REF: u, tt = ERAS[e]; D = run(base_score(w, u), u, tt); _REF[e, w] = (D, met(D))
    return _REF[e, w]
def delta(D, e, w='T3'): m = met(D); r = ref(e, w)[1]; return m, {'d_active': m['active'] - r['active'], 'd_sharpe': m['sharpe'] - r['sharpe'], 'd_maxdd': m['maxdd'] - r['maxdd']}
def tier(d):
    """frozen numeric LEAD rule on X2/X3 deltas"""
    if min(d[e]['d_maxdd'] for e in ('X2', 'X3')) < -.03: return 'NO IMPROVEMENT'
    for k, th in (('d_active', .005), ('d_sharpe', .05)):
        a = [d[e][k] for e in ('X2', 'X3')]
        if min(a) > 0 and np.mean(a) >= th: return 'LEAD'
    return 'NO IMPROVEMENT'
class Ledger:
    def __init__(s, block): s.block, s.rows = block, []
    def test(s, name, score, mech='', live=1, overlay=False, **kw):
        d, row = {}, dict(block=s.block, config=name, mechanism=mech, live=live)
        for e in ('X2', 'X3'):
            u, tt = ERAS[e]; D = run(score, u, tt, **kw); m, d[e] = delta(D, e); row |= {f'{k}_{e}': round(float(v), 5) for k, v in (m | d[e]).items()}
        row['tier'] = tier(d); row['min_dsh'] = min(d[e]['d_sharpe'] for e in d); s.rows.append(row); return row
    def save(s): f = pd.DataFrame(s.rows); f.to_csv(VD + f'results/ledger_{s.block}.csv', index=False); return f
def boot(a, b, fn, n=2000, block=6, seed=7):
    rng = np.random.default_rng(seed); T = len(a); ix = (rng.integers(0, T, (n, T // block + 1))[:, :, None] + np.arange(block)).reshape(n, -1)[:, :T] % T; v = np.array([fn(a[i]) - fn(b[i]) for i in ix]); return fn(a) - fn(b), np.quantile(v, .05), np.quantile(v, .95)
f_mean = lambda x: x.mean() * 12
f_sh = lambda x: x.mean() / x.std() * 12 ** .5
