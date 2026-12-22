"""B3-B6: text, industry links, price patterns, events. Incremental IC screen, one row per test."""
from scan import *
from scipy.stats import norm
link = json.load(open(O6 + 'permno_link_v7.json')); T0 = mi['2009-01']; END = mi['2024-11'] + 1
R = pd.read_csv(RD + 'signal_registry.csv').set_index('signal'); ALL = np.concatenate([ERAS[e][1] for e in DEV])
def tocube(W):
    W = W.copy(); W.index = pd.DatetimeIndex(W.index).to_period('M'); o = np.full(slot.shape, np.nan, np.float32); col = {}
    for j, tk in enumerate(W.columns):
        if tk in link: col.setdefault(int(np.searchsorted(permno, link[tk])), []).append(j)
    V = W.values.astype(float)
    for r, m in enumerate(W.index):
        if str(m) in mi:
            t = mi[str(m)]
            for q in np.where(sp[t])[0]:
                for j in col.get(slot[t, q], []):
                    if np.isfinite(V[r, j]): o[t, q] = V[r, j]
    return o
TK = pd.read_pickle(O + '../tk_scores.pkl'); GEN = pd.read_pickle(O + '../b3_sig.pkl')['GEN']
# signs fixed here before any return is looked at (prior literature); +1 = high value is good
SG = dict(cos_all=1, cos_1a=1, cos_7=1, new_1a=-1, dlen_all=-1, lazy_composite=1, sec_comment_letters_12m=-1, sec_comment_rounds_12m=-1, restatement_402_24m=-1, auditor_change_401_12m=-1, late_filing_nt_12m=-1, earnings_announcement_reaction=1, pension_discount_rate_vs_industry=-1, pension_funded_status_to_mcap=1, unrecognised_tax_benefits_to_assets=-1, valuation_allowance_change=-1, effective_tax_rate_change=-1, deferred_revenue_growth_to_sales=1)
LINK = ['IndMom', 'iomom_cust', 'iomom_supp', 'CustomerMomentum', 'retConglomerate', 'EarnSupBig']; PRC = ['High52', 'MaxRet', 'ReturnSkew', 'ReturnSkew3F', 'IdioVol3F', 'IdioVolAHT', 'RealizedVol', 'ResidualMomentum', 'MomSeasonShort', 'MomSeason', 'MomOffSeason', 'MomVol', 'Mom6m', 'MomRev', 'STreversal', 'Coskewness', 'CoskewACX', 'BetaTailRisk', 'PriceDelaySlope', 'IntMom', 'TrendFactor']; EVT = ['EarningsSurprise', 'RevenueSurprise', 'AnnouncementReturn', 'NumEarnIncrease', 'DivInit', 'DivOmit', 'Spinoff', 'ShareRepurchase', 'ChNAnalyst', 'REV6', 'AnalystRevision', 'UpRecomm', 'DownRecomm', 'ChangeInRecommendation', 'DelBreadth']
def f(a):
    fam, n, v, state = a; x = R_(np.where(sp, tocube((TK if n in TK else GEN)[n]) * SG[n], np.nan)) if v == 'own' else S(n)
    if state == '3m change': x = R_(x - lagk(x, 3))
    if state == 'x C5': x = R_(np.asarray(x, float) * C5())
    e_ = ('X2', 'X3') if v == 'own' else DEV; tt = np.concatenate([ERAS[e][1] for e in e_]); o = inc_ic(x, tt); r = dict(family=fam, config=f'{n}{" " + state if state else ""}', signal='' if v == 'own' else n, coverage=round(float(np.isfinite(x[tt][sp[tt]]).mean()), 2))
    for e in e_: r[f'inc_{e}'], r[f't_{e}'] = tst(o[ERAS[e][1], 0])
    r['inc'], r['t'] = tst(o[tt, 0]); r['same_sign'] = sum(r.get(f'inc_{e}', 0) > 0 for e in DEV); r['n_eras'] = len(e_); return r
if __name__ == '__main__':
    ctl(); ok = lambda L_: [s for s in L_ if s in R.index and R.direction.notna()[s]]; J = [('B3 text' if n in TK else 'B6 events', n, 'own', st) for n in list(TK) + list(GEN) for st in ('', '3m change')] + [(fam, s, 'osap', st) for fam, L_ in (('B4 industry links', LINK), ('B5 price patterns', PRC), ('B6 events', EVT)) for s in ok(L_) for st in ('', 'x C5')]
    F = pd.DataFrame(pmap(f, J, int(sys.argv[1]))); P = pd.read_csv(RD + 'placebo_ratios.csv').t; F['q'] = np.nan
    for g_, i in F.groupby('family').groups.items(): F.loc[i, 'q'] = bh(2 * norm.sf(F.loc[i, 't'].abs()))
    F['lead'] = (F.t > 1.78) & (F.q <= .1) & (F.same_sign >= 2); F.sort_values('t', ascending=False).round(5).to_csv(RD + 'ledger_B07_B3toB6.csv', index=False); print('skipped (undocumented or absent):', [s for s in LINK + PRC + EVT if s not in ok(LINK + PRC + EVT)]); print(len(F), 'tests, leads', int(F.lead.sum()), 'missing t', int(F.t.isna().sum())); print(F.groupby('family').agg(n=('t', 'size'), mean_t=('t', 'mean'), leads=('lead', 'sum'), minq=('q', 'min')).round(2).to_string()); print(F.sort_values('t', ascending=False).head(16)[['family', 'config', 'coverage', 'inc_R1', 'inc_X2', 'inc_X3', 't', 'q', 'lead']].round(3).to_string(index=False))
