"""Runs the JavaScript suites (portfolio core, private API on SQLite with the real D1 migration, Access JWT checks)."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_javascript_suites():
    files = sorted(str(p) for p in (ROOT / "tests/js").glob("*.test.mjs"))
    r = subprocess.run(["node", "--test", "--no-warnings", *files], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",   errors="replace", timeout=300)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]
    assert "fail 0" in r.stdout
