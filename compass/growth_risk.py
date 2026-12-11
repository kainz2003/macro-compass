"""US growth-at-risk: the conditional distribution of growth, not just its mean (docs/growth_risk.json).

Method (Adrian, Boyarchenko and Giannone, "Vulnerable Growth", AER 2019): quantile regressions of average real GDP
growth over the next four quarters on current growth and the Chicago Fed NFCI, at quantiles 5/25/50/75/95%.
Quantile crossing is removed by sorting (rearrangement).

Point-in-time rules: growth is the FIRST-RELEASE annualised q/q rate (ALFRED), both as predictor and target. A row for
quarter q (predictors known at the end of q) has a target that is known only after quarter q+4's advance estimate, so
a forecast made at the end of quarter t trains on rows q <= t-5 only. The NFCI is a revised series (no vintages): this
is a stated look-ahead risk in the evaluation.

Validation: expanding walk-forward from 60 training rows; pinball (quantile) loss vs the unconditional quantile of the
same training targets; Diebold-Mariano on the 5% pinball losses with HAC lag 3 (overlapping targets). The model is
reported as operational only if the 5% quantile beats the unconditional quantile (skill > 0, one-sided p < 0.10);
otherwise the unconditional distribution is published.
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np

from .model_governance import dm_losses
from .history import read_json, write_json_atomic

TAUS = (0.05, 0.25, 0.5, 0.75, 0.95)
GDP, FCI = "A191RL1Q225SBEA", "NFCI"
H = 4


def qreg(X: np.ndarray, y: np.ndarray, tau: float, iters: int = 200) -> np.ndarray:
    """quantile regression by iteratively reweighted least squares (check loss)"""
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    for _ in range(iters):
        r = y - X @ b
        w = np.where(r >= 0, tau, 1 - tau) / np.maximum(np.abs(r), 1e-6)
        Xw = X * w[:, None]
        nb = np.linalg.solve(X.T @ Xw + 1e-9 * np.eye(X.shape[1]), Xw.T @ y)
        if np.max(np.abs(nb - b)) < 1e-8:
            return nb
        b = nb
    return b


def pinball(y: float, q: float, tau: float) -> float:
    return (tau - (y < q)) * (y - q)


def _q(i: int) -> str:
    y, k = divmod(i, 4)
    return f"{y}-{3 * k + 1:02d}-01"


def _qi(s: str) -> int:
    return int(s[:4]) * 4 + (int(s[5:7]) - 1) // 3


def rows(P) -> list[dict]:
    if not (P.has(GDP) and P.has(FCI)):
        return []
    g = {_qi(p): v for p, v in P.known(GDP, "2999-12-31")}
    fci = P.known(FCI, "2999-12-31")
    out = []
    for q in range(min(g), max(g) + 1):
        end = f"{_q(q + 1)[:7]}-01"                       # first day after quarter q: predictors known at the end of q
        known = [v for p, v in P.known(GDP, end)]
        f = [v for p, v in fci if p < end]
        if not known or not f:
            continue
        tgt = [g.get(q + k) for k in range(1, H + 1)]
        out.append({"q": q, "x": [1.0, known[-1], f[-1]], "y": float(np.mean(tgt)) if all(t is not None for t in tgt) else None})
    return out


def predict(train: list[dict], x: list[float]) -> list[float]:
    X, y = np.array([r["x"] for r in train]), np.array([r["y"] for r in train])
    return sorted(float(np.dot(qreg(X, y, t), x)) for t in TAUS)


def evaluate(R: list[dict], min_train: int = 60) -> dict | None:
    by = {r["q"]: r for r in R}
    recs = []
    for r in R:
        if r["y"] is None:
            continue
        train = [by[q] for q in by if q <= r["q"] - (H + 1) and by[q]["y"] is not None]
        if len(train) < min_train:
            continue
        qm = predict(train, r["x"])
        qu = list(np.quantile([t["y"] for t in train], TAUS))
        recs.append((r["q"], r["y"], qm, qu))
    if len(recs) < 20:
        return None
    sc = {}
    for i, t in enumerate(TAUS):
        lm = [pinball(y, qm[i], t) for _, y, qm, _ in recs]
        lu = [pinball(y, qu[i], t) for _, y, _, qu in recs]
        sc[str(t)] = {"model": float(np.mean(lm)), "unconditional": float(np.mean(lu)), "skill": 1 - float(np.mean(lm)) / float(np.mean(lu)) if np.mean(lu) else None}
        if t == 0.05:
            dm = dm_losses(lm, lu, H)
    cov = float(np.mean([y < qm[0] for _, y, qm, _ in recs]))
    ok = bool(sc["0.05"]["skill"] and sc["0.05"]["skill"] > 0 and dm and dm["p_value"] is not None and dm["p_value"] < 0.10)
    return {"forecasts": len(recs), "period": [_q(recs[0][0]), _q(recs[-1][0])], "quantile_scores": sc, "dm_q05": dm,
            "q05_exceedance_rate": cov, "q05_exceedance_expected": 0.05, "beats_unconditional": ok, "predictors": ["current growth (first release)", "NFCI"],
            "horizon_quarters": H, "data_end": _q(recs[-1][0])}


def build(docs: Path, today: str | None = None) -> dict:
    docs = Path(docs)
    today = today or date.today().isoformat()
    store = read_json(docs / "research/pit/macro.json", None)
    out = {"generated": today, "method": __doc__.strip(), "kinds": {"quantiles": "model output", "evaluation": "walk-forward backtest"}}
    R = []
    if store:
        from .pit import PIT
        R = rows(PIT(store))
    if not R:
        out.update(available=False, reason="needs first-release GDP growth and the NFCI in the point-in-time store (daily run with FRED_API_KEY)")
    else:
        ev = evaluate(R)
        out["evaluation"] = ev
        known = [r for r in R if r["y"] is not None]
        cur = R[-1]
        qm = predict(known, cur["x"]) if len(known) >= 60 else None
        qu = [float(v) for v in np.quantile([r["y"] for r in known], TAUS)] if known else None
        use = bool(ev and ev["beats_unconditional"] and qm)
        out["current"] = {"as_of_quarter": _q(cur["q"]), "inputs": {"growth": cur["x"][1], "nfci": cur["x"][2]},
                          "published": dict(zip(map(str, TAUS), qm if use else qu)), "basis": "quantile model (validated)" if use else "unconditional distribution (model not validated)",
                          "model_quantiles": dict(zip(map(str, TAUS), qm)) if qm else None, "unconditional_quantiles": dict(zip(map(str, TAUS), qu)) if qu else None,
                          "target": "average annualised real GDP growth over the next four quarters (first releases)"}
        out["available"] = True
    write_json_atomic(docs / "growth_risk.json", json.loads(json.dumps(out, default=float)))
    return {"available": out["available"], "operational": bool((out.get("evaluation") or {}).get("beats_unconditional"))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    print(json.dumps(build(ap.parse_args().docs)))


if __name__ == "__main__":
    main()
