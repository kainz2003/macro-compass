"""Audit tests. Run: PYTHONPATH=<repo> pytest claude/v8_audit/tests -q (needs the local research cache). Fails on any undocumented signal direction."""
import os, re, sys, glob, numpy as np, pandas as pd, pytest
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H + '/../scripts')
import v8lib as V
R = pd.read_csv(V.RD + 'signal_registry.csv').set_index('signal')
def test_undocumented_direction_raises():
    u = R.index[R.direction.isna()]; assert len(u) > 0
    for s in u:
        with pytest.raises(KeyError): V.direction(s)
def test_unknown_signal_raises():
    with pytest.raises(KeyError): V.direction('NotASignal')
def test_all_directions_have_basis():
    d = R[R.direction.notna()]; assert d.direction.isin([1, -1]).all() and d.basis.str.len().gt(5).all() and not d.basis.str.contains('UNDOC').any()
def test_no_raw_sign_defaults_in_v8_scripts():
    for f in glob.glob(H + '/../scripts/*.py'):
        if os.path.basename(f) not in ('registry.py',): assert not re.search(r"Sign\.get|sgn\(", open(f).read()), f
def test_signals_in_ledgers_are_documented():
    for f in glob.glob(V.RD + 'ledger_*.csv'):
        d = pd.read_csv(f)
        if 'signal' in d:
            for s in set(';'.join(d.signal.dropna().astype(str)).split(';')) & set(R.index): V.direction(s)
def test_nan_return_is_not_zero():
    t = V.ERAS['R3'][1]; a = V.bench('MID', t, V.FW); b = V.bench('MID', t, np.nan_to_num(V.FW)); assert np.abs(a - b).max() > 0
    c = np.array(V.fwx()); assert np.isnan(c[V.UN['MID']]).any()
def test_never_return_securities_excluded():
    z = np.load(V.O + 'crsp_rec.npz'); e = np.isfinite(z['ret']).sum(0 if z['ret'].shape[1] == len(z['permno']) else 1); d = dict(zip(z['permno'], e))
    for u in ('MID', 'L5'): assert all(d[p] > 0 for p in np.unique(V.permno[V.slot[V.UN[u]]]))
def test_engines_reconcile_within_1bp():
    r = pd.read_csv(V.RD + 'reconciliation.csv'); assert (r.max_gap_bp < 1).all(), r.to_string()
def test_known_osap_portfolios():
    r = pd.read_csv(V.RD + 'known_osap_ls.csv'); assert (r['corr'] >= .95).sum() >= 5
def test_random_scores_and_shuffles():
    r = pd.read_csv(V.RD + 'known_sanity.csv'); assert (r.random_active.abs() < .01).all() and (r.ic_shuffled.abs() < 2 * r.ic_C5_se).all() and (r.ic_C5_lag12 < r.ic_C5).all() and (r.active_0bp > r.active_10bp).all()
def test_score_uses_no_future():
    """scores at month t must not change when later rows of the signals are destroyed"""
    t = V.mi['2005-06']; s0 = V.C5c('SP')[t].copy(); V.L7._C.clear(); o = V.sig
    def cut(n): a = o(n); a[t + 1:] = np.nan; return a
    V.sig = cut; V.L7.sig = cut
    try: V.L7._C.clear(); s1 = V.C5c('SP')[t]
    finally: V.sig = o; V.L7.sig = o; V.L7._C.clear()
    assert np.allclose(s0, s1, equal_nan=True)


def test_bh_ignores_missing():
    import numpy as np
    from v8lib import bh
    q = bh([.001, np.nan, .04, .5]); assert np.isnan(q[1]) and np.allclose(q[[0, 2, 3]], [.003, .06, .5])
