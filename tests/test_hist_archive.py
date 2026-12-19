import datetime as dt, gzip, json, os, stat
from compass.hist import archive as A


def test_write_is_immutable_and_manifested(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "root", lambda: tmp_path)
    now = dt.datetime(2026, 12, 19, 12, 0, 0, tzinfo=dt.timezone.utc)
    p = A.write("x", b"abc", "txt", "u", rows=1, now=now)
    assert gzip.decompress(p.read_bytes()) == b"abc"
    assert not os.stat(p).st_mode & stat.S_IWUSR
    try:
        A.write("x", b"def", "txt", "u", now=now)
        assert False, "overwrote"
    except FileExistsError:
        pass
    m = [json.loads(l) for l in open(tmp_path / "MANIFEST.jsonl")]
    assert len(m) == 1 and m[0]["sha256"].startswith("ba7816bf")


def test_parquet_frames_and_sink(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "root", lambda: tmp_path)
    day = dt.date(2026, 12, 21)
    now = dt.datetime(2026, 12, 21, 22, 20, tzinfo=dt.timezone.utc)
    chart = {"AAA": {"chart": {"result": [{"timestamp": [1766361600], "indicators": {"quote": [
        {"open": [1.0], "high": [2.0], "low": [0.5], "close": [1.5], "volume": [100]}]}}]}}}
    A.write("prices", json.dumps(chart).encode(), "json", "u", now=now)
    A.write("failed", b"BBB", "txt", "u", now=now)
    store = {}
    import compass.hist.b2 as B
    monkeypatch.setattr(B, "upload", lambda auth, key, data, ctype="x": store.setdefault(key, data) and {
        "key": key, "file_id": "f", "bytes": len(data), "sha256": __import__("hashlib").sha256(data).hexdigest()})
    monkeypatch.setattr(B, "download", lambda auth, key: store[key])
    man = A.sink_b2(day, auth={})
    assert {o["key"] for o in man["objects"]} == {"prices/2026/12/2026-12-21.parquet", "failed/2026/12/2026-12-21.parquet"}
    assert A.restore_test(day, auth={})["checksum_failures"] == []
