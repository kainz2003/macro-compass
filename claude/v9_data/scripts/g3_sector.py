"""Gap 3: SIC in the filing header (point in time) vs today's SIC, coverage by era, and reruns of the sector-dependent settings."""
from g1_costs import *; import v8lib as V8, leads as LD, glob, gzip, re
R = pd.DataFrame(pickle.load(open(BIG + '../v9/edgar.pkl', 'rb'))); R = R[R.kind == 'sic']; M = pickle.load(open(O6 + 'w1.pkl', 'rb')); mask = M['mask'].astype(bool); mask.index = mask.index.to_period('M'); link = json.load(open(O6 + 'permno_link_v7.json')); ys = sorted(R.year.unique()); ok = R[R.sic.notna()].copy(); ok['sic'] = ok.sic.astype(int); ok['cur'] = pd.to_numeric(ok.cur_sic); tot, o = {}, []
for y in ys:
    n = int(mask.loc[str(y)].any().sum()); k = ok[(ok.year == y)]; c = k[k.cur.notna()]; o.append(dict(year=y, members=n, header_sic=len(k), coverage=len(k) / n, same_4digit=(c.sic == c.cur).mean(), same_2digit=(c.sic // 100 == c.cur // 100).mean(), same_division=(c.sic // 1000 == c.cur // 1000).mean()))
D = pd.DataFrame(o); D.round(3).to_csv(RDD + 'g3_coverage.csv', index=False); print(D.round(2).to_string(index=False))
lab = {}; F = pickle.load(open(BIG + '../F.pkl', 'rb')); ind = F['ind'].where(F['ind'].notna(), M['ind'].reindex(F['ind'].index)); ind = pd.concat([ind, M['ind'][~M['ind'].index.isin(ind.index)]]); cur = ok.drop_duplicates('ticker', keep='last').set_index('ticker'); x = pd.DataFrame(dict(s=cur.cur, i=ind.reindex(cur.index))).dropna(); m4 = x.groupby('s').i.agg(lambda v: v.mode().iloc[0]); m2 = x.groupby(x.s // 100).i.agg(lambda v: v.mode().iloc[0]); f = lambda s: m4.get(s, m2.get(s // 100)); ok['sector_pit'] = [f(s) for s in ok.sic]; ok['sector_cur'] = [f(s) if np.isfinite(s) else None for s in ok.cur]; ch = ok[(ok.sector_pit != ok.sector_cur) & ok.sector_pit.notna() & ok.sector_cur.notna()]; T = pd.DataFrame(dict(member_years=ok.groupby('sector_cur').size(), changed=ch.groupby('sector_cur').size())).fillna(0); T['share_changed'] = T.changed / T.member_years; T = T.sort_values('share_changed', ascending=False); T.round(3).to_csv(RDD + 'g3_sectors_changed.csv'); print(T.round(3).to_string()); NS_ = V8.SEC.copy(); n = 0
for t, d in ch.groupby('ticker'):
    if t not in link: continue
    pm = int(link[t])
    for r in d.itertuples(): 
        a = [i for i in range(NT) if r.year <= months[i].year < (min([y for y in ys if y > r.year] + [2026]))]
        for i in a:
            j = np.where(g[i] & (permno[np.maximum(slot[i], 0)] == pm))[0]; n += len(j); NS_[i, j] = SECT.index(r.sector_pit)
print('stock-months relabelled', n, 'of S&P', int(sp[mi['1996-01']:].sum())); OLD = V8.SEC; o = []
def go(a):
    nm, e, new = a; V8.SEC = LD.SEC = NS_ if new else OLD; globals()['SEC'] = V8.SEC; u, tt = ERAS[e]; V8._REF8.clear(); kw = {}
    s = {'T3 sector +/-5%': T3, 'T3 sector-neutral': T3, 'C5': C5, 'L4': lambda u: lead('L4', u)[0], 'T3 ranked in sector': lambda u: rk_(T3(u), u)}[nm](u)
    if 'sector +/-5' in nm: kw = dict(post=band(.05))
    if 'neutral' in nm: kw = dict(post=band(.0))
    x = run(s, u, tt, **kw); m = met(x); return dict(setting=nm, window=e, labels='point in time' if new else 'before', active=m['active'], sharpe=m['sharpe'], maxdd=m['maxdd'])
Q = pd.DataFrame(pmap(go, [(n_, e, b) for n_ in ('T3 sector +/-5%', 'T3 sector-neutral', 'T3 ranked in sector', 'C5', 'L4') for e in ('R1', 'X2', 'X3') for b in (0, 1)], 2)); Q = Q.pivot_table(index=['setting', 'window'], columns='labels', values=['active', 'sharpe', 'maxdd']); Q.round(4).to_csv(RDD + 'g3_reruns.csv'); print(Q.round(3).to_string())
