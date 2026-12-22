"""Paper forward test capweight_v1 (research only; read-only against frozen research-v4).
Lines: T3 (cap-weighted v4 BUY), frozen v4 (equal-weight BUY, monthly), v5-A (T3 with ROA added to the rules half), S&P 500 TR.
T3 / v5-A: top quintile, 20% rank buffer, quarterly rebalance at Mar/Jun/Sep/Dec month ends, repaired market-cap weights.
First rebalance 2026-12-31. No decisions before 36 months of evidence.
Reads claude/forward_test/research-v4/picks_*.json and spec.json; never writes into research-v4.
Writes holdings_YYYY-MM.json (tickers and weights only) and tracking_YYYY-MM.json (returns, counts, checksums). No prices."""
import json, sys, hashlib
from pathlib import Path
import numpy as np, pandas as pd
D = Path('claude/forward_test/capweight_v1'); V4 = Path('claude/forward_test/research-v4')
START = pd.Timestamp('2026-12-31'); Q, BUF = 0.2, 0.2


def pct(s):
    return s.rank(pct=True)


def repaired_mcap(F, P):
    from compass.hist import postv4
    mask = F['mask']; m = F['mcap'].reindex_like(mask)
    close = P['close'].reindex(index=m.index, columns=m.columns)
    sh = m / close; ref = sh.shift(1).rolling(12, min_periods=3).median()
    bad1 = ((sh / ref > 3) | (sh / ref < 1 / 3)) & ref.notna()
    m2 = sh.mask(bad1, ref) * close
    dv12 = postv4.dollar_volume(P).reindex_like(mask).rolling(12, min_periods=3).mean() * 12
    turn = dv12 / m2; med = turn.where(mask).median(axis=1); rel = turn.div(med, axis=0)
    bad2 = ((rel < 0.01) | (rel > 50)) & mask & dv12.notna()
    m3 = m2.mask(bad2, dv12.div(med, axis=0))
    return m3.where(m3.notna(), dv12.div(med, axis=0))


def prev_holdings(line, t):
    fs = sorted(f for f in D.glob('holdings_*.json') if f.stem[9:] < t.strftime('%Y-%m'))
    return list(json.loads(fs[-1].read_text())['lines'][line]['weights']) if fs else []


def select(score, held):
    s = pct(score.dropna()); n = max(int(round(Q * len(s))), 1)
    keep = [h for h in held if h in s.index and s[h] >= 1 - Q - BUF]
    keep = list(s[keep].sort_values(ascending=False).index[:n])
    return keep + list(s.drop(keep).sort_values(ascending=False).index[:n - len(keep)])


def record():
    from compass.hist import membership as M, candidate as C
    P = __import__('compass.hist.run', fromlist=['build_jb']).build_jb(M.build())
    F = C.features(P); mc = None; out = {}
    for t in P['me'][P['me'] >= START]:
        f = D / f"holdings_{t.strftime('%Y-%m')}.json"
        pk = V4 / f"picks_{t.strftime('%Y-%m')}.json"
        if f.exists():
            continue
        if not pk.exists():
            out[str(t.date())] = 'waiting for frozen v4 list'; continue
        p = json.loads(pk.read_text()); det = pd.DataFrame(p['detail']).T
        v4 = det['score'].astype(float); ml = det['ml'].astype(float)
        lines = {'v4_frozen_ew': {'rule': 'equal weight, monthly', 'weights': {k: 1 / len(p['buy']) for k in p['buy']}}}
        if t.month in (3, 6, 9, 12):
            mc = repaired_mcap(F, P) if mc is None else mc
            r10 = C.rules_score(F, C.RULES + ['roa']).loc[t].reindex(v4.index)
            v5a = (0.5 * pct(r10) + 0.5 * pct(ml)).where(r10.notna() & ml.notna())
            for nm, sc in (('T3', v4), ('v5A', v5a)):
                names = select(sc, prev_holdings(nm, t)); w = mc.loc[t].reindex(names); w = w.fillna(w.median()); w = w / w.sum()
                lines[nm] = {'rule': 'cap weight, quarterly, 20% buffer', 'weights': {k: round(float(v), 6) for k, v in w.items()}}
        else:
            fs = sorted(D.glob('holdings_*.json'))
            if fs:
                last = json.loads(fs[-1].read_text())['lines']
                lines |= {k: dict(v, rule=v['rule'] + ' (carried, no rebalance)') for k, v in last.items() if k in ('T3', 'v5A')}
        body = {'as_of': str(t.date()), 'source_v4_list': pk.name, 'source_v4_sha256': hashlib.sha256(pk.read_bytes()).hexdigest(), 'lines': lines}
        f.write_text(json.dumps(body, indent=1)); out[str(t.date())] = {k: len(v['weights']) for k, v in lines.items()}
    return out


def track():
    import yfinance as yf
    hs = sorted(D.glob('holdings_*.json')); res = {}
    for i, f in enumerate(hs):
        h = json.loads(f.read_text()); t0 = pd.Timestamp(h['as_of'])
        t1 = pd.Timestamp(json.loads(hs[i + 1].read_text())['as_of']) if i + 1 < len(hs) else None
        tick = sorted({k for v in h['lines'].values() for k in v['weights']} | {'^SP500TR'})
        px = yf.download([k.replace('.', '-') for k in tick], start=str(t0.date()), auto_adjust=True, progress=False)['Close']
        px = px[(px.index >= t0) & ((px.index <= t1) if t1 is not None else True)]
        if len(px) < 2:
            res[h['as_of']] = {'note': 'no data after the date yet'}; continue
        r = px.ffill().iloc[-1] / px.bfill().iloc[0] - 1; row = {'through': str(px.index[-1].date()), 'sp500_tr': float(r.get('^SP500TR'))}
        for nm, v in h['lines'].items():
            w = pd.Series(v['weights']); w.index = [k.replace('.', '-') for k in w.index]; rr = r.reindex(w.index)
            row[nm] = float((w * rr).sum() / w[rr.notna()].sum()); row[f'{nm}_missing'] = sorted(w.index[rr.isna()])
        res[h['as_of']] = row
    months = len([k for k, v in res.items() if 'through' in v])
    return {'periods': res, 'months_of_evidence': months, 'decision_allowed': months >= 36}


if __name__ == '__main__':
    print(json.dumps(record() if sys.argv[1] == 'record' else track(), indent=1, default=str))
