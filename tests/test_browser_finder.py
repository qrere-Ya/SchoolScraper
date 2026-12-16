import os
from src.core import browser_finder as bf


def _touch(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"")
    return str(path)


def test_windows_prefers_chrome_over_edge(tmp_path, monkeypatch):
    pf, pf86 = tmp_path / "pf", tmp_path / "pf86"
    chrome = _touch(pf / "Google/Chrome/Application/chrome.exe")
    _touch(pf86 / "Microsoft/Edge/Application/msedge.exe")
    monkeypatch.setenv("ProgramFiles", str(pf)); monkeypatch.setenv("ProgramFiles(x86)", str(pf86))
    monkeypatch.setenv("LocalAppData", str(tmp_path / "la")); monkeypatch.delenv("SCHOOL_BROWSER_PATH", raising=False)
    monkeypatch.setattr(bf, "_from_registry", lambda: [])
    assert bf.find_browser(platform="win32") == ("Google Chrome", chrome)


def test_windows_falls_back_to_edge(tmp_path, monkeypatch):
    pf86 = tmp_path / "pf86"
    edge = _touch(pf86 / "Microsoft/Edge/Application/msedge.exe")
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "pf")); monkeypatch.setenv("ProgramFiles(x86)", str(pf86))
    monkeypatch.setenv("LocalAppData", str(tmp_path / "la")); monkeypatch.delenv("SCHOOL_BROWSER_PATH", raising=False)
    monkeypatch.setattr(bf, "_from_registry", lambda: [])
    assert bf.find_browser(platform="win32") == ("Microsoft Edge", edge)


def test_windows_none_found(tmp_path, monkeypatch):
    for v in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
        monkeypatch.setenv(v, str(tmp_path / v))
    monkeypatch.delenv("SCHOOL_BROWSER_PATH", raising=False)
    monkeypatch.setattr(bf, "_from_registry", lambda: [])
    assert bf.find_browser(platform="win32") is None


def test_registry_location_used(tmp_path, monkeypatch):
    odd = _touch(tmp_path / "D/chrome.exe")
    for v in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
        monkeypatch.setenv(v, str(tmp_path / v))
    monkeypatch.delenv("SCHOOL_BROWSER_PATH", raising=False)
    monkeypatch.setattr(bf, "_from_registry", lambda: [("Google Chrome", odd)])
    assert bf.find_browser(platform="win32") == ("Google Chrome", odd)


def test_env_override(tmp_path, monkeypatch):
    p = _touch(tmp_path / "mybrowser.exe")
    monkeypatch.setenv("SCHOOL_BROWSER_PATH", p)
    assert bf.find_browser(platform="win32") == ("自訂瀏覽器", p)


def test_install_not_windows(monkeypatch):
    monkeypatch.setattr(bf.sys, "platform", "linux")
    ok, msg = bf.install_chrome()
    assert not ok and bf.CHROME_DOWNLOAD_URL in msg


def test_install_runs_winget_and_rechecks(monkeypatch):
    calls = []
    monkeypatch.setattr(bf.sys, "platform", "win32")
    monkeypatch.setattr(bf.shutil, "which", lambda n: "C:/winget.exe")
    monkeypatch.setattr(bf.subprocess, "run", lambda cmd, **k: calls.append(cmd) or type("P", (), {"stdout": "", "stderr": ""})())
    monkeypatch.setattr(bf, "find_browser", lambda *a, **k: ("Google Chrome", "x"))
    ok, _ = bf.install_chrome()
    assert ok and "Google.Chrome" in calls[0]


def test_install_declined_reports_failure(monkeypatch):
    monkeypatch.setattr(bf.sys, "platform", "win32")
    monkeypatch.setattr(bf.shutil, "which", lambda n: "C:/winget.exe")
    monkeypatch.setattr(bf.subprocess, "run", lambda cmd, **k: type("P", (), {"stdout": "cancelled", "stderr": ""})())
    monkeypatch.setattr(bf, "find_browser", lambda *a, **k: None)
    ok, msg = bf.install_chrome()
    assert not ok and "cancelled" in msg
