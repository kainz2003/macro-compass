"""Gap 5 inputs: first releases from ALFRED (retry; slow service)."""
import os, pickle, time, requests, pandas as pd
L = os.environ["L"] + "/"
def rel(s):
    r = requests.get('https://api.stlouisfed.org/fred/series/observations', params=dict(series_id=s, api_key=os.environ['FRED_API_KEY'], file_type='json', output_type=4, realtime_start='1990-01-01', realtime_end='9999-12-31'), timeout=150)
    if r.status_code != 200: return None
    d = pd.DataFrame(r.json()['observations']); return d
V = {}
for s in ('UNRATE', 'INDPRO', 'PPIACO', 'AHETPI', 'NFCI', 'CPILFENS'):
    d = None
    for k in range(3):
        try: d = rel(s); break
        except Exception as e: print('retry', s, type(e).__name__, flush=True); time.sleep(3)
    V[s] = d; print('first releases', s, None if d is None else (len(d), d.iloc[0].to_dict()))
pickle.dump(V, open(L + 'v9/first.pkl', 'wb'))
