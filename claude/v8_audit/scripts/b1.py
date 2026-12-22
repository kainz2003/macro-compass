"""Batch 1: T-A intangible-adjusted cheapness; T-B cheap-quality pairs."""
from v8lib import *
def ta(a):
    k = a[0]; T = T3()
    if k == 'icmp':
        q, v, w, b, sec = a[1:]; Q = dict(GP=lambda: S('GP', 'SP', sec), iGP=lambda: iGP('SP', sec), iOP=lambda: iOP('SP', sec), iCB=lambda: iCB('SP', sec), CBOP=lambda: S('CBOperProf', 'SP', sec))[q](); V = iBM('SP', sec) if v == 'iBM' else S('BM', 'SP', sec); c = rank_pct(np.round(np.asarray(Q, float) * V, 6), sp, SEC if sec else None); B = T if b == 'T3' else V5(); return ev(f'{1 - w:.0%} {b} + {w:.0%} {q}x{v}{"" if sec else " raw"}', blend(B, c, w=[1 - w, w]), 'TA intangible-adjusted', 'expensed R&D and SG&A hide capital') | dict(signal='GP;BM;RD;OperProfRD;CBOperProf;AM')
    if k == 'isingle': n, w = a[1:]; x = dict(iBM=iBM, iGP=iGP, iOP=iOP, iCB=iCB)[n](); return ev(f'{1 - w:.0%} T3 + {w:.0%} {n}', blend(T, x, w=[1 - w, w]), 'TA intangible-adjusted', 'single term')
    q, v, w = a[1:]; V = iBM() if v == 'iBM' else S(v); c = comp(S(q), V, 'SP'); return ev(f'{1 - w:.0%} T3 + {w:.0%} {q}x{v}', blend(T, c, w=[1 - w, w]), 'TB cheap quality', 'quality that is cheap is underreacted to') | dict(signal=q + ';' + ('BM' if v == 'iBM' else v))
if __name__ == '__main__':
    intang(); K = intang(); TT = ERAS['X3'][1]; print('K/ME median by sector X3', {SECT[s]: round(float(np.nanmedian(K[0][TT][(SEC[TT] == s) & sp[TT]])), 3) for s in range(12)}, 'coverage', round(float(np.isfinite(K[0][TT][sp[TT]]).mean()), 2))
    for n, f in (('B/M', lambda: S('BM')), ('intangible-adjusted B/M', iBM), ('GP', lambda: S('GP')), ('intangible-adjusted GP', iGP)):
        x = f(); print(n, {e: (round(float(np.nanmean(bsic(x, 'SP', ERAS[e][1])[1])), 4), 'tech', round(float(np.nanmean(bsic(np.where(np.isin(SEC, [5, 9]), x, np.nan), 'SP', ERAS[e][1])[1])), 4)) for e in DEV})
    bub = tr('1998-01', '2002-12'); print('1998-2002 IC, B/M vs adjusted', [round(float(np.nanmean(bsic(f, 'SP', bub)[1])), 4) for f in (S('BM'), iBM())])
    J = [('icmp', q, v, .5, 'T3', True) for q in ('GP', 'iGP', 'iOP', 'iCB', 'CBOP') for v in ('iBM', 'BM') if (q, v) not in (('GP', 'BM'), ('CBOP', 'BM'))] + [('icmp', q, 'iBM', w, 'T3', True) for q in ('GP', 'iOP', 'iCB', 'CBOP') for w in (.25, .4)] + [('icmp', q, 'iBM', .5, b, s) for q in ('GP', 'iCB', 'CBOP') for b, s in (('v5-A', True), ('T3', False))] + [('isingle', n, w) for n in ('iBM', 'iGP', 'iOP', 'iCB') for w in (.3, .5)]
    J += [('tb', q, v, w) for q in ('OperProf', 'CBOperProf', 'Accruals', 'BookLeverage', 'AssetGrowth', 'NetPayoutYield') for v in ('BM', 'EP', 'SP', 'cfp', 'iBM') for w in (.3, .5) if not (w == .5 and q in ('OperProf', 'CBOperProf') and v != 'iBM')]
    finish(pmap(ta, J), 'B01_TA_TB', 25)
