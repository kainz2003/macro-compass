"""v4plus_v1: frozen v4 + pre-registered layers L1-L4 (research only; v4 untouched). Inputs: scratch caches of the post-v4 programme."""
import pickle, json, math, numpy as np, pandas as pd
from compass.hist import postv4 as V, candidate as C, study as ST
S = '/tmp/claude-0/s/649389484484/scratchpad/'
P = pickle.load(open(S + 'P_jb.pkl', 'rb')); F = pickle.load(open(S + 'F.pkl', 'rb')); v4 = pickle.load(open(S + 'v4_scores.pkl', 'rb'))
mask, bl4, START = F["mask"], v4["blend4"], "2016-01-01"
b3 = pickle.load(open(S + 'b3_sig.pkl', 'rb'))["GEN"]
warn = ((b3["late_filing_nt_12m"] < 0) | (b3["restatement_402_24m"] < 0)).reindex_like(mask).fillna(False)
R = F["R"]; q = (R["gpa"].rank(axis=1, pct=True) + R["lowvol"].rank(axis=1, pct=True)) / 2
FR = pickle.load(open(S + 'fac/data/all.pkl', 'rb'))["FR"]; curve = (FR["GS10"] - FR["TB3MS"]); curve.index = curve.index.to_timestamp(how='end').normalize()
cs = curve.reindex(pd.DatetimeIndex(sorted(set(curve.index) | set(mask.index)))).ffill().shift(1).reindex(mask.index)  # previous month's value
defensive = (cs < 1.0)
sp, rf = C.sp500_tr(P["me"]), C.tbill(P["me"]); spi = (1 + sp.fillna(0)).cumprod(); trend_off = (spi < spi.rolling(10).mean())
def score_buy(l3):
    s = bl4.rank(axis=1, pct=True)
    if l3: s = s.where(~defensive.reindex(s.index).fillna(False).values[:, None].repeat(s.shape[1], 1), 0.5 * s + 0.5 * q.reindex_like(s))
    return s
def build(l1, l2, l3, l4):
    sb = score_buy(l3); ss = bl4.rank(axis=1, pct=True)
    if l2: ss = ss.where(~warn, -1.0)
    buf = 0.2 if l1 else 0.0
    Lb = V.lists(sb, mask, START, buffer=buf, exclude=warn if l2 else None); Ls = V.lists(ss, mask, START, buffer=buf, side="sell")
    rb = V.run_pf(V.weights(Lb), P, cost_bp=25); rs = V.run_pf(V.weights(Ls), P, cost_bp=25)
    net = rb["net"].copy()
    if l4:
        off = trend_off.astype(float).shift(1).reindex(net.index).fillna(0).astype(bool); sw = off.astype(int).diff().abs().fillna(0)
        net = net.where(~off, rf.reindex(net.index)) - sw * 0.001
    return dict(net=net, gross=rb["gross"], sell=rs["gross"], to=rb["turnover"].mean(), Lb=Lb, Ls=Ls)
def sharpe(r): x = (r - rf.reindex(r.index)).dropna(); return x.mean() / x.std() * math.sqrt(12)
def mdd(r): w = (1 + r.dropna()).cumprod(); return float((w / w.cummax() - 1).min())
CFG = {"V0": (0, 0, 0, 0), "V4P-L1": (1, 0, 0, 0), "V4P-L2": (0, 1, 0, 0), "V4P-L3": (0, 0, 1, 0), "V4P-L4": (0, 0, 0, 1), "V4P-L123": (1, 1, 1, 0), "V4P-ALL": (1, 1, 1, 1)}
RES = {k: build(*v) for k, v in CFG.items()}
f12 = ST.forward_returns(P["rets"], P["delist"], 12).reindex(index=P["me"], columns=P["uni"].columns)
def ps12(L): return np.nanmean([f12.loc[d].reindex(n).mean() for d, n in L.items() if d in f12.index and d <= f12.index[-13]])
b0 = RES["V0"]; rng = np.random.default_rng(5); out = []
for k, r in RES.items():
    idx = r["net"].dropna().index.intersection(b0["net"].dropna().index)
    a, b_ = r["net"][idx], b0["net"][idx]; spa, spb = (r["gross"] - r["sell"])[idx], (b0["gross"] - b0["sell"])[idx]; rfv = rf.reindex(idx)
    d0 = (sharpe(a) - sharpe(b_), mdd(a) - mdd(b_), 12 * (spa.mean() - spb.mean())); bs = []
    T = len(idx)
    for _ in range(2000):
        ix = np.concatenate([np.arange(s, s + 12) % T for s in rng.integers(0, T, T // 12 + 1)])[:T]
        A, Bv, rv = a.values[ix], b_.values[ix], rfv.values[ix]; ea, eb = A - rv, Bv - rv
        wa, wb = np.cumprod(1 + A), np.cumprod(1 + Bv)
        bs.append((ea.mean() / ea.std() * math.sqrt(12) - eb.mean() / eb.std() * math.sqrt(12), (wa / np.maximum.accumulate(wa) - 1).min() - (wb / np.maximum.accumulate(wb) - 1).min(), 12 * (spa.values[ix] - spb.values[ix]).mean()))
    bs = np.array(bs); ci = lambda j: (float(np.percentile(bs[:, j], 2.5)), float(np.percentile(bs[:, j], 97.5)))
    pv = lambda j: float(max(2 * min((bs[:, j] <= 0).mean(), (bs[:, j] >= 0).mean()), 1 / 2000))
    sub = {}
    for nm, (s0, s1) in {"2016-20": ("2016", "2020"), "2021-26": ("2021", "2026")}.items():
        m_ = (idx.year >= int(s0)) & (idx.year <= int(s1))
        sub[nm] = (sharpe(a[m_]) - sharpe(b_[m_]), mdd(a[m_]) - mdd(b_[m_]), 12 * (spa[m_].mean() - spb[m_].mean()))
    rec = dict(id=k, sharpe_net=sharpe(a), maxdd=mdd(a), spread_ann=12 * spa.mean(), excess_vs_sp=12 * (a - sp.reindex(idx)).mean(), buy_beats_sell=float((r["gross"] > r["sell"])[idx].mean()),
               turnover=r["to"], ps12_buy_minus_sell=ps12(r["Lb"]) - ps12(r["Ls"]), dSharpe=d0[0], dSharpe_ci=ci(0), dSharpe_p=pv(0), dMaxDD=d0[1], dMaxDD_ci=ci(1),
               dSpread=d0[2], dSpread_ci=ci(2), dSpread_t=ST.nw_t((spa - spb), 12), sub_2016_20=sub["2016-20"], sub_2021_26=sub["2021-26"])
    if k != "V0":
        imp = [d0[0] > 0, d0[1] > 0, d0[2] > 0]; consistent = all((np.sign(sub["2016-20"][j]) == np.sign(sub["2021-26"][j]) == np.sign(d0[j])) for j in range(3) if imp[j])
        rec["targets_improved"] = int(sum(imp))
        rec["tier"] = "REJECTED" if (d0[0] < 0 or not consistent) else ("FORWARD-TEST CANDIDATE" if all(imp) else "PROMISING")
    out.append(rec)
O = pd.DataFrame(out); O.to_csv(S + 'v4plus_results.csv', index=False)
pickle.dump({k: {kk: v[kk] for kk in ('net', 'gross', 'sell')} for k, v in RES.items()}, open(S + 'v4plus_series.pkl', 'wb'))
pd.set_option('display.width', 260)
print(O[['id', 'sharpe_net', 'maxdd', 'spread_ann', 'excess_vs_sp', 'buy_beats_sell', 'turnover', 'ps12_buy_minus_sell', 'dSharpe', 'dSharpe_ci', 'dMaxDD', 'dSpread', 'dSpread_ci', 'targets_improved', 'tier']].round(3).to_string(index=False))
print(O[['id', 'sub_2016_20', 'sub_2021_26', 'dSharpe_p', 'dMaxDD_ci', 'dSpread_t']].to_string(index=False)); print('defensive share 2016+', float(defensive.loc['2016':].mean()), 'trend-off share', float(trend_off.loc['2016':].mean()))
