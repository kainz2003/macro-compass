"""Gap 4: rebuild the three missing v4 rules from OSAP parts and compare with the frozen features and score on the S&P 500, 2010-15 and 2016-24."""
import g1_costs as C; from g1_costs import *
F = pickle.load(open(C.BIG + '../F.pkl', 'rb')); link = json.load(open(O6 + 'permno_link_v7.json')); u = 'SP'
def slotpanel(df):
    a = np.full(slot.shape, np.nan, np.float32); ix = pd.DatetimeIndex(df.index).to_period('M') if not isinstance(df.index, pd.PeriodIndex) else df.index; r = {str(m): i for i, m in enumerate(ix)}; ci = {}
    for j, t in enumerate(df.columns): ci.setdefault(int(link.get(t, -1)), []).append(j)
    V = df.values.astype(float)
    for t in range(NT):
        i = r.get(str(months[t]))
        if i is None: continue
        for s in np.where(sp[t])[0]:
            q = [V[i, j] for j in ci.get(int(permno[slot[t, s]]), []) if np.isfinite(V[i, j])]
            if q: a[t, s] = q[-1]
    return a
rkI = lambda x, d=1: comp([(x, d)], u) if False else R_(np.where(UN[u], x * d, np.nan), u)
def corr(a, b, tt): o = [pd.Series(a[t]).corr(pd.Series(b[t]), method='spearman') for t in tt if (np.isfinite(a[t]) & np.isfinite(b[t])).sum() > 80]; return np.mean(o) if o else np.nan
if __name__ == '__main__':
    import inspect; print(inspect.signature(R_)); cf, am, bm, ni = raw('cfp'), raw('AM'), sig('BM') if 'BM' in NAMES else raw('BM'), raw('roaq'); at_ = np.exp(am) if np.nanmedian(am) < .7 and np.nanmin(am) < 0 else am; cfp = cf; ocfa = cfp / at_; nia = tmean(ni, 12) * 4; acc = nia - ocfa; accB = raw('Accruals'); pct = raw('PctTotAcc') ; d1 = acc - lagk(acc, 12); d2 = accB - lagk(accB, 12); capg = raw('grcapx1y'); fcfp = cfp; bmr = R_(bm, u); r0 = lambda x: np.where(np.isfinite(x), x, np.nan) - .5
    N = {'accruals': dict(rebuilt=-acc, osap=-accB, pct_acc=-raw('PctAcc')), 'd_accruals': dict(rebuilt=-d1, osap=-d2), 'cheap_x_capex_cut': dict(rebuilt=np.maximum(r0(bmr), 0) * -r0(R_(capg, u)), inv=np.maximum(r0(bmr), 0) * -r0(R_(raw('InvestPPEInv'), u))), 'fcf_x_accrual_gain': dict(rebuilt=np.maximum(r0(R_(cfp, u)), 0) * -r0(R_(d1, u)))}; o = []; best = {}
    for k, V in N.items():
        y = slotpanel(F['R'][k]); q = []
        for n, x in V.items(): x = np.where(np.isfinite(x), x, np.nan); a, b = corr(x, y, ERAS['X2'][1]), corr(x, y, ERAS['X3'][1]); q.append((a, n)); o.append(dict(rule=k, version=n, corr_2010_15=a, corr_2016_24=b, cover_1996_2009=np.isfinite(x[ERAS['R1'][1]][UN[u][ERAS['R1'][1]]]).mean()))
        sg = np.sign(max(q, key=lambda z: abs(z[0]))[0]); best[k] = V[max(q, key=lambda z: abs(z[0]))[1]] * sg
    y = slotpanel(F['R']['issuance']); frozen = T3(u); prox = base8('T3p', u); b9 = np.nanmean(np.stack([R_(best[k], u) for k in ('d_accruals', 'accruals', 'cheap_x_capex_cut', 'fcf_x_accrual_gain')] + [prox, prox]), axis=0)
    for n, x in (('proxy (six rules)', prox), ('proxy + rebuilt rules', b9)): o.append(dict(rule='SCORE', version=n, corr_2010_15=corr(x, frozen, ERAS['X2'][1]), corr_2016_24=corr(x, frozen, ERAS['X3'][1])))
    Fb = np.nanmean(np.stack([slotpanel(F['R'][k]) for k in ('d_accruals', 'accruals', 'fcf_conv', 'issuance', 'sh_yield', 'gpa', 'cheap_x_capex_cut', 'fcf_x_accrual_gain', 'mom_12_1')]), axis=0); o.append(dict(rule='SCORE', version='ceiling: exact nine rules, no trees', corr_2010_15=corr(Fb, frozen, ERAS['X2'][1]), corr_2016_24=corr(Fb, frozen, ERAS['X3'][1])))
    for e in ('X2', 'X3'): 
        for n, x in (('six-rule proxy', prox), ('proxy + rebuilt', b9), ('frozen', frozen)): m = met(run(x, u, ERAS[e][1])); o.append(dict(rule='T3 active ' + e, version=n, corr_2010_15=m['active'], corr_2016_24=m['sharpe']))
    m = met(run(b9, u, ERAS['R1'][1])); o.append(dict(rule='T3 active R1', version='proxy + rebuilt', corr_2010_15=m['active'], corr_2016_24=m['sharpe'])); D = pd.DataFrame(o); D.round(4).to_csv(RDD + 'g4_rules.csv', index=False); print(D.round(3).to_string(index=False)); np.save(O8 + '../v9/b9.npy', b9)
