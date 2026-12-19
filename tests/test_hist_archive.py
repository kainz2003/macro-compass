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
