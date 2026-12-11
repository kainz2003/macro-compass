"""Economic calendar for the 30 economies with post-release intelligence.

Source: Yahoo Finance economic-events calendar (via compass.yahoo.CLIENT).
Stored append-only in docs/history/econ_events.json.
docs/calendar.json is the site view: upcoming and recent releases with
surprise, direction, history and observed market reaction.

Facts and model output are separated:
- facts: reported numbers
- assessment: computed surprise, beat/miss, direction and z-score
- interpretation: rule-based model text
- market reaction: observed ETF return, not a causal claim
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import statistics
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import globaldata as gd, history
from .yahoo import CLIENT, SOURCE, num, utcnow

log = logging.getLogger("compass.calendar")

ISO2_TO_3 = {
    "US": "USA", "CA": "CAN", "MX": "MEX", "BR": "BRA", "CL": "CHL",
    "GB": "GBR", "UK": "GBR", "DE": "DEU", "FR": "FRA", "IT": "ITA",
    "ES": "ESP", "NL": "NLD", "BE": "BEL", "CH": "CHE", "SE": "SWE",
    "DK": "DNK", "NO": "NOR", "PL": "POL", "TR": "TUR", "IL": "ISR",
    "SA": "SAU", "ZA": "ZAF", "JP": "JPN", "CN": "CHN", "IN": "IND",
    "KR": "KOR", "TW": "TWN", "AU": "AUS", "ID": "IDN", "SG": "SGP",
    "TH": "THA", "EU": "EUR", "EZ": "EUR", "EMU": "EUR",
}

EURO = ["DEU", "FRA", "ITA", "ESP", "NLD", "BEL"]

TZ = {
    "USA": "America/New_York",
    "CAN": "America/Toronto",
    "MEX": "America/Mexico_City",
    "BRA": "America/Sao_Paulo",
    "CHL": "America/Santiago",
    "GBR": "Europe/London",
    "DEU": "Europe/Berlin",
    "FRA": "Europe/Paris",
    "ITA": "Europe/Rome",
    "ESP": "Europe/Madrid",
    "NLD": "Europe/Amsterdam",
    "BEL": "Europe/Brussels",
    "CHE": "Europe/Zurich",
    "SWE": "Europe/Stockholm",
    "DNK": "Europe/Copenhagen",
    "NOR": "Europe/Oslo",
    "POL": "Europe/Warsaw",
    "TUR": "Europe/Istanbul",
    "ISR": "Asia/Jerusalem",
    "SAU": "Asia/Riyadh",
    "ZAF": "Africa/Johannesburg",
    "JPN": "Asia/Tokyo",
    "CHN": "Asia/Shanghai",
    "IND": "Asia/Kolkata",
    "KOR": "Asia/Seoul",
    "TWN": "Asia/Taipei",
    "AUS": "Australia/Sydney",
    "IDN": "Asia/Jakarta",
    "SGP": "Asia/Singapore",
    "THA": "Asia/Bangkok",
    "EUR": "Europe/Berlin",
}

# Non-IANA or legacy timezone identifiers normalized to canonical IANA names.
TIMEZONE_ALIASES = {
    "Europe/Frankfurt": "Europe/Berlin",
}

# (pattern, category, polarity, importance).
# Polarity +1: higher is stronger economy; -1: higher is weaker; 0: neither.
RULES = [
    (r"interest rate|rate decision|policy rate|cash rate|refinancing|deposit facility|bank rate|selic|repo rate", "central bank", 0, 3),
    (r"\bcore\b.*(cpi|pce|inflation|price)", "core inflation", 0, 3),
    (r"\bcpi\b|consumer price|inflation|\bhicp\b|\bpce\b", "inflation", 0, 3),
    (r"\bppi\b|producer price", "producer prices", 0, 2),
    (r"\bgdp\b|gross domestic", "gdp", 1, 3),
    (r"non.?farm|payroll|employment change|jobs", "employment", 1, 3),
    (r"unemployment|jobless|claims", "unemployment", -1, 2),
    (r"earnings|wage|average hourly", "wages", 0, 2),
    (r"retail sales", "retail sales", 1, 2),
    (r"industrial production|industrial output|manufacturing production", "industrial production", 1, 2),
    (r"\bpmi\b|purchasing manager|ism ", "pmi", 1, 2),
    (r"confidence|sentiment", "confidence", 1, 1),
    (r"trade balance|exports|imports|current account", "trade", 0, 1),
    (r"auction|bond|treasury|gilt|bund", "bond auction", 0, 1),
    (r"budget|fiscal|deficit", "fiscal", 0, 1),
    (r"crude|oil inventor|eia|natural gas storage", "energy", 0, 1),
]

# Model mapping for portfolio relevance; not an established causal link.
CATEGORY_SECTORS = {
    "central bank": ["FINL", "REIT", "UTIL", "TECH"],
    "inflation": ["*"],
    "core inflation": ["*"],
    "gdp": ["*"],
    "employment": ["*"],
    "unemployment": ["*"],
    "retail sales": ["DISC", "STAP"],
    "industrial production": ["INDU", "MATL", "ENRG"],
    "pmi": ["INDU", "MATL", "TECH"],
    "confidence": ["DISC"],
    "energy": ["ENRG"],
    "bond auction": ["FINL", "REIT", "UTIL"],
    "trade": ["INDU", "MATL"],
    "wages": ["DISC", "STAP"],
    "producer prices": ["MATL", "INDU"],
    "fiscal": ["*"],
}


def classify(name: str) -> tuple[str, int, int]:
    n = (name or "").lower()
    for pat, cat, pol, imp in RULES:
        if re.search(pat, n):
            return cat, pol, imp
    return "other", 0, 1


def parse_number(v):
    """Parse numbers or strings such as '3.2%', '-1.5K' or '250B'."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return num(v)

    m = re.fullmatch(
        r"\s*([-+]?\d+(?:\.\d+)?)\s*([%KMBT]?)\s*",
        str(v).replace(",", ""),
    )
    if not m:
        return None

    x = float(m.group(1))
    return x * {
        "": 1,
        "%": 1,
        "K": 1e3,
        "M": 1e6,
        "B": 1e9,
        "T": 1e12,
    }[m.group(2)]


def event_id(iso3: str, name: str, time_utc: str, period: str | None) -> str:
    raw = f"{iso3}|{name}|{time_utc[:10]}|{period or ''}"
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def to_utc(v) -> str | None:
    if v is None:
        return None

    try:
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None

    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)

    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_timezone(iso3: str) -> ZoneInfo:
    """Resolve a country's timezone safely, with a UTC fallback.

    This function deliberately does not trust timezone names supplied by
    calendar events. It uses the canonical ISO3 mapping in this module.
    """
    tz_name = TZ.get(iso3, "UTC")
    tz_name = TIMEZONE_ALIASES.get(tz_name, tz_name)

    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        log.warning(
            "Timezone %r unavailable for %s; attempting UTC fallback",
            tz_name,
            iso3,
        )

    try:
        return ZoneInfo("UTC")
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        return timezone.utc


def local_time(time_utc: str, iso3: str) -> str | None:
    """Convert a UTC release timestamp into the country's local time.

    Unknown or invalid timezones cannot crash the market-data workflow.
    """
    if not time_utc:
        return None

    try:
        timestamp = datetime.fromisoformat(
            str(time_utc).replace("Z", "+00:00")
        )
    except (TypeError, ValueError):
        log.warning("Invalid economic-calendar timestamp: %r", time_utc)
        return None

    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)

    target_zone = resolve_timezone(iso3)

    try:
        return timestamp.astimezone(target_zone).strftime(
            "%Y-%m-%d %H:%M %Z"
        )
    except (OverflowError, ValueError):
        log.warning(
            "Could not convert calendar timestamp %r for %s",
            time_utc,
            iso3,
        )
        return timestamp.astimezone(timezone.utc).strftime(
            "%Y-%m-%d %H:%M UTC"
        )


def _append(series: list, ts: str, v) -> bool:
    if v is None or (series and series[-1][1] == v):
        return False
    series.append([ts, v])
    return True


def merge(store: dict, rows: list[dict], retrieved: str) -> dict:
    """Merge Yahoo rows into the append-only store."""
    new_ev, released = 0, []

    for r in rows:
        code = str(r.get("Region") or "").upper()
        iso3 = ISO2_TO_3.get(code)

        if iso3 is None or (
            iso3 not in gd.ECONOMIES and iso3 != "EUR"
        ):
            continue

        name = str(r.get("Event") or "").strip()
        t = to_utc(r.get("Event Time"))

        if not name or not t:
            continue

        period = r.get("For")
        eid = event_id(iso3, name, t, period)
        cat, pol, imp = classify(name)

        e = store["events"].get(eid)

        if e is None:
            e = store["events"][eid] = {
                "id": eid,
                "iso3": iso3,
                "event": name,
                "period": period,
                "time_utc": t,
                "category": cat,
                "polarity": pol,
                "importance": imp,
                "first_seen": retrieved,
                "facts": {
                    "actual": [],
                    "consensus": [],
                    "prior": [],
                    "revised_prior": [],
                },
            }
            new_ev += 1

        had = bool(e["facts"]["actual"])

        for k, col in (
            ("actual", "Actual"),
            ("consensus", "Expected"),
            ("prior", "Last"),
            ("revised_prior", "Revised"),
        ):
            _append(e["facts"][k], retrieved, parse_number(r.get(col)))

        if e["facts"]["actual"] and not had:
            e["released_first_seen"] = retrieved
            released.append(eid)

        e["last_updated"] = retrieved

    return {
        "new_events": new_ev,
        "new_releases": released,
    }


def latest(s):
    return s[-1][1] if s else None


def assess(e: dict, store: dict) -> dict:
    """Compute the assessment from reported facts only."""
    f = e["facts"]

    a = latest(f["actual"])
    c = latest(f["consensus"])
    p = (
        latest(f["revised_prior"])
        if f["revised_prior"]
        else latest(f["prior"])
    )

    out = {
        "actual": a,
        "consensus": c,
        "prior": p,
        "released": a is not None,
    }

    if a is not None and c is not None:
        out["surprise"] = a - c
        out["surprise_pct"] = (a - c) / abs(c) if c else None

        if e["polarity"]:
            out["vs_consensus"] = (
                "beat"
                if (a - c) * e["polarity"] > 0
                else "miss"
                if a != c
                else "in line"
            )
        else:
            out["vs_consensus"] = (
                "above consensus"
                if a > c
                else "below consensus"
                if a < c
                else "in line"
            )

    if a is not None and p is not None:
        d = a - p
        out["change_vs_prior"] = d

        if e["polarity"]:
            out["direction"] = (
                "improved"
                if d * e["polarity"] > 0
                else "deteriorated"
                if d
                else "unchanged"
            )
        else:
            out["direction"] = (
                "higher" if d > 0 else "lower" if d < 0 else "unchanged"
            )

    past = sorted(
        (
            x
            for x in store["events"].values()
            if x["iso3"] == e["iso3"]
            and x["event"] == e["event"]
            and x["time_utc"] < e["time_utc"]
            and x["facts"]["actual"]
        ),
        key=lambda x: x["time_utc"],
    )

    out["history"] = [
        {
            "time_utc": x["time_utc"],
            "period": x.get("period"),
            "actual": latest(x["facts"]["actual"]),
            "consensus": latest(x["facts"]["consensus"]),
        }
        for x in past[-8:]
    ]

    surps = [
        h["actual"] - h["consensus"]
        for h in out["history"]
        if h["actual"] is not None and h["consensus"] is not None
    ]

    if out.get("surprise") is not None and len(surps) >= 4:
        sd = statistics.pstdev(surps)
        out["surprise_z"] = (
            round(out["surprise"] / sd, 2) if sd else None
        )

    return out


def interpretation(e: dict, a: dict) -> str | None:
    """Rule-based model text. Never asserts a market cause."""
    if not a.get("released"):
        return None

    parts = []

    if a.get("vs_consensus"):
        parts.append(f"{e['event']} came in {a['vs_consensus']}")

    if a.get("direction"):
        parts.append(
            f"and was {a['direction']} versus the prior reading"
        )

    if (
        a.get("surprise_z") is not None
        and abs(a["surprise_z"]) >= 1.5
    ):
        parts.append(
            "(a large surprise relative to this release's recent history, "
            f"z = {a['surprise_z']})"
        )

    if (
        e["category"] in ("inflation", "core inflation")
        and a.get("vs_consensus") == "above consensus"
    ):
        parts.append(
            "- an above-consensus inflation print is typically read as "
            "hawkish for policy-rate expectations"
        )
    elif (
        e["category"] in ("inflation", "core inflation")
        and a.get("vs_consensus") == "below consensus"
    ):
        parts.append(
            "- a below-consensus inflation print is typically read as "
            "dovish for policy-rate expectations"
        )

    return " ".join(parts) + "." if parts else None


def reaction(docs: Path, iso3: str, time_utc: str) -> dict | None:
    """Observed close-to-close return of the country's ETF on release day."""
    from .market import gd_etf30, safe

    isos = EURO if iso3 == "EUR" else [iso3]
    etf = gd_etf30().get(isos[0])

    p = (
        docs / "market/prices" / f"{safe(etf)}.json"
        if etf
        else None
    )

    if not p or not p.exists():
        return None

    bars = json.loads(p.read_text(encoding="utf-8"))["bars"]
    d = time_utc[:10]

    idx = next(
        (i for i, b in enumerate(bars) if b[0] >= d),
        None,
    )

    if idx is None or idx == 0:
        return None

    return {
        "etf": etf,
        "date": bars[idx][0],
        "return": bars[idx][4] / bars[idx - 1][4] - 1,
        "note": (
            "observed return on the release day; "
            "not attributed to the release"
        ),
    }


def update(
    docs: Path,
    client=CLIENT,
    today: date | None = None,
    back: int = 14,
    ahead: int = 21,
) -> dict:
    today = today or date.today()

    sp = docs / "history/econ_events.json"

    store = (
        json.loads(sp.read_text(encoding="utf-8"))
        if sp.exists()
        else {
            "schema": 1,
            "source": SOURCE,
            "events": {},
        }
    )

    res = client.economic_events(
        (today - timedelta(days=back)).isoformat(),
        (today + timedelta(days=ahead)).isoformat(),
    )

    if not res.get("ok"):
        log.warning(
            "economic calendar unavailable: %s (stored events kept)",
            res.get("error"),
        )
        counts = {
            "new_events": 0,
            "new_releases": [],
            "error": res.get("error"),
        }
    else:
        counts = merge(
            store,
            res["data"] or [],
            res["retrieved_at"],
        )
        history.write_json_atomic(sp, history.clean(store))

    lo = (today - timedelta(days=back)).isoformat()
    hi = (today + timedelta(days=ahead)).isoformat()

    view = []

    for e in sorted(
        store["events"].values(),
        key=lambda x: x["time_utc"],
    ):
        if not (lo <= e["time_utc"][:10] <= hi):
            continue

        a = assess(e, store)

        view.append(
            {
                **{
                    k: e[k]
                    for k in (
                        "id",
                        "iso3",
                        "event",
                        "period",
                        "time_utc",
                        "category",
                        "importance",
                    )
                },
                "local_time": local_time(
                    e["time_utc"],
                    e["iso3"],
                ),
                "facts": {
                    k: a.get(k)
                    for k in ("actual", "consensus", "prior")
                },
                "assessment": {
                    k: a.get(k)
                    for k in (
                        "released",
                        "surprise",
                        "surprise_pct",
                        "vs_consensus",
                        "change_vs_prior",
                        "direction",
                        "surprise_z",
                        "history",
                    )
                },
                "interpretation": interpretation(e, a),
                "market_reaction": (
                    reaction(docs, e["iso3"], e["time_utc"])
                    if a["released"]
                    else None
                ),
                "affected_sectors": CATEGORY_SECTORS.get(
                    e["category"],
                    [],
                ),
                "countries": (
                    EURO if e["iso3"] == "EUR" else [e["iso3"]]
                ),
                "source": SOURCE,
                "last_updated": e.get("last_updated"),
            }
        )

    doc = {
        "meta": {
            "generated": utcnow(),
            "window": [lo, hi],
            "source": SOURCE,
            "fetch_ok": bool(res.get("ok")),
            "importance_basis": (
                "model-assigned from the event name "
                "(3 high, 2 medium, 1 low)"
            ),
            "interpretation_basis": (
                "rule-based model text; facts and assessment "
                "are computed from reported numbers"
            ),
            "sector_mapping_basis": (
                "commonly discussed links (model mapping), "
                "not established causal effects"
            ),
        },
        "events": view,
    }

    history.write_json_atomic(
        docs / "calendar.json",
        history.clean(doc),
    )

    return {
        "events_in_window": len(view),
        "new_events": counts["new_events"],
        "new_releases": len(counts["new_releases"]),
        "fetch_ok": bool(res.get("ok")),
    }