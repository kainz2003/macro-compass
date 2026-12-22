"""Batch 3: T-G ensembles and meta-labels, T-H top-N, T-I events and positioning."""
from b2 import *
from sklearn.linear_model import LogisticRegression
PV = lambda: rank_pct(mean_rank([S('CBOperProf'), S('BM'), S('EP')], 2), sp); IA = lambda: rank_pct(np.round(iCB().astype(float) * iBM(), 6), sp, SEC); PT = dict(T3=T3, v5A=V5, C5=C5, PV=PV, IA=IA, CB=CB)
def metalab(b, mode):
    s = SC[b](); y3 = np.load(O + 'fwd3.npy') if os.path.exists(O + 'fwd3.npy') else None; pk = s > .8; bm = bench('SP', np.arange(NT)) if False else np.nan_to_num(np.array([np.nansum(np.where(sp[t], cap[t], 0) * np.nan_to_num(FW[t])) / max(np.nansum(np.where(sp[t], cap[t], 0)), 1) for t in range(NT)])); b3_ = np.array([np.prod(1 + bm[t:t + 3]) - 1 for t in range(NT)]); lab = np.where(np.isfinite(y3), y3 > b3_[:, None], np.nan)
    X = np.stack([np.nan_to_num(v, nan=.5) for v in (s, 1 - S('IdioVol3F'), rank_pct(cap, sp), S('Mom12m'), S('BM'), S('GP'), S('CBOperProf'), rank_pct(np.nan_to_num(lagk(s, 3), nan=.5), sp))], -1); P = np.full(slot.shape, np.nan); st = mi['1996-01']
    for y in range(2001, 2025):
        a = mi[f'{y}-01']; q = np.arange(st, a - 3); k = pk[q] & np.isfinite(lab[q]) & sp[q]; m = LogisticRegression(C=.1, max_iter=200).fit(X[q][k], lab[q][k])
        for t in range(a, min(a + 12, NT)): j = np.where(np.isfinite(s[t]) & sp[t])[0]; P[t, j] = m.predict_proba(X[t, j])[:, 1]
    if mode == 'drop least reliable quarter': r = rank_pct(np.where(pk, P, np.nan), sp); return np.where(np.nan_to_num(r, nan=.5) < .25, s * .3, s), {}
    r = rank_pct(np.where(np.isfinite(P), P, np.nan), sp); return s, dict(mult=np.where(np.isfinite(r), .5 + r, 1.))
def jb(a):
    if a[0] == 'ens': return ev('average of ' + ' + '.join(a[1]), blend(*[PT[x]() for x in a[1]]), 'TG ensemble', 'independent errors average out')
    if a[0] == 'meta': s, kw = metalab(a[1], a[2]); return ev(f'{a[1]} meta-label: {a[2]}', s, 'TG meta-label', 'pick reliability is predictable', **kw)
    if a[0] == 'N': return ev(f'{a[1]} top-{a[2]}', SC[a[1]](), 'TH top-N', 'information in the tail vs name risk', N=a[2])
    s, b, lv = a[1:]; x = np.load(O + f'{s}.npy') if s.startswith('ins_') else None; x = rank_pct(x, sp) if x is not None else S(s); return ev(f'{b} + 20% {s}', blend(SC[b](), x, w=[.8, .2]), 'TI events', 'informed trading or slow reaction to news', lv, eras=DEV[1:] if s.startswith('ins_') else DEV) | dict(signal='' if s.startswith('ins_') else s)
if __name__ == '__main__':
    if not os.path.exists(O + 'fwd3.npy'): import cells; np.save(O + 'fwd3.npy', cells.fwdk(3))
    J = [('ens', c) for c in (('T3', 'v5A'), ('T3', 'PV'), ('T3', 'IA'), ('T3', 'CB'), ('v5A', 'CB'), ('v5A', 'PV'), ('T3', 'v5A', 'C5'), ('T3', 'v5A', 'CB'), ('T3', 'v5A', 'PV'), ('T3', 'C5', 'IA'), ('T3', 'v5A', 'PV', 'IA'), ('T3', 'v5A', 'C5', 'PV', 'IA'))] + [('meta', b, m) for b in ('T3', 'C5', 'CB30') for m in ('drop least reliable quarter', 'size by reliability')] + [('N', b, n) for b in ('T3', 'C5', 'CB30') for n in (10, 15, 20, 25, 30, 40, 50, 60, 75, 100)]
    J += [('ev', s, b, lv) for s, lv in (('EarningsSurprise', 1), ('RevenueSurprise', 1), ('AnnouncementReturn', 1), ('NumEarnIncrease', 1), ('ShareRepurchase', 1), ('DivInit', 1), ('DivOmit', 1), ('Spinoff', 1), ('DelBreadth', 0), ('ShortInterest', 0), ('ins_nb', 1), ('ins_cb', 1)) for b in ('C5', 'CB30')]
    F = finish(pmap(jb, J), 'B03_TG_TI', 25); q = F[F.family == 'TH top-N']; q = q.assign(b=q.config.str.split(' top-').str[0], N=q.config.str.split('top-').str[1].astype(int)); print(q.pivot(index='N', columns='b', values='mean_dsh').join(q.pivot(index='N', columns='b', values='mean_dact'), lsuffix='_dSh', rsuffix='_dAct').join(q.pivot(index='N', columns='b', values='d_maxdd_X3'), rsuffix='_ddX3').round(3).to_string())
