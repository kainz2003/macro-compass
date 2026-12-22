"""Leakage null: ridge on shuffled labels, several seeds."""
from ml import *
T = targets(); y, h = T['h3']; r = []
for sd in range(1, 6): s = rank_pct(fitpred('ridge', y, h, (2010, 2024), step=5, shuffle=True, seed=sd, n=120000), sp, SEC); r.append([bsic(s, 'SP', ERAS[e][1])[1] for e in ('X2', 'X3')])
r = np.array(r); pd.DataFrame(r, columns=['ic_X2', 'ic_X3']).round(5).to_csv(RD + 'chk_leakage.csv', index=False); print('shuffled-label IC by seed', r.round(4).tolist(), 'mean', r.mean(0).round(4))
