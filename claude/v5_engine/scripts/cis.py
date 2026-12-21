"""Report-only: paired CIs vs T3 for candidates that improve Sharpe in both eras (no new configurations)."""
src = open('/home/user/macro-compass/claude/v5_engine/scripts/search.py').read().split('base = evalcfg(T3)')[0]
exec(src)
base = evalcfg(T3); out = []
for i in (33, 47, 21, 34, 66):
    blk, name, cfg = cfgs[i]; pc = prepare(blk, cfg); r = evalcfg(pc); r10 = evalcfg(pc, 10)
    for e in ERAS:
        a, b = r[e], base[e]; rec = {'id': i, 'config': name, 'era': e}
        for lab, fn, x, y in (('active', f_mean, a['_act'], b['_act']), ('sharpe', f_sharpe, a['_net'], b['_net']), ('maxdd', f_mdd, a['_net'], b['_net'])):
            p, lo, hi, _ = paired_ci(x, y.reindex(x.index), fn); rec[f'd_{lab}'] = f'{p:+.3f} [{lo:+.3f},{hi:+.3f}]'
        rec |= {k: round(a[k], 4) for k in ('cagr', 'aftertax_cagr', 'sharpe', 'maxdd', 'calmar', 'active', 'ir', 'te', 'buy_sell', 'turnover')} | {'active_10bp': round(r10[e]['active'], 4), 'sharpe_10bp': round(r10[e]['sharpe'], 3)}
        out.append(rec)
D = pd.DataFrame(out); D.to_csv(RD + 'results/candidates_ci.csv', index=False); print(D.to_string(index=False))
