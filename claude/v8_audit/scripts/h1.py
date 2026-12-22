"""H1: S&P 500, returns 2025-12..2026-11, own observed panel, frozen v4 score, fundamentals from EDGAR (filed before each month end). 12 months: reported only."""
import os, pickle, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
S0 = '/tmp/claude-0/s/649389484484/scratchpad/'; H = os.path.expanduser('~/.cache/macro-compass/hist/study/'); RD = '/home/user/macro-compass/claude/v8_audit/results/'
c = pd.read_pickle(S0 + 'v6/ctx_all.pkl'); D = [d for d in c['fw1'].index if '2025-11' <= str(d)[:7] <= '2026-10']; tk = c['mask'].columns; ind = c['ind'].reindex(tk) if isinstance(c['ind'], pd.Series) else pd.Series(c['ind']).reindex(tk)
P = pd.concat([pd.read_pickle(H + f'{t}.pkl.gz')[['date', 'ticker', 'item', 'value']] for t in ('pit_table', 'pit_extra', 'pit_more')]); P = P[P.date >= '2024-10-01'].drop_duplicates(['date', 'ticker', 'item']); P['m'] = P.date.dt.to_period('M')
W = {i: d.pivot(index='m', columns='ticker', values='value').reindex(columns=tk) for i, d in P.groupby('item')}; q = lambda i, m: W[i].loc[m] if m in W[i].index else pd.Series(np.nan, tk); px = pd.read_pickle(S0 + 'P_jb.pkl')['adj']; px = px.loc[:, ~px.columns.duplicated()].reindex(columns=tk); R = np.log(px).diff(); mk = R.mean(axis=1); R3, M3 = R.rolling(3).sum(), mk.rolling(3).sum()
def split(mc):
    """the panel gives every share class the whole company's market cap; divide it between classes so the index does not count a company twice"""
    mc = mc.copy()
    for a, b in (('GOOGL', 'GOOG'), ('FOXA', 'FOX'), ('NWSA', 'NWS')):
        if a in mc.index and b in mc.index and np.isfinite(mc[a]) and np.isfinite(mc[b]) and abs(mc[a] / mc[b] - 1) < .1: mc[[a, b]] = mc[[a, b]] / 2
    return mc
rk = lambda x, mem, by=None: (x.where(mem).groupby(ind).rank(pct=True) if by else x.where(mem).rank(pct=True)); nz = lambda x: x.fillna(.5); SC, sel = {}, {}
def ivol(end): r = R[(R.index <= end) & (R.index > end - pd.Timedelta(days=31))]; m = mk.loc[r.index]; b = r.apply(lambda y: y.cov(m)) / m.var(); return (r - np.outer(m, b)).std().where(r.notna().sum() > 14)
def beta(end): r, m = R[R.index <= end], mk[mk.index <= end]; r3, m3 = R3.loc[r.index].tail(1260), M3.loc[r.index].tail(1260); return r3.corrwith(m3).where(r3.notna().sum() > 750) * r.tail(252).std() / m.tail(252).std()
for d in D:
    m = d.to_period('M'); mem = c['mask'].loc[d].astype(bool) & c['mcap'].loc[d].notna() & c['fw1'].loc[d].notna(); mc = c['mcap'].loc[d]; y = m - 12; dl = lambda i: (q(i, m) - q(i, y)).fillna(0); A = q('assets', m)
    bm = rk(q('equity', m).where(q('equity', m) > 0) / mc, mem, 1); gp = rk(q('gross_profit', m) / A, mem, 1); cb = rk((q('operating_income', m) + q('da', m).fillna(0) + q('rnd', m).fillna(0) - dl('receivables') - dl('inventory') + dl('payables')) / A, mem, 1); t3 = rk(c['score_t3'].loc[d], mem); v5 = rk(c['score_v5a'].loc[d], mem); lb = 1 - rk(beta(d), mem, 1); iv = pd.concat([ivol(d - pd.DateOffset(months=12 * k)) for k in range(5)], axis=1); z = rk(-(iv[0] - iv.mean(axis=1)) / iv.std(axis=1, ddof=0).where(iv.notna().sum(axis=1) >= 3), mem, 1) if 0 in iv.columns else None
    c5 = rk((.5 * t3 + .5 * nz(rk(gp * bm, mem, 1))).where(t3.notna()), mem); cb30 = rk((.7 * t3 + .3 * nz(rk(cb * bm, mem, 1))).where(t3.notna()), mem); r3 = np.exp(np.log(px[px.index <= d].iloc[-1]) - np.log(px[px.index <= d - pd.DateOffset(months=3)].iloc[-1])) - 1
    SC[d] = {'T3': t3, 'v5-A': v5, 'C5': c5, 'L1': cb30, 'L2': rk((.8 * c5 + .2 * nz(lb)).where(c5.notna()), mem), 'L3 (tilt off)': cb30, 'L4': rk((.7 * t3 + .3 * nz(z)).where(t3.notna()), mem), 'L5': c5.where(~(r3 < -.25), c5 * .3)}
    if d == D[0]: print('members', int(mem.sum()), 'coverage', {k: round(float(v[mem].notna().mean()), 2) for k, v in dict(T3=t3, BM=bm, GP=gp, CBOP=cb, beta=lb, ivol=z).items()})
def capx(w, k):
    for _ in range(30):
        o = w > k + 1e-9
        if not o.any(): break
        ex = (w[o] - k).sum(); w = w.copy(); w[o] = k; w[~o] += ex * w[~o] / w[~o].sum()
    return w
rows, sr = [], {}
for n in SC[D[0]]:
    w = pd.Series(0., tk); held = set(); net = []; bn = []; en = []; bs = []; tot = 0; top = None
    for i, d in enumerate(D):
        s = SC[d][n].dropna(); f = c['fw1'].loc[d]; mc = split(c['mcap'].loc[d]); mem = c['mask'].loc[d].astype(bool) & f.notna() & mc.notna(); b = mc.where(mem).fillna(0); b = b / b.sum(); cost = 0
        if i == 0 or d.month % 3 == 0:
            pr = s.rank(pct=True); k = 40 if n == 'L1' else int(round(.2 * len(s))); bf = k / len(s) if n == 'L1' else .2; kp = [x for x in pr.sort_values(ascending=False).index if x in held and pr[x] >= 1 - k / len(s) - bf][:k]; kp += [x for x in pr.sort_values(ascending=False).index if x not in kp][:k - len(kp)]; nw = pd.Series(0., tk); nw[kp] = b[kp]; nw /= nw.sum()
            if n == 'L2': bsx, ws = b.groupby(ind).sum(), nw.groupby(ind).sum(); tg = ws.clip((bsx - .05).clip(lower=0), bsx + .05).where(ws > 0, 0); tg /= tg.sum(); nw = nw * ind.map((tg / ws.where(ws > 0)).fillna(0)).fillna(0).astype(float); nw = nw / nw.sum(); j = nw > 0; nw[j] = capx(nw[j], .1)
            cost = (nw - w).abs().sum() * 3e-4; w = nw; held = set(kp); top = w.sort_values(ascending=False).head(4).round(3).to_dict()
        r = f.fillna(0); g = float((w * r).sum() / w[f.notna()].sum()); net.append(g - cost); bn.append(float((b * r).sum())); en.append(float(f[mem].mean())); p = s.rank(pct=True); bs.append(f[p[p > .8].index].mean() - f[p[p <= .2].index].mean()); w = w * (1 + r); w /= w.sum()
    x = np.array(net); cu = np.cumprod(1 + x); rows.append(dict(id=n, ret_12m=cu[-1] - 1, index=np.prod(1 + np.array(bn)) - 1, ew=np.prod(1 + np.array(en)) - 1, sharpe_no_rf=x.mean() / x.std() * 12 ** .5, maxdd=(cu / np.maximum.accumulate(np.r_[1, cu])[1:] - 1).min(), buy_sell=np.nanmean(bs) * 12, top=str(top))); sr[n] = net
sr['bench'] = bn; pickle.dump(sr, open(S0 + 'v8/series_H1.pkl', 'wb')); F = pd.DataFrame(rows); F['vs_T3'] = F.ret_12m - F.ret_12m[0]; F.round(4).to_csv(RD + 'holdout_H1.csv', index=False); print(F.round(3).to_string(index=False))
