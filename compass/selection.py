"""Desk adapter for Macro Compass production outputs.

This module does not define a new score. Company rank/score fields are copied from
the existing docs/data.json production run; the ETF target comes from the
existing Macro Compass allocation portfolio. Unscored members of the global
security master remain coverage-only and are never promoted into a trade list.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import config
from .portfolio import build as build_portfolio
from .recommend import conviction

SCORE_VERSION = "production-data-score + macro-allocation"
TOP_STOCKS = 10


def _load(docs: Path) -> dict:
    p = Path(docs) / "data.json"
    if not p.exists():
        raise FileNotFoundError(
            f"Macro Compass production data is missing: {p}"
        )

    d = json.loads(p.read_text(encoding="utf-8"))

    if not isinstance(d.get("stocks"), list) or not isinstance(
        d.get("allocation"), dict
    ):
        raise ValueError(
            "docs/data.json does not contain the production stocks "
            "and allocation outputs"
        )

    return d


def rank(docs: Path, **_kwargs) -> dict:
    """Expose production company scores and the existing ETF allocation ranking."""
    d = _load(docs)
    rows = []

    for r in d["stocks"]:
        raw = ((r.get("verification") or {}).get("raw") or {})

        if r.get("score") is None:
            continue

        adv, bar_date = None, None
        hist = Path(docs) / "market/prices" / f"{r['ticker']}.json"

        try:
            bars = json.loads(
                hist.read_text(encoding="utf-8")
            ).get("bars", [])[-21:]

            samples = [
                (float(b[4]), float(b[6]))
                for b in bars
                if len(b) > 6 and b[4] and b[6]
            ]

            if samples:
                adv = sum(px * vol for px, vol in samples) / len(samples)
                bar_date = bars[-1][0]

        except (OSError, ValueError, TypeError, IndexError):
            pass

        valuation, thesis = {}, {}

        try:
            company = json.loads(
                (
                    Path(docs) / "companies" / f"{r['ticker']}.json"
                ).read_text(encoding="utf-8")
            )

            valuation = company.get("valuation") or {}
            thesis = company.get("thesis") or {}

        except (OSError, ValueError):
            pass

        rows.append({
            "ticker": r["ticker"],
            "name": r.get("name"),
            "score": float(r["score"]),
            "rank": r.get("rank"),
            "price": raw.get("price") or raw.get("last_close"),
            "adv": adv,
            "price_as_of": bar_date,
            "value": valuation.get("value_per_share"),
            "bear": (valuation.get("scenarios") or {}).get("bear"),
            "bull": (valuation.get("scenarios") or {}).get("bull"),
            "er_base": (
                valuation.get("expected_returns") or {}
            ).get("base"),
            "er_bear": (
                valuation.get("expected_returns") or {}
            ).get("bear"),
            "confidence_label": (
                valuation.get("confidence") or {}
            ).get("label"),
            "valuation_date": valuation.get("valuation_date"),
            "thesis": thesis,
            "sector": r.get("sector"),
            "archetype": r.get("sector"),
            "coverage": r.get("coverage"),
            "provisional": r.get("provisional", False),
            "why": r.get("why"),
            "components": {
                k: r.get(k)
                for k in (
                    "s_regime",
                    "s_momentum",
                    "s_quality",
                    "s_value",
                    "s_analyst",
                )
            },
            "source": "docs/data.json:stocks",
        })

    rows.sort(
        key=lambda r: (
            r["rank"] is None,
            r["rank"] or 10**9,
            -r["score"],
            r["ticker"],
        )
    )

    etfs = d["allocation"].get("portfolio", {}).get("positions", [])

    for e in etfs:
        try:
            bars = json.loads(
                (
                    Path(docs)
                    / "market/prices"
                    / f"{e['proxy']}.json"
                ).read_text(encoding="utf-8")
            ).get("bars", [])[-21:]

            samples = [
                (float(b[4]), float(b[6]))
                for b in bars
                if len(b) > 6 and b[4] and b[6]
            ]

            e["adv"] = (
                sum(px * vol for px, vol in samples) / len(samples)
                if samples else None
            )
            e["price_as_of"] = bars[-1][0] if bars else None

        except (OSError, ValueError, TypeError, IndexError, KeyError):
            e["adv"], e["price_as_of"] = None, None

    members = _coverage_members(Path(docs), d)

    from .autopilot.config import UNIVERSE as ETF_UNIVERSE

    strategic_instruments = [
        {
            "ticker": t,
            "asset_class": v[0],
            "region": v[1],
            "currency_exposure": v[2],
            "sector": v[3],
            "price_available": (
                Path(docs) / "market/prices" / f"{t}.json"
            ).exists(),
        }
        for t, v in sorted(ETF_UNIVERSE.items())
    ]

    return {
        "generated": d.get("meta", {}).get("generated"),
        "score_version": SCORE_VERSION,
        "rows": rows,
        "etf_rows": etfs,
        "allocation": d["allocation"],
        "coverage_members": members,
        "strategic_instruments": strategic_instruments,
        "coverage": {
            "scored_companies": len(rows),
            "global_universe": len({
                r.get("ticker") for r in members if r.get("ticker")
            }),
            "security_listing_records": len(members),
            "strategic_instruments": len(strategic_instruments),
            "valued_companies": sum(
                r.get("value") is not None for r in rows
            ),
            "with_liquidity": sum(
                r.get("adv") is not None for r in rows
            ),
        },
    }


def _coverage_members(docs: Path, production: dict) -> list[dict]:
    """All distinct companies in the global universe plus scored production names."""
    p = docs / "research/global/universe.json"
    members = []

    if p.exists():
        members = [
            {
                "ticker": r.get("ticker"),
                "name": r.get("name"),
                "country": r.get("index_country"),
                "sector": r.get("sector_gics"),
                "issuer_id": r.get("issuer_id"),
                "source": "global security universe",
                "price_available": bool(r.get("has_price")),
                "research_status": (
                    "scored"
                    if any(
                        x.get("ticker") == r.get("ticker")
                        for x in production["stocks"]
                    )
                    else "coverage only"
                ),
            }
            for r in json.loads(
                p.read_text(encoding="utf-8")
            ).get("companies", [])
        ]

    known = {r.get("ticker") for r in members}
    known_issuers = {
        r.get("issuer_id")
        for r in members
        if r.get("issuer_id")
    }

    master_path = docs / "universe/security_master.json"
    master = {}

    if master_path.exists():
        try:
            master = {
                r.get("ticker"): r
                for r in json.loads(
                    master_path.read_text(encoding="utf-8")
                ).get("securities", [])
            }
        except (OSError, ValueError):
            master = {}

    for r in production["stocks"]:
        if r.get("ticker") not in known:
            issuer = (
                master.get(r.get("ticker")) or {}
            ).get("issuer_id")

            if issuer and issuer in known_issuers:
                continue

            raw = (
                (r.get("verification") or {}).get("raw") or {}
            )

            members.append({
                "ticker": r.get("ticker"),
                "name": r.get("name"),
                "country": r.get("country"),
                "sector": r.get("sector"),
                "issuer_id": issuer,
                "source": "production stock universe",
                "price_available": raw.get("price") is not None,
                "research_status": "scored",
            })

            known.add(r.get("ticker"))

            if issuer:
                known_issuers.add(issuer)

    return members


def _universe_count(docs: Path) -> int:
    p = docs / "research/global/universe.json"

    if not p.exists():
        return 0

    try:
        return len(
            json.loads(
                p.read_text(encoding="utf-8")
            ).get("companies", [])
        )
    except (OSError, ValueError):
        return 0


def construct(
    ranking: dict,
    held: dict | None = None,
    max_position: float = 0.10,
    max_sector: float = 0.30,
) -> dict:
    """Construct targets with individual and sector exposure limits."""
    held = held or {}
    max_position = float(max_position)
    max_sector = float(max_sector)

    if not 0 < max_position <= 1 or not 0 < max_sector <= 1:
        raise ValueError("Invalid portfolio risk limits")

    candidates = []

    for r in ranking["rows"]:
        cparts = r.get("components") or {}

        signals = [
            cparts.get("s_momentum", 50) > 50
            if cparts.get("s_momentum") is not None else None,
            cparts.get("s_quality", 50) > 50
            if cparts.get("s_quality") is not None else None,
            cparts.get("s_value", 50) > 50
            if cparts.get("s_value") is not None else None,
        ]

        conviction_score, _, level = conviction(
            r["score"],
            signals,
            float(r.get("coverage") or 0),
        )

        candidates.append({
            "id": r["ticker"],
            "proxy": r["ticker"],
            "score": r["score"],
            "conviction": conviction_score,
            "level": level,
            "sector": r.get("sector"),
        })

    stock_pf = build_portfolio(
        candidates,
        TOP_STOCKS,
        "conviction",
    )

    active_budget = 0.20

    try:
        from .autopilot.config import DEFAULTS as AP_DEFAULTS
        active_budget = float(
            AP_DEFAULTS["active"]["tilt_budget"]
        )
    except (ImportError, KeyError, TypeError):
        pass

    active_budget = min(max(active_budget, 0.0), 0.20)

    stock_w = {
        p["proxy"]: float(p["weight"]) * active_budget
        for p in stock_pf["positions"]
    }

    alloc = ranking.get("allocation") or {}

    equity_budget = float(
        (alloc.get("risk_appetite") or {}).get("equity", 0.0) or 0.0
    )

    etf_w = {
        p["proxy"]: (
            float(p["weight"]) * equity_budget * (1 - active_budget)
        )
        for p in ranking.get("etf_rows", [])
        if p.get("proxy") and p.get("weight") is not None
    }

    target = dict(stock_w)

    for symbol, weight in etf_w.items():
        target[symbol] = target.get(symbol, 0.0) + weight

    model_weight = sum(target.values())

    unmodeled_held_weight = sum(
        float(w)
        for s, w in held.items()
        if s not in target
    )

    free_weight = max(
        0.0,
        1.0 - unmodeled_held_weight,
    )

    model_scale = (
        min(1.0, free_weight / model_weight)
        if model_weight > 0 else 1.0
    )

    target = {
        s: max(0.0, float(w) * model_scale)
        for s, w in target.items()
    }

    # Preserve existing unmodelled holdings for review.
    for symbol, weight in held.items():
        if symbol not in target:
            target[symbol] = float(weight)

    # Build instrument metadata.
    rows = {
        r["ticker"]: r
        for r in ranking["rows"]
    }

    for p in ranking.get("etf_rows", []):
        if p.get("proxy"):
            rows[p["proxy"]] = {
                "ticker": p["proxy"],
                "name": p.get("name"),
                "score": p.get("relative_score"),
                "rank": p.get("sector_rank"),
                "sector": p.get("sector"),
                "archetype": p.get("sector"),
                "adv": p.get("adv"),
                "price_as_of": p.get("price_as_of"),
                "why": p.get("why"),
                "components": {
                    "relative_score": p.get("relative_score")
                },
                "source": "docs/data.json:allocation",
            }

    # Resolve missing ETF sectors from the strategic instrument universe.
    strategic_sectors = {
        p["ticker"]: p.get("sector")
        for p in ranking.get("strategic_instruments", [])
        if p.get("ticker") and p.get("sector")
    }

    for p in ranking.get("etf_rows", []):
        symbol = p.get("proxy")

        if symbol and symbol in rows and not rows[symbol].get("sector"):
            rows[symbol]["sector"] = strategic_sectors.get(symbol)

    for p in ranking.get("strategic_instruments", []):
        rows.setdefault(
            p["ticker"],
            {
                "ticker": p["ticker"],
                "score": None,
                "sector": p.get("sector"),
                "archetype": (
                    p.get("sector") or p.get("asset_class")
                ),
                "currency_exposure": p.get("currency_exposure"),
                "source": "strategic policy universe",
            },
        )

    for p in ranking.get("coverage_members", []):
        if p.get("ticker"):
            rows.setdefault(
                p["ticker"],
                {
                    "ticker": p["ticker"],
                    "score": None,
                    "sector": p.get("sector"),
                    "archetype": (
                        p.get("sector") or "unclassified"
                    ),
                    "source": p.get("source"),
                },
            )

    # Apply the 10% individual cap to BOTH model sleeves.
    model_symbols = set(stock_w) | set(etf_w)

    for symbol in model_symbols:
        if symbol in target:
            target[symbol] = min(target[symbol], max_position)

    # Missing sector classifications must remain visible and block eligibility.
    unclassified_exposure = {
        s: w
        for s, w in target.items()
        if w > 0 and not rows.get(s, {}).get("sector")
    }

    # Aggregate exposures by sector.
    sector_members = {}

    for symbol, weight in target.items():
        if weight <= 0:
            continue

        sector = rows.get(symbol, {}).get("sector")

        if sector:
            sector_members.setdefault(sector, []).append(symbol)

    sector_weights = {}

    for sector, members in sector_members.items():
        fixed = [
            s for s in members
            if s not in model_symbols
        ]

        adjustable = [
            s for s in members
            if s in model_symbols
        ]

        fixed_weight = sum(target[s] for s in fixed)
        adjustable_weight = sum(target[s] for s in adjustable)

        available = max(
            0.0,
            max_sector - fixed_weight,
        )

        if adjustable_weight > available and adjustable_weight > 0:
            scale = available / adjustable_weight

            for symbol in adjustable:
                target[symbol] *= scale

        sector_weights[sector] = sum(
            target[symbol] for symbol in members
        )

    # Final risk checks after all scaling.
    individual_breaches = {
        s: w
        for s, w in target.items()
        if w > max_position + 1e-8
    }

    sector_breaches = {
        s: w
        for s, w in sector_weights.items()
        if w > max_sector + 1e-8
    }

    allocation_eligible = not (
        individual_breaches
        or sector_breaches
        or unclassified_exposure
    )

    notes = {
        r["ticker"]: (
            r.get("why")
            or f"Production Macro Compass score {r['score']:.1f}; rank {r.get('rank')}"
        )
        for r in ranking["rows"]
    }

    notes.update({
        p["proxy"]: p.get(
            "why",
            "Macro allocation target",
        )
        for p in ranking.get("etf_rows", [])
        if p.get("proxy")
    })

    return {
        "target": target,
        "notes": notes,
        "rows": rows,
        "risk": {
            "stock_sleeve": stock_pf,
            "strategic_etf": alloc.get("risk_appetite"),
            "sector_weights": sector_weights,
            "max_position": max_position,
            "max_sector": max_sector,
            "individual_breaches": individual_breaches,
            "sector_breaches": sector_breaches,
            "unclassified_exposure": unclassified_exposure,
            "allocation_eligible": allocation_eligible,
            "model_scale": model_scale,
            "unmodeled_held_weight": unmodeled_held_weight,
            "cash_target": max(
                0.0,
                1.0 - sum(target.values()),
            ),
            "unranked_held": sorted(
                set(held) - set(rows)
            ),
        },
    }


def write_artifact(docs: Path) -> Path:
    """Generate desk ranking input from production data; do not recompute scores."""
    d = rank(docs)

    p = Path(docs) / "research/company_ranking.json"
    p.parent.mkdir(parents=True, exist_ok=True)

    p.write_text(
        json.dumps(d, indent=1, ensure_ascii=False),
        encoding="utf-8",
    )

    return p


if __name__ == "__main__":
    import argparse

    a = argparse.ArgumentParser()
    a.add_argument("--docs", type=Path, default=Path("docs"))

    print(write_artifact(a.parse_args().docs))