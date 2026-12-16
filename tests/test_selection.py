import json
from pathlib import Path

from compass.selection import construct, rank, write_artifact
from compass.autopilot.config import UNIVERSE


def test_ranking_adapter_preserves_production_scores_and_full_coverage():
    docs = Path(__file__).parents[1] / "docs"
    result = rank(docs)
    production = json.loads((docs / "data.json").read_text())
    by_ticker = {r["ticker"]: r for r in production["stocks"]}
    assert len(result["strategic_instruments"]) == len(UNIVERSE) == 27
    assert len(result["coverage_members"]) >= 1000
    assert result["coverage"]["scored_companies"] == len(production["stocks"])
    assert all(r["score"] == by_ticker[r["ticker"]]["score"] for r in result["rows"])
    assert result["coverage"]["global_universe"] == len({r["ticker"] for r in result["coverage_members"]}) == 1000
    assert result["coverage"]["security_listing_records"] == len(result["coverage_members"])


def test_construct_uses_macro_etf_targets_and_preserves_unranked_holdings():
    docs = Path(__file__).parents[1] / "docs"
    r = rank(docs)
    result = construct(r, held={"SPY": 0.25, "UNMAPPED": 0.05})
    assert result["target"]["UNMAPPED"] == 0.05
    assert result["target"]["SPY"] == 0.25
    assert result["risk"]["strategic_etf"] == rank(docs)["allocation"]["risk_appetite"]
    assert "UNMAPPED" in result["risk"]["unranked_held"]
    assert sum(result["target"].values()) <= 1.0 + 1e-9
    assert any(p["proxy"] in result["target"] for p in r["etf_rows"])
    assert any(s in result["target"] for s in {x["ticker"] for x in r["rows"]})


def test_ranking_artifact_is_generated_from_production_scores(tmp_path):
    source = Path(__file__).parents[1] / "docs"
    (tmp_path / "data.json").write_bytes((source / "data.json").read_bytes())
    (tmp_path / "companies").mkdir()
    (tmp_path / "market/prices").mkdir(parents=True)
    path = write_artifact(tmp_path)
    out = json.loads(path.read_text())
    assert len(out["rows"]) == len(json.loads((tmp_path / "data.json").read_text())["stocks"])
    assert out["coverage"]["scored_companies"] == len(out["rows"])
