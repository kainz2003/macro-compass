"""Gap 7: FINRA short interest 2018+ for S&P members (API) joined with the 2021+ cache. Gap 11: factor ETF histories (Yahoo adjusted closes, net of fees). Gap 5 inputs: first releases from ALFRED."""
import os, json, time, pickle, requests, numpy as np, pandas as pd
from concurrent.futures import ThreadPoolExecutor
L = os.environ['L'] + '/'; H = os.path.expanduser('~/.cache/macro-compass/hist/'); RDD = '/home/user/macro-compass/claude/v9_data/results/'
def etf(t):
    r = requests.get(f'https://query1.finance.yahoo.com/v8/finance/chart/{t}?period1=0&period2=1797800000&interval=1d&events=div', headers={'User-Agent': 'Mozilla/5.0'}, timeout=40).json()['chart']['result'][0]; s = pd.Series(r['indicators']['adjclose'][0]['adjclose'], pd.to_datetime(r['timestamp'], unit='s')).dropna(); s = s.groupby(s.index.to_period('M')).last(); return s.pct_change().iloc[1:].dropna()
E = {}
for t in ('SPY', 'QUAL', 'VLUE', 'USMV', 'MTUM', 'RSP', 'SPHQ', 'VTV', 'IWD', 'SCHD', 'SPLV', 'IJH', 'IJR', 'IWM', 'COWZ'):
    try: E[t] = etf(t)
    except Exception as e: print('ETF fail', t, repr(e)[:80])
pd.DataFrame(E).to_pickle(L + 'v9/etf.pkl'); print('ETF first month', {k: str(v.index[0]) for k, v in E.items()})
U = 'https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest'; c = pickle.load(open(L + 'v6/ctx_all.pkl', 'rb')); m = c['mask'].loc['2017-12':'2021-07'].astype(bool); T = sorted({x.split('-')[0].replace('.', '/') for x in m.columns[m.any()]}); T = sorted(set(T) | {x.replace('/', '') for x in T})
def q(body):
    for k in range(4):
        r = requests.post(U, json=body, headers={'Accept': 'application/json'}, timeout=60)
        if r.status_code == 200: return r.json()
        if r.status_code == 204: return []
        time.sleep(1.5 * (k + 1))
    return []
def day(d): x = []; [x.extend(q(dict(limit=5000, compareFilters=[dict(compareType='EQUAL', fieldName='settlementDate', fieldValue=d)], domainFilters=[dict(fieldName='symbolCode', values=T[i:i + 300])]))) for i in range(0, len(T), 300)]; return x
a = q(dict(limit=5000, fields=['settlementDate'], compareFilters=[dict(compareType='LESSER', fieldName='settlementDate', fieldValue='2021-07-01'), dict(compareType='EQUAL', fieldName='symbolCode', fieldValue='AAPL')])); D = sorted({x['settlementDate'] for x in a}); print('FINRA dates before the cache', len(D), D[:2], D[-1:])
with ThreadPoolExecutor(4) as ex: X = [y for x in ex.map(day, D) for y in x]
N = pd.DataFrame(X)[['symbolCode', 'settlementDate', 'currentShortPositionQuantity', 'averageDailyVolumeQuantity', 'marketClassCode']].set_axis(['ticker', 'date', 'value', 'adv', 'market'], axis=1); N['date'] = pd.to_datetime(N.date); N.to_parquet(L + 'v9/si_2018.parquet'); print('rows', len(N), 'tickers', N.ticker.nunique(), 'markets', N.market.value_counts().to_dict(), 'dates', N.date.nunique())
