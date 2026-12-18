"""Phase D data-quality report: constituents, price coverage, identity mismatches, exits / corporate actions and
per-rebalance exclusions with reasons, by year. Research only; derived counts only (no vendor data)."""
from __future__ import annotations

import pandas as pd

REASONS = ("pending_download", "identity_mismatch", "truncated_history", "no_listing", "no_price_other",
           "not_yet_trading", "exited_before_date", "no_fundamentals")


def exclusion_reason(t: str, d: pd.Timestamp, adj: pd.DataFrame, verdicts: dict, current: set, exits: dict) -> str | None:
    """why member t is not in the priced universe on d (None = included)"""
    s = adj[t].dropna() if t in adj else None
    if s is not None and len(s):
        if s.index[0] > d:
            return "not_yet_trading" if t in current else "truncated_history"
        if (t in exits and pd.Timestamp(exits[t]) <= d) or (d - s.index[-1]).days > 5:
            return "exited_before_date"
        return None
    if t in current:
        return "no_price_other"
    v = verdicts.get(t)
    if v is None:
        return "pending_download"
    rs = " ".join(v.get("reasons") or [])
    if "name mismatch" in rs:
        return "identity_mismatch"
    if "history starts" in rs:
        return "truncated_history"
    if "no overlapping" in rs:
        return "no_listing"
    return "no_price_other"


def rebalance_exclusions(members: pd.DataFrame, adj: pd.DataFrame, verdicts: dict, current: set, exits: dict,
                         has_fund: pd.DataFrame | None = None) -> pd.DataFrame:
    """one row per decision date: members, included, and a count per exclusion reason"""
    rows = []
    for d in members.index:
        mem = members.columns[members.loc[d]]
        c = {r: 0 for r in REASONS}
        inc = 0
        for t in mem:
            r = exclusion_reason(t, d, adj, verdicts, current, exits)
            if r:
                c[r] += 1
            else:
                inc += 1
                if has_fund is not None and not (t in has_fund and bool(has_fund.at[d, t])):
                    c["no_fundamentals"] += 1     # priced but no PIT fundamentals (counted, not excluded)
        rows.append({"date": d, "members": len(mem), "priced": inc, **c})
    return pd.DataFrame(rows).set_index("date")


def extreme_moves(adj: pd.DataFrame, members: pd.DataFrame, thr: float = 0.5) -> list[dict]:
    """daily moves beyond +-thr while a member (possible unadjusted split / spin-off or bad print), for review"""
    r = adj.pct_change(fill_method=None)
    out = []
    for t in r.columns:
        x = r[t][(r[t].abs() > thr)]
        for d, v in x.items():
            me = members.index[members.index >= d]
            if len(me) and t in members and members.at[me[0], t]:
                out.append({"ticker": t, "date": str(d.date()), "return": round(float(v), 4)})
    return out


def by_year(m: dict, members: pd.DataFrame, excl: pd.DataFrame, verdicts: dict, actions: dict, removed: list[str]) -> dict:
    out = {}
    for y in sorted(set(members.index.year)):
        mm = members[members.index.year == y]
        names = set(mm.columns[mm.any()])
        rm = [t for t in removed if t in names]
        e = excl[excl.index.year == y]
        exits = [a for a in actions.values() if a.get("last_traded", "")[:4] == str(y) and a["event"] != "still_listed"]
        out[str(y)] = {
            "constituents": len(names),
            "removed_members_in_year": len(rm),
            "removed_with_valid_prices": sum(1 for t in rm if verdicts.get(t, {}).get("ok")),
            "removed_identity_mismatch": sum(1 for t in rm if "name mismatch" in " ".join(verdicts.get(t, {}).get("reasons") or [])),
            "removed_incomplete_or_missing": sum(1 for t in rm if not verdicts.get(t, {}).get("ok")),
            "member_months_priced_share": round(float(e["priced"].sum() / e["members"].sum()), 4) if len(e) else None,
            "exclusions_member_months": {r: int(e[r].sum()) for r in REASONS if r in e and e[r].sum()},
            "exits": len(exits),
            "exits_by_resolution": {k: sum(1 for a in exits if a["resolution"] == k) for k in ("successor-linked", "inferred", "unresolved")},
        }
    return out
