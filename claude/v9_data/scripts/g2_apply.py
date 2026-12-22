"""Gap 2: reason-specific returns for the missing last month, and their effect on T3, C5, L4. Small caps with V7_DIR/V8_CACHE."""
from g1_costs import *; import v8lib as V8
E = pd.read_csv(BIG + '../v9/exits.csv'); P = pickle.load(open(BIG + '../P_jb.pkl', 'rb')); Cl = P['close'].loc[:, ~P['close'].columns.duplicated()]; q = []
if not SM:
    for r in E[(E.terms == 'cash') & E.cash.notna()].itertuples():
        if r.ticker in Cl and Cl[r.ticker].notna().any(): x = Cl[r.ticker].dropna(); q.append((r.ticker, r.cash / x.iloc[-1] - 1))
    d = np.array([v for _, v in q]); print('cash deals checked', len(d), 'within 1%', (abs(d) < .01).mean().round(3), 'within 3%', (abs(d) < .03).mean().round(3), 'median', np.median(d).round(4)); json.dump(dict(cash_deals=len(d), within1=float((abs(d) < .01).mean()), within3=float((abs(d) < .03).mean()), median=float(np.median(d))), open(RDD + 'g2_cash_terms.json', 'w'))
last = ~np.isfinite(FW) & (NXT < 0) & g; m12 = sig('Mom12m'); pf = np.where(m12 < -.4, .9, np.where(m12 < 0, .3, .05)); base = V8.fwx   # assumed chance of a performance delisting by past return
def mine(policy=None):
    if policy == 'reason': return np.where(last, pf * -.45, FW)          # mergers 0%, performance -45% (midpoint of the published -30% NYSE and -55% Nasdaq)
    if policy == 'worst': return np.where(last & (m12 < 0), -.55, np.where(last, 0., FW))
    return base(policy)
V8.fwx = mine
if __name__ == '__main__':
    o = []
    for e in (('H3',) if SM else ('R1', 'H2', 'X2', 'X3')):
        u, tt = ERAS[e]; mm = UN[u][tt]; ms = (last[tt] & mm).sum() / mm.sum()
        for n in ('T3', 'C5', 'L4'):
            s, kw = (T3(u), {}) if n == 'T3' else lead(n, u); r = dict(window=e, line=n, last_month_missing=ms)
            for p in ('drop', 'loss', 'reason', 'worst'): m = met(V8.run(s, u, tt, policy=p, **kw)); r |= {p + '_active': m['active'], p + '_sharpe': m['sharpe']}
            o.append(r)
    D = pd.DataFrame(o); D.round(4).to_csv(RDD + f'g2_reason_returns_{"small" if SM else "main"}.csv', index=False); print(D.round(4).to_string(index=False))
