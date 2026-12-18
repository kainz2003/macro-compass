"""Gzip-JSON cache outside the repository. Public SEC / Wikipedia data could be committed, but bulk research data
is kept out of git on purpose (size, and licensed sources such as Tiingo share this cache root)."""
from __future__ import annotations

import gzip
import json
import os
import time
from pathlib import Path


def root() -> Path:
    p = Path(os.environ.get("HIST_DIR") or Path.home() / ".cache/macro-compass/hist")
    p.mkdir(parents=True, exist_ok=True)
    return p


def path(*parts: str) -> Path:
    p = root().joinpath(*parts)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def read(p: Path):
    if not p.exists():
        return None
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return json.load(f)


def write(p: Path, obj) -> None:
    tmp = p.with_suffix(p.suffix + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(obj, f, separators=(",", ":"), default=str)
    os.replace(tmp, p)


def fresh(p: Path, max_age_days: float) -> bool:
    return p.exists() and (time.time() - p.stat().st_mtime) < max_age_days * 86400
