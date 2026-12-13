"""Model governance and the research registry (docs/research/governance.json, docs/research/registry_log.jsonl).

Macro Compass evaluates its own methods every research run:

COMPARE WITH BASELINES   Diebold-Mariano test of squared-error loss vs the naive forecast, HAC variance (lag h-1),
  Harvey-Leybourne-Newbold small-sample correction, Student-t p-value; Benjamini-Hochberg across every series.
DETERIORATION            the same test on the most recent window, plus a one-sided Page CUSUM on the standardised loss
  differential (k = 0.5, h = 4; about 336 forecasts between false alarms when nothing has changed).
CALIBRATION              Brier score with the Murphy decomposition (reliability, resolution, uncertainty), a reliability
  table and calibration-in-the-large, for every probability model.
REGIMES                  loss ratios in global-recession target years (World Bank dating: 1975, 1982, 1991, 2009, 2020) vs
  the rest. The split is outcome-defined: it diagnoses, it never selects models.
STABILITY                rolling-window slopes: sign persistence and whether the latest window's estimate is more than two
  standard errors from the full-sample slope (a relationship breaking down).
OVERFITTING              deflated Sharpe ratio (Bailey and Lopez de Prado, 2014): the probability that a Sharpe ratio is
  above the best one expected from the number of trials ever run in its family.
REGISTRY                 an append-only, hash-chained log. Each hypothesis has a canonical spec hash. A REJECTED hypothesis
  is LOCKED: re-running it, or a variant of it, cannot make it operational again unless it passes on data that begins after
  the rejection (a genuine holdout) and at least 36 months of such data exist. Every variant counts as another trial in its
  family, which raises the bar for every member (multiple-testing control and the deflated Sharpe ratio).
PROMOTION RULE           nothing becomes operational unless it shows incremental out-of-sample value over its baseline.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import date
from pathlib import Path

import numpy as np

from .history import read_json, write_json_atomic

GLOBAL_RECESSIONS = {1975, 1982, 1991, 2009, 2020}
HOLDOUT_MONTHS = 36


# ------------------------------------------------------------------ distributions (no SciPy dependency)
def ncdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def ninv(p: float) -> float:
    """inverse normal CDF (Acklam's rational approximation, relative error < 1.2e-9)"""
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    if p < 0.02425:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > 1 - 0.02425:
        return -ninv(1 - p)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def _betacf(a: float, b: float, x: float) -> float:
    qab, qap, qam, c, d = a + b, a + 1, a - 1, 1.0, 1 - (a + b) * x / (a + 1)
    d = 1 / (d if abs(d) > 1e-30 else 1e-30)
    h = d
    for m in range(1, 200):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1 + aa * d
            d = 1 / (d if abs(d) > 1e-30 else 1e-30)
            c = 1 + aa / c if abs(1 + aa / c) > 1e-30 else 1e-30
            h *= d * c
        if abs(d * c - 1) < 3e-12:
            break
    return h


def tcdf(t: float, df: float) -> float:
    """Student-t CDF via the regularised incomplete beta function"""
    x = df / (df + t * t)
    lb = math.lgamma(df / 2 + 0.5) - math.lgamma(df / 2) - math.lgamma(0.5)
    front = math.exp(lb + (df / 2) * math.log(x) + 0.5 * math.log(1 - x)) if 0 < x < 1 else 0.0
    ib = front * _betacf(df / 2, 0.5, x) / (df / 2) if x < (df / 2 + 1) / (df / 2 + 0.5 + 2) else 1 - front * _betacf(0.5, df / 2, 1 - x) / 0.5
    return 1 - 0.5 * ib if t > 0 else 0.5 * ib


def bh(pvals: dict, q: float = 0.10) -> set:
    ok = sorted((p, k) for k, p in pvals.items() if p is not None)
    m, cut = len(ok), 0
    for i, (p, _) in enumerate(ok, 1):
        if p <= q * i / m:
            cut = i
    return {k for _, k in ok[:cut]}


# ------------------------------------------------------------------ forecast comparison and monitoring
def dm_test(e_model, e_base, h: int = 1) -> dict | None:
    """Diebold-Mariano (HLN-corrected), squared-error loss. Positive stat = model better; p is one-sided."""
    return dm_losses(np.asarray(e_model, float) ** 2, np.asarray(e_base, float) ** 2, h)


def dm_losses(l_model, l_base, h: int = 1) -> dict | None:
    """Diebold-Mariano on any loss series (e.g. quantile pinball losses)"""
    lm_, lb_ = np.asarray(l_model, float), np.asarray(l_base, float)
    d = lb_ - lm_
    n = len(d)
    if n < 8:
        return None
    dbar, dc = float(d.mean()), d - d.mean()
    v = float(dc @ dc / n) + 2 * sum(float(dc[k:] @ dc[:-k] / n) for k in range(1, h))
    if v <= 0:   # rectangular kernel can go negative: fall back to Bartlett weights
        v = float(dc @ dc / n) + 2 * sum((1 - k / h) * float(dc[k:] @ dc[:-k] / n) for k in range(1, h))
    lm, lb = float(lm_.mean()), float(lb_.mean())
    if v <= 0:
        return {"n": n, "loss_ratio": lm / lb if lb else None, "stat": None, "p_value": None}
    stat = dbar / math.sqrt(v / n) * math.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    return {"n": n, "loss_ratio": lm / lb if lb else None, "stat": stat, "p_value": 1 - tcdf(stat, n - 1)}


def cusum_alarm(e_model, e_base, k: float = 0.5, hlim: float = 4.0) -> int | None:
    """index of the first alarm of a one-sided CUSUM for the model LOSING its edge (None if no alarm)"""
    d = np.asarray(e_base, float) ** 2 - np.asarray(e_model, float) ** 2
    if len(d) < 10 or d.std() == 0:
        return None
    z = (d - d.mean()) / d.std()
    s = 0.0
    for i, x in enumerate(z):
        s = max(0.0, s - x - k)
        if s > hlim:
            return i
    return None


def monitor(e_model, e_base, h: int = 1, window: int = 8) -> dict:
    full = dm_test(e_model, e_base, h)
    if full is None:
        return {"status": "insufficient", "n": len(e_model)}
    rec = dm_test(e_model[-window:], e_base[-window:], h) if len(e_model) >= window + 8 else None
    a = cusum_alarm(e_model, e_base)
    if full["loss_ratio"] is not None and full["loss_ratio"] < 1 and rec and rec["loss_ratio"] is not None and rec["loss_ratio"] >= 1:
        status = "deteriorating"
    elif full["p_value"] is not None and full["p_value"] < 0.10 and full["loss_ratio"] < 1:
        status = "beats_baseline"
    elif full["loss_ratio"] is not None and full["loss_ratio"] < 1:
        status = "no_significant_edge"
    else:
        status = "worse_than_baseline"
    return {"status": status, "full": full, "recent": rec, "recent_window": window, "cusum_alarm_at": a}


def by_regime(e_model, e_base, labels) -> dict:
    out = {}
    for lab in sorted(set(labels)):
        idx = [i for i, x in enumerate(labels) if x == lab]
        lm, lb = np.mean([e_model[i] ** 2 for i in idx]), np.mean([e_base[i] ** 2 for i in idx])
        out[lab] = {"n": len(idx), "loss_ratio": float(lm / lb) if lb else None}
    return out


def calibration(p, y, bins: int = 10) -> dict | None:
    p, y = np.asarray(p, float), np.asarray(y, float)
    n = len(p)
    if n < 20:
        return None
    ybar = float(y.mean())
    edges = np.linspace(0, 1, bins + 1)
    k = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    rel = res = 0.0
    table = []
    for b in range(bins):
        m = k == b
        if not m.any():
            continue
        pb, yb, nb = float(p[m].mean()), float(y[m].mean()), int(m.sum())
        rel += nb * (pb - yb) ** 2 / n
        res += nb * (yb - ybar) ** 2 / n
        table.append({"bin": [round(edges[b], 2), round(edges[b + 1], 2)], "n": nb, "mean_forecast": pb, "observed_rate": yb})
    return {"n": n, "brier": float(np.mean((p - y) ** 2)), "reliability": rel, "resolution": res, "uncertainty": ybar * (1 - ybar),
            "calibration_in_the_large": float(p.mean() - ybar), "expected_calibration_error": float(sum(t["n"] * abs(t["mean_forecast"] - t["observed_rate"]) for t in table) / n),
            "table": table, "note": "Brier = reliability - resolution + uncertainty (Murphy); lower reliability and higher resolution are better"}


def stability(y, x, window: int = 60) -> dict | None:
    """rolling OLS slope of y on x: sign persistence and a test of the latest window against the full sample"""
    y, x = np.asarray(y, float), np.asarray(x, float)
    n = len(y)
    if n < window + 24:
        return None

    def fit(yy, xx):
        X = np.column_stack([np.ones(len(xx)), xx])
        b, *_ = np.linalg.lstsq(X, yy, rcond=None)
        r = yy - X @ b
        s2 = float(r @ r) / max(1, len(yy) - 2)
        cov = s2 * np.linalg.inv(X.T @ X)
        return float(b[1]), math.sqrt(max(cov[1, 1], 0))
    bf, _ = fit(y, x)
    roll = [fit(y[i - window:i], x[i - window:i])[0] for i in range(window, n + 1, max(1, window // 6))]
    br, ser = fit(y[-window:], x[-window:])
    same = float(np.mean([np.sign(b) == np.sign(bf) for b in roll]))
    brk = bool(ser > 0 and abs(br - bf) > 2 * ser)
    return {"full_slope": bf, "recent_slope": br, "recent_se": ser, "sign_persistence": same, "windows": len(roll),
            "status": "breakdown" if brk and np.sign(br) != np.sign(bf) else "shifted" if brk else "unstable" if same < 0.8 else "stable"}


def deflated_sharpe(sr: float, n: int, trials: int, skew: float = 0.0, kurt: float = 3.0, sr_trials_sd: float | None = None) -> float | None:
    """probability that the true (per-period) Sharpe exceeds the expected maximum of `trials` unskilled strategies"""
    if n < 3 or sr is None:
        return None
    v = sr_trials_sd if sr_trials_sd is not None else 1 / math.sqrt(n)
    g = 0.5772156649
    sr0 = 0.0 if trials <= 1 else v * ((1 - g) * ninv(1 - 1 / trials) + g * ninv(1 - 1 / (trials * math.e)))
    den = 1 - skew * sr + (kurt - 1) / 4 * sr * sr
    return ncdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(den)) if den > 0 else None


# ------------------------------------------------------------------ registry
def spec_hash(spec: dict) -> str:
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def _months_between(a: str, b: str) -> int:
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])


class Registry:
    """append-only, hash-chained research log; the latest entry per hypothesis is its state"""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.entries = []
        if self.path.exists():
            self.entries = [json.loads(x) for x in self.path.read_text().splitlines() if x.strip()]

    def verify(self) -> bool:
        prev = "genesis"
        for e in self.entries:
            body = {k: v for k, v in e.items() if k != "hash"}
            if e.get("prev") != prev or e.get("hash") != hashlib.sha256((prev + json.dumps(body, sort_keys=True)).encode()).hexdigest():
                return False
            prev = e["hash"]
        return True

    def _append(self, e: dict) -> dict:
        prev = self.entries[-1]["hash"] if self.entries else "genesis"
        e = {**e, "prev": prev}
        e["hash"] = hashlib.sha256((prev + json.dumps(e, sort_keys=True)).encode()).hexdigest()
        self.entries.append(e)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps(e, sort_keys=True) + "\n")
        return e

    def latest(self, hid: str) -> dict | None:
        for e in reversed(self.entries):
            if e["id"] == hid:
                return e
        return None

    def first_rejection(self, hid: str) -> dict | None:
        return next((e for e in self.entries if e["id"] == hid and e["decision"] == "rejected"), None)

    def trials(self, family: str) -> int:
        return len({e["spec_hash"] for e in self.entries if e["family"] == family})

    def is_locked(self, hid: str) -> bool:
        lt = self.latest(hid)
        return bool(lt and lt["decision"] in ("rejected", "locked"))

    def evaluate(self, hid: str, family: str, spec: dict, passed: bool, metrics: dict, data_end: str, asof: str,
                 holdout_passed: bool | None = None) -> dict:
        """record a test; returns the governing decision (operational / rejected / locked / readmitted)"""
        sh = spec_hash(spec)
        prev, rej = self.latest(hid), self.first_rejection(hid)
        if prev and prev["spec_hash"] == sh and prev["data_end"] == data_end:
            return prev                                   # same hypothesis, same data: nothing new to record
        variant = bool(rej and sh != rej["spec_hash"])
        if rej:
            new_months = _months_between(rej["data_end"], data_end)
            if passed and holdout_passed and new_months >= HOLDOUT_MONTHS:
                decision, why = "readmitted", f"passed on {new_months} months of data after its rejection"
            else:
                decision = "locked"
                why = (f"rejected on {rej['asof']}; re-admission needs a pass on data after {rej['data_end']} "
                       f"(>= {HOLDOUT_MONTHS} months; {max(0, new_months)} so far)" + ("; this is a variant and counts as a new trial" if variant else ""))
        else:
            decision, why = ("operational", "passed its out-of-sample gate") if passed else ("rejected", "failed its out-of-sample gate")
        return self._append({"id": hid, "family": family, "spec": spec, "spec_hash": sh, "decision": decision, "reason": why,
                             "metrics": metrics, "data_end": data_end, "asof": asof, "variant_of_rejected": variant})


# ------------------------------------------------------------------ build
def _forecast_governance(fc: dict) -> dict:
    rows, pv = [], {}
    for iso, c in (fc.get("economies") or {}).items():
        for var, block in (c.get("annual") or {}).items():
            for f in (block or {}).get("forecasts") or []:
                pe = f.get("paired_errors")
                if not pe or len(pe["ensemble"]) < 8:
                    continue
                h = f["horizon_years"]
                mon = monitor(pe["ensemble"], pe["naive"], h, window=8)
                lab = ["global recession" if y in GLOBAL_RECESSIONS else "other" for y in pe["target_years"]]
                key = f"{iso}|{var}|h{h}"
                rows.append({"key": key, "iso": iso, "variable": var, "horizon": h, "selected_model": f.get("primary_model"), **mon,
                             "by_regime": by_regime(pe["ensemble"], pe["naive"], lab)})
                pv[key] = (mon.get("full") or {}).get("p_value")
    sig = bh(pv)
    for r in rows:
        r["significant_after_fdr"] = r["key"] in sig
    summary = {}
    for var in sorted({r["variable"] for r in rows}):
        rr = [r for r in rows if r["variable"] == var and r["horizon"] == 1]
        if rr:
            lr = [r["full"]["loss_ratio"] for r in rr if r["full"]["loss_ratio"] is not None]
            k, n = sum(x < 1 for x in lr), len(lr)
            summary[var] = {"series": len(rr), "significant_after_fdr": sum(r["significant_after_fdr"] for r in rr),
                            "beats_naive_count": k, "sign_test_p": sum(math.comb(n, j) for j in range(k, n + 1)) / 2 ** n if n else None,
                            "median_loss_ratio": float(np.median([r["full"]["loss_ratio"] for r in rr if r["full"]["loss_ratio"] is not None])),
                            "deteriorating": sorted(r["iso"] for r in rr if r["status"] == "deteriorating"),
                            "cusum_alarms": sorted(r["iso"] for r in rr if r.get("cusum_alarm_at") is not None),
                            "selected_ensemble_without_significant_edge": sorted(r["iso"] for r in rr if r["selected_model"] == "ensemble" and not r["significant_after_fdr"])}
    return {"summary_h1": summary, "series": rows, "test": "Diebold-Mariano (HLN), squared error, ensemble vs naive; BH 10% across all series",
            "pooled_note": "sign test across countries treats them as independent; forecast errors are correlated across countries, so it overstates the evidence"}


def _thesis_ledger(docs: Path, today: str) -> dict:
    """forward record of published expected returns, scored once 12 months have passed (calibration of the theses)"""
    path = docs / "research/thesis_ledger.jsonl"
    idx = (read_json(docs / "companies/index.json", None) or {}).get("companies") or {}
    prices = {s["ticker"]: s.get("price") for s in (read_json(docs / "data.json", None) or {}).get("stocks", []) if s.get("ticker")}
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []
    month = today[:7]
    if idx and not any(r["month"] == month for r in rows):
        new = [{"month": month, "ticker": t, "expected_base": c["expected_base"], "price": prices.get(t), "confidence": c.get("confidence")}
               for t, c in sorted(idx.items()) if c.get("expected_base") is not None and prices.get(t)]
        if new:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a") as f:
                f.writelines(json.dumps(r) + "\n" for r in new)
            rows += new
    due = [r for r in rows if _months_between(r["month"] + "-01", today) >= 12 and prices.get(r["ticker"])]
    if len(due) < 20:
        return {"recorded": len(rows), "scored": len(due), "status": "accumulating (needs 20 theses at least 12 months old)"}
    exp = np.array([r["expected_base"] for r in due])
    real = np.array([(prices[r["ticker"]] / r["price"]) ** (12 / max(12, _months_between(r["month"] + "-01", today))) - 1 for r in due])
    rk = lambda a: np.argsort(np.argsort(a))
    ic = float(np.corrcoef(rk(exp), rk(real))[0, 1])
    by_conf = {}
    for lab in {r.get("confidence") for r in due}:
        m = [i for i, r in enumerate(due) if r.get("confidence") == lab]
        by_conf[str(lab)] = {"n": len(m), "mean_abs_error": float(np.mean(np.abs(exp[m] - real[m])))}
    return {"recorded": len(rows), "scored": len(due), "rank_ic": ic, "mean_expected": float(exp.mean()), "mean_realised": float(real.mean()),
            "bias": float(exp.mean() - real.mean()), "by_confidence": by_conf,
            "note": "realised uses the current price (no dividends); overlapping theses are not independent"}


def build(docs: Path, today: str | None = None) -> dict:
    docs = Path(docs)
    today = today or date.today().isoformat()
    reg = Registry(docs / "research/registry_log.jsonl")
    out = {"generated": today, "method": __doc__.strip(), "registry_chain_valid": reg.verify()}

    fc = read_json(docs / "forecasts.json", None)
    if fc:
        out["macro_forecasts"] = _forecast_governance(fc)

    mi = read_json(docs / "macro_intel.json", None) or {}
    ev = (mi.get("recession_model") or {}).get("evaluation") or {}
    if ev.get("predictions"):
        P = ev["predictions"]
        cal = calibration([p[2] for p in P], [p[4] for p in P])
        base = calibration([p[3] for p in P], [p[4] for p in P])
        early = [p for p in P if p[1] < np.median([q[1] for q in P])]
        late = [p for p in P if p not in early]
        halves = {nm: 1 - np.mean([(p[2] - p[4]) ** 2 for p in s]) / np.mean([(p[3] - p[4]) ** 2 for p in s]) if s else None for nm, s in (("first_half", early), ("second_half", late))}
        passed = bool(ev.get("brier_skill") and ev["brier_skill"] > 0 and all(v is not None and v > 0 for v in halves.values()))
        d = reg.evaluate("pooled_recession_logit", "recession", {"model": "pooled logistic", "x": ["cli_gap", "cli_6m", "policy_12m"], "target": "next-year GDP < 0"},
                         passed, {"brier_skill": ev.get("brier_skill"), "skill_halves": halves}, f"{max(p[1] for p in P)}-12", today)
        out["recession_model"] = {"calibration": cal, "base_rate_calibration": base, "skill_by_half": halves, "decision": d["decision"], "reason": d["reason"]}

    sr = read_json(docs / "research/signal_research.json", None) or {}
    tested = {k: r for k, r in (sr.get("results") or {}).items() if "p_value" in r}
    sigs = {}
    for k, r in tested.items():
        d = reg.evaluate(f"signal:{k}", "signal_research", {"candidate": k, "type": r.get("type"), "tests": "IC/OOS R2, halves, net L/S, BH 10%"},
                         bool(r.get("accepted")), {kk: r.get(kk) for kk in ("mean_ic", "ic_t_annual", "oos_r2", "p_value", "long_short_net_sharpe")},
                         sr.get("data_end") or today[:7] + "-01", today)
        sigs[k] = {"decision": d["decision"], "reason": d["reason"]}
    if tested:
        n_tr = reg.trials("signal_research")
        best = max(tested.items(), key=lambda kv: kv[1].get("long_short_net_sharpe") or -9)
        s_ann, months = best[1].get("long_short_net_sharpe"), best[1].get("months")
        dsr = deflated_sharpe(s_ann / math.sqrt(12), months, n_tr) if s_ann is not None and months else None
        out["signals"] = {"decisions": sigs, "family_trials": n_tr, "best_net_sharpe": {"candidate": best[0], "annual": s_ann, "deflated_sharpe_probability": dsr},
                          "locked": sorted(k for k in tested if reg.is_locked(f"signal:{k}"))}

    eq = read_json(docs / "equity_forecasts.json", None) or {}
    for part in ("markets", "sectors"):
        bt = (eq.get(part) or {}).get("backtest") or {}
        if "model_used" in bt:
            d = reg.evaluate(f"equity_model:{part}", "equity_forecast", {"model": "pre-specified ridge", "part": part}, bool(bt["model_used"]),
                             {k: bt.get(k) for k in ("oos_r2_vs_baseline", "mean_rank_ic", "ic_t_annual")}, (bt.get("period") or [None, today[:7]])[1][:7] + "-01", today)
            out.setdefault("equity_models", {})[part] = {"decision": d["decision"], "reason": d["reason"], **{k: bt.get(k) for k in ("oos_r2_vs_baseline", "ic_t_annual")}}

    gr = read_json(docs / "growth_risk.json", None) or {}
    if (gr.get("evaluation") or {}).get("quantile_scores"):
        e = gr["evaluation"]
        d = reg.evaluate("growth_at_risk", "growth_risk", {"model": "quantile regression", "x": e.get("predictors"), "h": e.get("horizon_quarters")},
                         bool(e.get("beats_unconditional")), {"skill_q05": e["quantile_scores"].get("0.05", {}).get("skill")}, e.get("data_end", today), today)
        out["growth_at_risk"] = {"decision": d["decision"], "reason": d["reason"]}

    ap = read_json(docs / "autopilot/latest.json", None) or {}
    if ap and not str(ap.get("mode", "")).startswith("historical"):
        for k, e in ((ap.get("plan") or {}).get("evidence") or {}).items():
            if (e.get("samples") or 0) >= 36:            # no decision is recorded before there is enough evidence to judge
                d = reg.evaluate(f"autopilot:{k}", "autopilot_signals", {"signal": k, "universe": "autopilot ETFs", "horizon_days": 21},
                                 bool((e.get("t") or 0) >= 2 and (e.get("posterior_ic") or 0) > 0), {kk: e.get(kk) for kk in ("samples", "mean_ic", "t", "posterior_ic")},
                                 (e.get("last") or today)[:7] + "-01", today)
                out.setdefault("autopilot_signals", {})[k] = {"decision": d["decision"], "reason": d["reason"]}
    tr = read_json(docs / "transmission.json", None) or {}
    st = lambda l: l.get("stability") or (l.get("historical_rejected") or {}).get("stability") or {}
    out["unstable_links"] = [{"macro": m, "target": t, **st(l)} for m, row in (tr.get("links") or {}).items() for t, l in row.items()
                             if isinstance(l, dict) and st(l).get("status") in ("breakdown", "shifted", "unstable")]
    try:
        import inspect
        from . import pit, signal_research
        src = inspect.getsource(signal_research)
        out["untested_variables"] = sorted(s for s in pit.SERIES if s not in src)
    except Exception:  # noqa: BLE001
        out["untested_variables"] = []
    out["thesis_calibration"] = _thesis_ledger(docs, today)
    out["registry"] = {"entries": len(reg.entries), "operational": sorted({e["id"] for e in reg.entries if reg.latest(e["id"])["decision"] in ("operational", "readmitted")}),
                       "rejected_or_locked": sorted({e["id"] for e in reg.entries if reg.is_locked(e["id"])}),
                       "families": {f: reg.trials(f) for f in sorted({e["family"] for e in reg.entries})}}
    write_json_atomic(docs / "research/governance.json", out)
    return {"forecast_series": len((out.get("macro_forecasts") or {}).get("series", [])), "registry_entries": len(reg.entries), "chain_valid": out["registry_chain_valid"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    print(json.dumps(build(ap.parse_args().docs)))


if __name__ == "__main__":
    main()
