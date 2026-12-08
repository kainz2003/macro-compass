"""Statistical tools for the factor research (numpy only; deterministic given the seed).

  newey_west_t      mean and HAC t-statistic (Bartlett kernel), for autocorrelated / overlapping series
  stationary_bootstrap_idx / block_bootstrap_ci   Politis-Romano stationary bootstrap and percentile CIs
  sharpe            annualised Sharpe of periodic returns
  deflated_sharpe   Bailey & Lopez de Prado (2014) DSR: probability the true Sharpe exceeds the expected
                    maximum Sharpe of N trials, adjusted for skew, kurtosis and sample length
  pbo_cscv          Bailey et al. (2017) probability of backtest overfitting, combinatorially symmetric CV
  spa_test          Hansen (2005) SPA (consistent, studentised) and White (2000) Reality Check p-values
"""
from __future__ import annotations

import math
from itertools import combinations

import numpy as np

EULER = 0.5772156649015329
MIN_OBS = 24      # below this no bootstrap-based inference is reported


def _norm_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _norm_ppf(p):
    # Acklam rational approximation (|error| < 1.2e-9), avoids a scipy dependency
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02, 1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02, 6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00, -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00, 3.754408661907416e00]
    lo, hi = 0.02425, 1 - 0.02425
    if p < lo:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > hi:
        return -_norm_ppf(1 - p)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def andrews_lags(x) -> int:
    """Andrews (1991) AR(1) plug-in bandwidth for the Bartlett kernel."""
    x = np.asarray(x, float)
    x = x[~np.isnan(x)] - np.nanmean(x)
    n = len(x)
    if n < 10:
        return 0
    rho = float(np.clip((x[1:] @ x[:-1]) / (x[:-1] @ x[:-1]), -0.97, 0.97))
    alpha = 4 * rho ** 2 / ((1 - rho) ** 2 * (1 + rho) ** 2)
    return int(min(n - 2, math.floor(1.1447 * (alpha * n) ** (1 / 3))))


def long_run_var(x, lags: int | None = None) -> float:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    e = x - x.mean()
    n = len(e)
    lags = andrews_lags(x) if lags is None else lags
    s = e @ e / n
    for k in range(1, min(lags, n - 1) + 1):
        s += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return max(float(s), 1e-300)


def newey_west_t(x, lags: int | None = None) -> dict:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 3:
        return {"mean": float(np.mean(x)) if n else None, "t": None, "n": n, "lags": lags}
    lags = int(np.floor(4 * (n / 100) ** (2 / 9))) if lags is None else int(lags)
    e = x - x.mean()
    s = e @ e / n
    for k in range(1, min(lags, n - 1) + 1):
        s += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    se = math.sqrt(max(s, 1e-300) / n)
    return {"mean": float(x.mean()), "t": float(x.mean() / se), "se": se, "n": n, "lags": lags,
            "p_two_sided": 2 * (1 - _norm_cdf(abs(x.mean() / se)))}


def stationary_bootstrap_idx(n: int, mean_block: float, rng: np.random.Generator, reps: int | None = None) -> np.ndarray:
    """Politis-Romano stationary bootstrap indices; shape (n,) or (reps, n). Vectorised."""
    r = 1 if reps is None else reps
    new = rng.random((r, n)) < 1.0 / mean_block
    new[:, 0] = True
    starts = rng.integers(n, size=(r, n))
    pos = np.arange(n)
    first = np.maximum.accumulate(np.where(new, pos, 0), axis=1)          # index where the current block began
    idx = (np.take_along_axis(starts, first, axis=1) + (pos - first)) % n
    return idx[0] if reps is None else idx


def block_bootstrap_ci(x, stat=np.mean, mean_block: float | None = None, reps: int = 1000, alpha: float = 0.05, seed: int = 7,
                       overlap: int = 1) -> dict:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    mean_block = auto_block(x, overlap) if mean_block is None else mean_block
    if len(x) < max(MIN_OBS, 2 * mean_block):
        return {"estimate": float(stat(x)) if len(x) else None, "lo": None, "hi": None, "note": "sample too short for block bootstrap"}
    rng = np.random.default_rng(seed)
    bs = np.array([stat(x[i]) for i in stationary_bootstrap_idx(len(x), mean_block, rng, reps)])
    return {"estimate": float(stat(x)), "lo": float(np.quantile(bs, alpha / 2)), "hi": float(np.quantile(bs, 1 - alpha / 2)),
            "reps": reps, "mean_block": mean_block}


def sharpe(r, periods: int = 12) -> float | None:
    r = np.asarray(r, float)
    r = r[~np.isnan(r)]
    if len(r) < 3 or r.std(ddof=1) == 0:
        return None
    return float(r.mean() / r.std(ddof=1) * math.sqrt(periods))


def deflated_sharpe(sr_period: float, n_obs: int, n_trials: int, var_trials_sr: float, skew: float = 0.0,
                    kurt: float = 3.0) -> dict:
    """All Sharpe ratios per period (not annualised). Returns DSR = P(true SR > SR0)."""
    if n_trials < 1 or n_obs < 3:
        return {"dsr": None, "note": "insufficient trials or observations"}
    if n_trials == 1 or var_trials_sr <= 0:
        sr0 = 0.0
    else:
        sr0 = math.sqrt(var_trials_sr) * ((1 - EULER) * _norm_ppf(1 - 1 / n_trials) + EULER * _norm_ppf(1 - 1 / (n_trials * math.e)))
    denom = math.sqrt(max(1e-12, 1 - skew * sr_period + (kurt - 1) / 4 * sr_period ** 2))
    z = (sr_period - sr0) * math.sqrt(n_obs - 1) / denom
    return {"dsr": _norm_cdf(z), "sr0_period": sr0, "sr_period": sr_period, "n_trials": n_trials, "n_obs": n_obs}


def pbo_cscv(perf: np.ndarray, n_splits: int = 16, max_combos: int = 12870, seed: int = 7) -> dict:
    """perf: T x N matrix of per-period returns for N configurations (same periods)."""
    perf = np.asarray(perf, float)
    T, N = perf.shape
    if N < 2:
        return {"pbo": None, "note": "needs at least 2 configurations"}
    S = n_splits - n_splits % 2
    if T < S * 6:
        return {"pbo": None, "note": f"needs >= {S * 6} periods for {S} blocks (have {T})"}
    blocks = np.array_split(np.arange(T), S)
    sums = np.array([perf[b].sum(0) for b in blocks])
    sq = np.array([(perf[b] ** 2).sum(0) for b in blocks])
    cnt = np.array([len(b) for b in blocks])[:, None]
    combos = list(combinations(range(S), S // 2))
    if len(combos) > max_combos:
        rng = np.random.default_rng(seed)
        combos = [combos[i] for i in sorted(rng.choice(len(combos), max_combos, replace=False))]
    lam = []
    for c in combos:
        is_ = np.zeros(S, bool)
        is_[list(c)] = True

        def sr(mask):
            n = cnt[mask].sum()
            m = sums[mask].sum(0) / n
            v = sq[mask].sum(0) / n - m ** 2
            return m / np.sqrt(np.maximum(v, 1e-18))
        sr_is, sr_oos = sr(is_), sr(~is_)
        best = int(np.argmax(sr_is))
        rank = (sr_oos < sr_oos[best]).sum() + 0.5 * ((sr_oos == sr_oos[best]).sum() - 1) + 1     # 1..N
        w = rank / (N + 1)
        lam.append(math.log(w / (1 - w)))
    lam = np.array(lam)
    return {"pbo": float((lam <= 0).mean()), "n_combinations": len(combos), "n_splits": S, "n_configs": N,
            "logit_median": float(np.median(lam))}


def politis_white_block(x) -> float:
    """Optimal mean block length for the stationary bootstrap (Politis & White 2004; Patton, Politis &
    White 2009 correction), using a flat-top lag window with data-chosen bandwidth."""
    x = np.asarray(x, float)
    x = x[~np.isnan(x)] - np.nanmean(x)
    n = len(x)
    if n < 20:
        return 1.0
    kn = max(5, int(math.ceil(math.log10(n))))
    mmax = int(math.ceil(math.sqrt(n))) + kn
    c = 2.0 * math.sqrt(math.log10(n) / n)
    v = x @ x / n
    if v <= 0:                                         # constant series (e.g. two identical strategies): no dependence
        return 1.0
    rho = np.array([(x[k:] @ x[:-k]) / n / v for k in range(1, mmax + 1)])
    m_hat = 0
    for k in range(mmax - kn + 1):                     # first lag followed by kn insignificant autocorrelations
        if np.all(np.abs(rho[k:k + kn]) < c):
            m_hat = k
            break
    else:
        m_hat = mmax - kn
    M = min(2 * max(m_hat, 1), mmax)
    lam = lambda t: 1.0 if abs(t) <= 0.5 else (2 * (1 - abs(t)) if abs(t) <= 1 else 0.0)  # noqa: E731
    acov = [v] + [rho[k - 1] * v for k in range(1, M + 1)]
    g = sum(2 * lam(k / M) * k * acov[k] for k in range(1, M + 1))
    g0 = acov[0] + 2 * sum(lam(k / M) * acov[k] for k in range(1, M + 1))
    d = 2 * g0 ** 2
    b = (2 * g ** 2 / d) ** (1 / 3) * n ** (1 / 3) if d > 0 else 1.0
    return float(min(max(b, 1.0), n / 3))


def auto_block(x_or_T, overlap: int = 1) -> float:
    """Mean block length: Politis-White estimate from the data (or T^(1/3) if only T is known), never shorter
    than the forward-return overlap. Measured null size is reported in tests/test_research.py."""
    if np.ndim(x_or_T) == 0:
        return float(max(1.0, overlap, round(int(x_or_T) ** (1 / 3))))
    x = np.asarray(x_or_T, float)
    cols = x.reshape(len(x), -1).T
    return float(max(1.0, overlap, max(politis_white_block(c) for c in cols)))


def spa_test(diff: np.ndarray, reps: int = 1000, mean_block: float | None = None, seed: int = 7, overlap: int = 1) -> dict:
    """diff: T x K performance differentials (model_k - benchmark), larger = better.
    H0: no model beats the benchmark. Returns Hansen SPA (consistent) and White RC p-values."""
    d = np.asarray(diff, float)
    T, K = d.shape
    mean_block = auto_block(d, overlap) if mean_block is None else mean_block
    if T < max(MIN_OBS, 3 * mean_block):
        return {"spa_p": None, "rc_p": None, "note": f"sample too short ({T} periods)"}
    dbar = d.mean(0)
    rng = np.random.default_rng(seed)
    idxs = stationary_bootstrap_idx(T, mean_block, rng, reps)
    boot = d[idxs].mean(1)                                                  # reps x K
    # small-sample correction: the stationary bootstrap understates the variance of a persistent mean;
    # rescale bootstrap deviations (never shrink) to match the Newey-West/Andrews long-run variance.
    lrv_se = np.array([math.sqrt(long_run_var(d[:, k]) / T) for k in range(K)])
    bsd = boot.std(0, ddof=1)
    scale = np.where(bsd > 0, np.maximum(1.0, lrv_se / np.where(bsd > 0, bsd, 1)), 1.0)
    boot = dbar + (boot - dbar) * scale
    omega = np.sqrt(T) * boot.std(0, ddof=1)
    omega = np.where(omega > 0, omega, np.inf)
    t_spa = max(0.0, float(np.max(np.sqrt(T) * dbar / omega)))
    # Hansen's consistent recentring: keep the mean only for models significantly WORSE than the benchmark
    # (so they drop out of the max); all others are recentred to zero under H0.
    thresh = -np.sqrt((omega / np.sqrt(T)) ** 2 * 2 * np.log(np.log(T)))
    mu_c = np.where(dbar <= thresh, dbar, 0.0)
    stat_spa = np.max(np.sqrt(T) * (boot - dbar + mu_c) / omega, axis=1)
    spa_p = float((np.maximum(stat_spa, 0) >= t_spa).mean())
    v_rc = float(np.max(np.sqrt(T) * dbar))
    stat_rc = np.max(np.sqrt(T) * (boot - dbar), axis=1)
    rc_p = float((stat_rc >= v_rc).mean())
    return {"spa_p": spa_p, "rc_p": rc_p, "t_spa": t_spa, "n_models": K, "T": T, "reps": reps, "mean_block": mean_block,
            "best_model": int(np.argmax(dbar))}


def ols_hac(y, X, lags: int | None = None) -> dict | None:
    """OLS with Newey-West (Bartlett) standard errors. X excludes the constant (added here).
    Returns coefficients, HAC t-statistics and n; None when the sample is too short."""
    y = np.asarray(y, float)
    X = np.asarray(X, float).reshape(len(y), -1)
    ok = ~np.isnan(y) & ~np.isnan(X).any(1)
    y, X = y[ok], X[ok]
    n, k = len(y), X.shape[1] + 1
    if n < max(MIN_OBS, k + 10):
        return None
    A = np.column_stack([np.ones(n), X])
    AtA_inv = np.linalg.pinv(A.T @ A)
    b = AtA_inv @ A.T @ y
    u = y - A @ b
    L = andrews_lags(u) if lags is None else int(lags)
    g = A * u[:, None]
    S = g.T @ g
    for l in range(1, L + 1):
        w = 1 - l / (L + 1)
        G = g[l:].T @ g[:-l]
        S += w * (G + G.T)
    V = AtA_inv @ S @ AtA_inv
    se = np.sqrt(np.maximum(np.diag(V), 1e-300))
    return {"coef": b.tolist(), "t": (b / se).tolist(), "n": int(n), "lags": L}


def sharpe_diff_ci(a, b, periods: int = 12, reps: int = 1000, alpha: float = 0.05, seed: int = 7) -> dict:
    """Paired stationary-bootstrap interval for Sharpe(a) - Sharpe(b) (excess returns, same months)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    ok = ~np.isnan(a) & ~np.isnan(b)
    a, b = a[ok], b[ok]
    n = len(a)

    def sr(x):
        s = x.std(ddof=1)
        return x.mean() / s * np.sqrt(periods) if s > 0 else np.nan
    est = sr(a) - sr(b) if n > 2 else None
    if n < MIN_OBS:
        return {"estimate": est, "lo": None, "hi": None, "n": n, "note": "sample too short"}
    blk = auto_block(a - b)
    idx = stationary_bootstrap_idx(n, blk, np.random.default_rng(seed), reps)
    A, B = a[idx], b[idx]
    sa = A.mean(1) / A.std(1, ddof=1) * np.sqrt(periods)
    sb = B.mean(1) / B.std(1, ddof=1) * np.sqrt(periods)
    d = sa - sb
    return {"estimate": float(est), "lo": float(np.nanquantile(d, alpha / 2)), "hi": float(np.nanquantile(d, 1 - alpha / 2)),
            "p_le_0": float(np.mean(d <= 0)), "n": n, "mean_block": float(blk)}
