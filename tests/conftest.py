import pytest

import build_data


@pytest.fixture(autouse=True)
def _isolate_history(tmp_path, monkeypatch):
    """No test may write to the live docs/history archive: point the default at a temp folder."""
    monkeypatch.setattr(build_data, "HISTORY_DIR", tmp_path / "history")
