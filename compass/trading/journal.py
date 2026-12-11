"""Append-only, hash-chained audit journal (JSON lines) for the paper-trading engine.

Each record: {seq, ts, kind, data, prev, hash}; hash = sha256(prev + canonical JSON of the record without hash).
Kinds: snapshot (inputs used for a cycle, by content hash), decision, risk_rejection, order, fill, halt, reconcile,
control (kill / pause / resume / cancel_all). `verify()` re-computes the chain; a broken chain is reported, never repaired.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def canon(o) -> str:
    return json.dumps(o, sort_keys=True, separators=(",", ":"), default=str)


class Journal:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._last = None
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self._last = json.loads(line)

    def append(self, kind: str, data: dict, ts: str | None = None) -> dict:
        rec = {"seq": (self._last["seq"] + 1) if self._last else 1, "ts": ts or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "kind": kind, "data": data, "prev": self._last["hash"] if self._last else "0" * 64}
        rec["hash"] = hashlib.sha256((rec["prev"] + canon({k: v for k, v in rec.items() if k != "hash"})).encode()).hexdigest()
        with self.path.open("a", encoding="utf-8") as f:
            f.write(canon(rec) + "\n")
        self._last = rec
        return rec

    def records(self, kind: str | None = None) -> list[dict]:
        if not self.path.exists():
            return []
        out = [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()]
        return [r for r in out if kind is None or r["kind"] == kind]

    def verify(self) -> dict:
        prev, n = "0" * 64, 0
        for r in self.records():
            h = hashlib.sha256((prev + canon({k: v for k, v in r.items() if k != "hash"})).encode()).hexdigest()
            if r["prev"] != prev or r["hash"] != h:
                return {"ok": False, "broken_at": r["seq"]}
            prev, n = r["hash"], n + 1
        return {"ok": True, "records": n}
