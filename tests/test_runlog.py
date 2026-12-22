import sys
from src.core import runlog


def test_tee_writes_console_and_file(tmp_path):
    fh = open(tmp_path / "a.log", "w", encoding="utf-8")
    seen = []

    class S:
        def write(self, s): seen.append(s)
        def flush(self): pass

    t = runlog._Tee(S(), fh)
    t.write("你好")
    fh.close()
    assert seen == ["你好"]
    assert (tmp_path / "a.log").read_text(encoding="utf-8") == "你好"


def test_tee_survives_missing_stream(tmp_path):
    fh = open(tmp_path / "b.log", "w", encoding="utf-8")
    t = runlog._Tee(None, fh)
    t.write("x")
    t.flush()
    fh.close()
    assert (tmp_path / "b.log").read_text(encoding="utf-8") == "x"


def test_setup_log_returns_path_and_restores(tmp_path, monkeypatch):
    monkeypatch.setattr(runlog, "log_path", lambda: str(tmp_path / "SchoolScraper.log"))
    old = sys.stdout, sys.stderr
    try:
        p = runlog.setup_log()
        print("hello-log")
        sys.stdout.flush()
    finally:
        sys.stdout, sys.stderr = old
    assert "hello-log" in open(p, encoding="utf-8").read()


def test_is_admin_false_off_windows():
    import os
    if os.name != "nt":
        assert runlog.is_admin() is False
