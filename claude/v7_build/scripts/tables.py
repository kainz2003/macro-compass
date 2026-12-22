"""Report tables, calibration figure, combined leaderboard."""
import pandas as pd, numpy as np, glob, os, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
RD = '/home/user/macro-compass/claude/v7_build/results/'
F = pd.read_csv(RD + 'confirm.csv'); print(F[F.window.isin(['X2', 'X3'])][['window', 'line', 'cagr', 'sharpe', 'maxdd', 'active', 'buy_sell', 'd_active', 'd_sharpe', 'ds_lo', 'ds_hi', 'd_maxdd', 'turn']].round(3).to_string(index=False))
Y = pd.read_csv(RD + 'final_calendar_years.csv', index_col=0); print((Y * 100).round(0).fillna(-999).astype(int).T.to_string())
r = pd.read_csv(RD + 'final_rolling5y.csv', index_col=0).dropna(); a = r.sub(r['index'], axis=0).drop(columns='index'); print('rolling 5y active: worst/median/best/last\n', a.agg(['min', 'median', 'max']).round(3).to_string(), a.iloc[-1].round(3).to_dict(), a.idxmin().to_dict())
C = pd.read_csv(RD + 'p3g_calibration.csv'); print(C.columns.tolist(), len(C)); print(C.head(24).round(3).to_string(index=False))
L = []
for f in sorted(glob.glob(RD + 'ledger_*.csv')):
    d = pd.read_csv(f); d['block'] = os.path.basename(f)[7:-4]; L.append(d)
L = pd.concat(L); L = L.rename(columns={c: 'config' for c in ('name',) if c in L}) if 'config' not in L else L
if 'name' in L: L['config'] = L.config.fillna(L.name)
L['void'] = L.get('void', False); L['void'] = L.void.fillna(False).astype(bool) | (L.block.isin(['P4_r2', 'P4_r3', 'P4_r3b'])) | ((L.block == 'P4_r12') & (L.config.str.contains('DR|QV|BASE'))); keep = ['block', 'config', 'tier', 'void', 'd_active_X2', 'd_active_X3', 'd_sharpe_X2', 'd_sharpe_X3', 'd_maxdd_X2', 'd_maxdd_X3', 'live']
A = L[[c for c in keep if c in L]].copy(); A['min_dsh'] = A[['d_sharpe_X2', 'd_sharpe_X3']].min(axis=1); A.sort_values(['void', 'min_dsh'], ascending=[True, False]).round(4).to_csv(RD + 'leaderboard_all.csv', index=False)
print(A.groupby('block').agg(n=('tier', 'size'), leads=('tier', lambda x: (x == 'LEAD').sum()), void=('void', 'sum')).T.to_string()); print(A[(A.tier == 'LEAD') & ~A.void].head(0)); print('valid leads', ((A.tier == 'LEAD') & ~A.void).sum())
