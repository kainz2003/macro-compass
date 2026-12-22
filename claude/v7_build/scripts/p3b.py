"""3B: 26 ratios x 7 states cell models (slopes trained on top-500 since 1962, applied to S&P), composites, industry-specific sets. X2/X3 only."""
from cells import *
from multiprocessing import Pool
R26 = ['BM', 'EP', 'SP', 'EntMult', 'cfp', 'roaq', 'RoE', 'GP', 'OperProf', 'Accruals', 'PctAcc', 'sgr', 'AssetGrowth', 'ChangeRoA', 'EarningsSurprise', 'BookLeverage', 'Leverage', 'NetDebtPrice', 'PayoutYield', 'NetPayoutYield', 'ShareIss1Y', 'RD', 'rd_sale', 'grcapx', 'InvGrowth', 'ChNWC']
S7 = ['infl', 'd_rate', 'term', 'credit', 'd_un', 'nfci', 'vol']; E2 = ('X2', 'X3')
def icm(s): return [bsic(s, 'SP', ERAS[e][1])[1] for e in E2]
def work(r):
    sl = slopes(rnk(r, 'L5'), 'L5'); rk_ = rnk(r, 'SP'); P = {None: predict(sl, np.ones(NT), 0)}; base = icm(compose([P[None]], [rk_], 'SP')); out = []; pl = []
    rng = np.random.default_rng(len(r) + ord(r[0]))
    for s in S7:
        ts = terc(ST[s].values); P[s] = predict(sl, ts, 0); q = icm(compose([P[s]], [rk_], 'SP')); out.append((r, s, *base, *q, q[0] - base[0], q[1] - base[1], float(np.nanmax(np.abs(np.nanmean(P[s][ts == 2][-60:], 0) - np.nanmean(P[s][ts == 0][-60:], 0))))))
        sh = np.roll(ts, int(rng.integers(120, NT - 120))); q = icm(compose([predict(sl, sh, 0)], [rk_], 'SP')); pl.append((r, s, q[0] - base[0], q[1] - base[1]))   # placebo: time-shifted state path
    return out, pl, {k: v.astype(np.float32) for k, v in P.items()}
if __name__ == '__main__':
    Y('L5', 3); base_score('T3', 'SP')
    with Pool(3) as p: R = p.map(work, R26, chunksize=1)
    C = pd.DataFrame([x for r in R for x in r[0]], columns=['ratio', 'state', 'pool_X2', 'pool_X3', 'ic_X2', 'ic_X3', 'd_X2', 'd_X3', 'max_spread']); Q = pd.DataFrame([x for r in R for x in r[1]], columns=['ratio', 'state', 'd_X2', 'd_X3']); C.round(5).to_csv(RD + 'p3b_cells.csv', index=False)
    f = lambda d: ((d.d_X2 > 0) & (d.d_X3 > 0)); print('cells beating pooled in both eras', f(C).sum(), 'of', len(C), '| shifted-state placebo', f(Q).sum(), '| by state', C[f(C)].groupby('state').size().to_dict(), 'placebo', Q[f(Q)].groupby('state').size().to_dict()); print('mean dIC', C[['d_X2', 'd_X3']].mean().round(5).to_dict(), 'placebo', Q[['d_X2', 'd_X3']].mean().round(5).to_dict())
    L = Ledger('3B'); T3 = base_score('T3', 'SP'); rk_ = [rnk(r, 'SP') for r in R26]
    for s in [None] + S7[:6] + ['vol']:
        c = compose([x[2][s] for x in R], rk_, 'SP'); np.save(O + f'score_C26_{s}.npy', c); L.test(f'26-ratio composite [{s or "pooled"}]', c, 'state-dependent pay-offs'); L.test(f'26-ratio composite [{s or "pooled"}] + T3', blend(T3, c), 'state-dependent pay-offs')
    SETS = {'banks': (['Money'], ['BM', 'RoE', 'BookLeverage']), 'utilities': (['Utils'], ['PayoutYield', 'Leverage', 'BookLeverage']), 'energy/materials': (['Enrgy', 'Chems', 'Manuf'], ['SP', 'EntMult', 'BM', 'grcapx']), 'tech': (['BusEq', 'Telcm'], ['GP', 'RD', 'rd_sale']), 'health': (['Hlth'], ['RD', 'rd_sale', 'cfp']), 'consumer': (['NoDur', 'Durbl', 'Shops'], ['InvGrowth', 'OperProf', 'ChNWC'])}; allc = np.full(slot.shape, np.nan)
    for n, (se, rs) in SETS.items():
        j = [R26.index(r) for r in rs]; c = compose([R[i][2][None] for i in j], [rk_[i] for i in j], 'SP'); k = np.isin(SEC, [SECT.index(x) for x in se]); cc = rank_pct(np.where(k, c, np.nan), sp); allc = np.where(k, cc, allc); L.test(f'industry set: {n}', np.where(k & np.isfinite(cc) & np.isfinite(T3), .5 * T3 + .5 * cc, T3), 'sector-specific accounting drivers')
    np.save(O + 'score_INDSET.npy', allc); L.test('industry set: all six', np.where(np.isfinite(allc) & np.isfinite(T3), .5 * T3 + .5 * allc, T3), 'sector-specific accounting drivers'); d = L.save(); print(d[['config', 'd_active_X2', 'd_active_X3', 'd_sharpe_X2', 'd_sharpe_X3', 'd_maxdd_X2', 'd_maxdd_X3', 'tier']].round(3).to_string(index=False))
