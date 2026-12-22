"""G1 parser v2 on saved cover-page text; validation vs XBRL shares (2009-10 overlap) -> scratch v6/g1/cover_v2.parquet."""
import os, re, json, glob, gzip, pickle, numpy as np, pandas as pd
from concurrent.futures import ProcessPoolExecutor
G = '/tmp/claude-0/s/649389484484/scratchpad/v6/g1/'; RD = '/home/user/macro-compass/claude/v6_cond/results/'
NUM = re.compile(r'(?<![\d$.,])(\d{1,3}(?:,\d{3}){2,4}|\d{7,12})(?![\d,]*\.\d)|(\d{1,4}(?:\.\d{1,3})?)\s*(million|billion)', re.I)


def parse2(t):
    t = t[:30000]; low = t.lower()
    for m in re.finditer(r'outstanding', low):
        a, b = max(0, m.start() - 450), m.end() + 450; w = t[a:b]; wl = low[a:b]
        if 'shares' not in wl and 'stock' not in wl:
            continue
        cands = []
        for n in NUM.finditer(w):
            if n.group(1):
                v = float(n.group(1).replace(',', ''))
            else:
                v = float(n.group(2)) * (1e6 if n.group(3).lower() == 'million' else 1e9)
                if 'shares' not in wl[n.end():n.end() + 40]:
                    continue
            pre = wl[max(0, n.start() - 70):n.start()]; post = wl[n.end():n.end() + 70]
            if v < 1e6 or v > 5e10 or '$' in w[max(0, n.start() - 3):n.start()]:
                continue
            if 'authorized' in pre + post or 'preferred' in pre[-40:] or 'aggregate market value' in pre or 'held by non' in pre + post:
                continue
            cls = re.findall(r'class\s+([abc])\b', pre[-60:] + ' ' + post[:60])
            cands.append((abs(n.start() - (m.start() - a)), v, cls[0] if cls else ''))
        if cands:
            by = {}
            for d, v, c in sorted(cands):
                if c and c not in by and d < 500:
                    by[c] = v
            if len(by) >= 2:
                return sum(by.values()), len(by)
            return sorted(cands)[0][1], 0
    return None, 0


def one(f):
    j = json.load(open(f)); p = G + f"txt/{j['acc']}.txt.gz"
    if os.path.exists(p):
        j['shares2'], j['ncls2'] = parse2(gzip.open(p, 'rt').read())
    return j


if __name__ == '__main__':
    with ProcessPoolExecutor(8) as ex:
        D = pd.DataFrame(list(ex.map(one, glob.glob(G + 'docs/*.json'), chunksize=200)))
    D['fd'] = pd.to_datetime(D['fd']); D.to_parquet(G + 'cover_v2.parquet')
    # validation vs XBRL shares_outstanding (pit_table), same ticker, filings 2009-07..2010-12, nearest XBRL value within 120 days
    pt = pd.read_pickle(os.path.expanduser('~/.cache/macro-compass/hist/study/pit_table.pkl.gz'))
    xs = pt[pt['item'] == 'shares_outstanding'][['ticker', 'date', 'value']].dropna(); xs['date'] = pd.to_datetime(xs['date'])
    v = D[(D['fd'] >= '2009-07-01') & D['shares2'].notna()].copy(); out = []
    for t, g in v.groupby('t'):
        x = xs[xs['ticker'] == t].sort_values('date')
        if x.empty:
            continue
        for _, r in g.iterrows():
            k = x.iloc[(x['date'] - r['fd']).abs().argsort()[:1]]
            if abs((k['date'].iloc[0] - r['fd']).days) <= 120:
                out.append(r['shares2'] / k['value'].iloc[0])
    ratio = pd.Series(out)
    val = {'docs': len(D), 'fetched': int(D['ok'].sum()), 'parse_rate_v1': float(D['shares'].notna().mean()), 'parse_rate_v2': float(D['shares2'].notna().mean()),
           'xbrl_overlap_n': len(ratio), 'within_5pct': float((ratio.sub(1).abs() < 0.05).mean()) if len(ratio) else None,
           'within_25pct': float((ratio.sub(1).abs() < 0.25).mean()) if len(ratio) else None, 'median_ratio': float(ratio.median()) if len(ratio) else None}
    json.dump(val, open(RD + 'g1_parse_validation.json', 'w'), indent=1); print(val)
