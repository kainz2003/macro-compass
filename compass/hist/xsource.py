"""External research sources for Phase D: Johnbrick123/sp500-data (membership intervals keyed by permanent labels,
prices, PERMNOs) and two snapshot-style membership lists (chinobing, thuningxu) used only as cross-checks.
Research only. Raw files live in HIST_DIR/ext (not in git: no licence file in any of the three repositories).

Identity rule: a Johnbrick label (e.g. 'GENZ-201104', 'STI-201912') is the security identity; a bare ticker is not.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from . import store

JB_RELEASE = "https://github.com/Johnbrick123/sp500-data/releases/download/data/"
SNAPSHOTS = {"chinobing": "/home/user/chinobing/historical_sp500_constituents/sp_500_historical_components.csv",
             "thuningxu": "/home/user/thuningxu/sp500nq100/sp500_components_history.csv"}
SUFFIX = re.compile(r"-\d{6}$")


def jb_dir() -> Path:
    return store.root() / "ext" / "johnbrick"


def base(label: str) -> str:
    """'GENZ-201104' -> 'GENZ' (display only: never use the base as an identity)"""
    return SUFFIX.sub("", label)


def norm(t: str) -> str:
    return str(t).strip().upper().replace(".", "-")


JB_FILES = ["prices.parquet", "membership_intervals.parquet", "no_trade_days.csv", "exit_gaps.csv", "recycled_tickers.csv",
            "renames.csv"]


def jb_fetch() -> dict:
    """download the Johnbrick release files (overwrites the raw files only; derived caches rebuild when older)"""
    import requests
    d = jb_dir()
    d.mkdir(parents=True, exist_ok=True)
    out = {}
    for f in JB_FILES:
        r = requests.get(JB_RELEASE + f, timeout=600)
        if r.status_code == 200 and r.content:
            tmp = d / (f + ".part")
            tmp.write_bytes(r.content)
            tmp.replace(d / f)
        out[f] = r.status_code
    (d / "retrieved.txt").write_text(pd.Timestamp.now(tz="UTC").isoformat())
    return out


def jb_membership() -> pd.DataFrame:
    m = pd.read_parquet(jb_dir() / "membership_intervals.parquet")
    m["base"] = m["ticker"].map(base)
    return m


def jb_renames() -> dict:
    p = jb_dir() / "renames.csv"
    return dict(pd.read_csv(p).values) if p.exists() else {}


def jb_members_on(jm: pd.DataFrame, d) -> set[str]:
    d = pd.Timestamp(d)
    return set(jm.loc[(jm.start <= d) & (jm.end.isna() | (jm.end > d)), "ticker"])


def snapshots(name: str) -> pd.DataFrame:
    s = pd.read_csv(SNAPSHOTS[name])
    s["date"] = pd.to_datetime(s["date"])
    s["set"] = s["tickers"].map(lambda x: {norm(t) for t in str(x).split(",") if t})
    return s.sort_values("date").set_index("date")["set"]


def snap_on(s: pd.Series, d) -> set[str] | None:
    k = s.index.searchsorted(pd.Timestamp(d), side="right") - 1
    return s.iloc[k] if k >= 0 else None


def canonical(tickers: set[str], chain: dict) -> set[str]:
    """map every ticker forward through rename chains (same issuer, new symbol) for comparison only"""
    out = set()
    for t in tickers:
        seen = set()
        while t in chain and t not in seen:
            seen.add(t)
            t = chain[t]
        out.add(t)
    return out


def compare(dates, ours_fn, chain: dict) -> tuple[pd.DataFrame, dict]:
    """per date: count per source and pairwise disagreements after rename normalisation; plus, per ticker, the
    dates on which sources disagreed (for the discrepancy list). Nothing is resolved here."""
    jm = jb_membership()
    snaps = {k: snapshots(k) for k in SNAPSHOTS if Path(SNAPSHOTS[k]).exists()}
    rows, disc = [], {}
    for d in dates:
        S = {"ours": canonical({norm(t) for t in ours_fn(d)}, chain),
             "johnbrick": canonical({norm(base(t)) for t in jb_members_on(jm, d)}, chain)}
        for k, s in snaps.items():
            x = snap_on(s, d)
            if x is not None:
                S[k] = canonical(x, chain)
        r = {"date": d, **{f"n_{k}": len(v) for k, v in S.items()}}
        for k in S:
            if k != "johnbrick":
                r[f"{k}_vs_jb"] = len(S[k] ^ S["johnbrick"])
        allt = set().union(*S.values())
        for t in allt:
            who = tuple(sorted(k for k, v in S.items() if t in v))
            if len(who) < len(S):
                disc.setdefault(t, {}).setdefault(who, []).append(str(pd.Timestamp(d).date()))
        rows.append(r)
    return pd.DataFrame(rows).set_index("date"), disc


def discrepancy_list(disc: dict, min_months: int = 2) -> list[dict]:
    out = []
    for t, d in disc.items():
        for who, ds in d.items():
            if len(ds) >= min_months:
                out.append({"ticker": t, "in_sources": list(who), "months": len(ds), "first": ds[0], "last": ds[-1]})
    return sorted(out, key=lambda x: -x["months"])


# ---------------------------------------------------------------- Johnbrick prices -> research panel
def raw_close(g: pd.DataFrame) -> pd.Series:
    """as-traded close for one label: Yahoo rows store split-adjusted closes, so multiply each by the product of
    all split ratios dated after it; Tiingo / CRSP / WIKI rows are already as traded"""
    g = g.sort_values("date")
    sp = g["stock_splits"].fillna(0).replace(0, 1).astype(float).values
    after = pd.Series(sp[::-1]).cumprod().values[::-1]                    # product of splits on/after each row
    after = pd.Series(after, index=g.index).shift(-1).fillna(1.0)        # strictly after the row
    return g["close"].where(g["source"] != "yahoo", g["close"] * after)


def jb_panel(start: str = "2008-01-01", labels: set | None = None, force: bool = False) -> dict:
    """{'adj', 'close' (as traded), 'no_trade' (bool), 'source'}: wide frames by label, cached as a pickle"""
    p = jb_dir() / f"panel_{start[:4]}.pkl"
    src = jb_dir() / "prices.parquet"
    if p.exists() and not force and p.stat().st_mtime >= src.stat().st_mtime:
        return pd.read_pickle(p)
    df = pd.read_parquet(jb_dir() / "prices.parquet", columns=["date", "ticker", "close", "adj_close", "stock_splits", "source"])
    df["date"] = pd.to_datetime(df["date"])
    if labels is not None:
        df = df[df.ticker.isin(labels)]
    df["raw"] = df.groupby("ticker", group_keys=False).apply(raw_close)
    df = df[df.date >= start]
    nt = pd.read_csv(jb_dir() / "no_trade_days.csv", parse_dates=["date"])
    nt = nt[nt.date >= start]
    out = {"adj": df.pivot(index="date", columns="ticker", values="adj_close"),
           "close": df.pivot(index="date", columns="ticker", values="raw"),
           "source_mix": df.groupby("ticker")["source"].agg(lambda s: s.value_counts().to_dict()).to_dict()}
    out["no_trade"] = pd.DataFrame(False, index=out["adj"].index, columns=out["adj"].columns)
    for r in nt.itertuples():
        if r.ticker in out["no_trade"].columns and r.date in out["no_trade"].index:
            out["no_trade"].at[r.date, r.ticker] = True
    pd.to_pickle(out, p)
    return out


def jb_mask(jm: pd.DataFrame, me: pd.DatetimeIndex) -> pd.DataFrame:
    """decision-date membership by label (start <= t < end)"""
    cols = sorted(jm.ticker.unique())
    out = pd.DataFrame(False, index=me, columns=cols)
    for r in jm.itertuples():
        out.loc[(me >= r.start) & ((me < r.end) if pd.notna(r.end) else True), r.ticker] = True
    return out.loc[:, out.any()]


def crosswalk(jm: pd.DataFrame, m: dict, chain: dict, start: str = "2009-01-01") -> dict:
    """{label: our ticker} for labels that were members on/after start: same base ticker (or the same after rename
    chains) AND overlapping membership intervals. Unmatched labels are left out (reported, not guessed)."""
    def fwd(t):
        seen = set()
        while t in chain and t not in seen:
            seen.add(t); t = chain[t]
        return t
    ours = {}
    for t, ivs in m["intervals"].items():
        ours.setdefault(fwd(norm(t)), []).append((t, ivs))
    out = {}
    for r in jm[(jm.end.isna()) | (jm.end > start)].itertuples():
        s, e = r.start, r.end if pd.notna(r.end) else pd.Timestamp("2100-01-01")
        best = None
        for t, ivs in ours.get(fwd(norm(base(r.ticker))), []):
            ov = sum(max(0, (min(e, pd.Timestamp(b) if b else pd.Timestamp("2100-01-01")) - max(s, pd.Timestamp(a) if a else pd.Timestamp("1900-01-01"))).days) for a, b in ivs)
            if ov > 0 and (best is None or ov > best[1]):
                best = (t, ov)
        if best:
            out[r.ticker] = best[0]
    return out
