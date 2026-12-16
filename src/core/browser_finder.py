"""找出本機可用的 Chromium 系瀏覽器（Chrome 優先，其次 Edge／Chromium／Brave），必要時用 winget 安裝 Chrome。

nodriver 找不到 Chrome 時只會丟出難懂的錯誤；這裡先檢查，找不到就給明確訊息。
Windows 10／11 內建 Edge（Chromium 核心），所以幾乎所有人至少有一個可用的。
"""
import os
import re
import shutil
import subprocess
import sys

# (名稱, 候選路徑樣板)；樣板中的環境變數會被展開
_WIN_CANDIDATES = [
    ("Google Chrome", [r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
                       r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
                       r"%LocalAppData%\Google\Chrome\Application\chrome.exe"]),
    ("Microsoft Edge", [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
                        r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"]),
    ("Brave", [r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe",
               r"%LocalAppData%\BraveSoftware\Brave-Browser\Application\brave.exe"]),
    ("Chromium", [r"%LocalAppData%\Chromium\Application\chrome.exe"]),
]
_MAC_CANDIDATES = [
    ("Google Chrome", ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]),
    ("Microsoft Edge", ["/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]),
    ("Chromium", ["/Applications/Chromium.app/Contents/MacOS/Chromium"]),
]
_LINUX_NAMES = [("Google Chrome", ["google-chrome", "google-chrome-stable"]),
                ("Chromium", ["chromium", "chromium-browser"]),
                ("Microsoft Edge", ["microsoft-edge", "microsoft-edge-stable"])]

CHROME_DOWNLOAD_URL = "https://www.google.com/chrome/"


def _expand(pattern):
    """展開 %ENV%（Windows 寫法），並把反斜線換成目前系統的分隔符號。"""
    out = re.sub(r"%([^%]+)%", lambda m: os.environ.get(m.group(1), m.group(0)), pattern)
    return out.replace("\\", os.sep)


def _from_registry():
    """Windows：從 App Paths 登錄檔找 Chrome／Edge（涵蓋裝在非預設位置的情況）。"""
    try:
        import winreg
    except ImportError:
        return []
    found = []
    for name, exe in (("Google Chrome", "chrome.exe"), ("Microsoft Edge", "msedge.exe")):
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                    path, _ = winreg.QueryValueEx(k, "")
                    found.append((name, path))
            except OSError:
                pass
    return found


def find_browser(platform=None, env=None):
    """回傳 (名稱, 路徑)；找不到回 None。platform／env 參數僅供測試注入。"""
    platform = platform or sys.platform
    if env is not None:
        os.environ.update(env)
    override = os.environ.get("SCHOOL_BROWSER_PATH")
    if override and os.path.isfile(override):
        return ("自訂瀏覽器", override)

    if platform.startswith("win"):
        for name, patterns in _WIN_CANDIDATES:
            for p in patterns:
                path = _expand(p)
                if os.path.isfile(path):
                    return (name, path)
        for name, path in _from_registry():
            if os.path.isfile(path):
                return (name, path)
    elif platform == "darwin":
        for name, paths in _MAC_CANDIDATES:
            for p in paths:
                if os.path.isfile(p):
                    return (name, p)
    else:
        for name, cmds in _LINUX_NAMES:
            for c in cmds:
                path = shutil.which(c)
                if path:
                    return (name, path)
    return None


def browser_status():
    """給前端顯示：有沒有瀏覽器、是哪一個、能不能一鍵安裝。"""
    found = find_browser()
    return {
        "found": bool(found),
        "name": found[0] if found else None,
        "path": found[1] if found else None,
        "can_install": sys.platform.startswith("win") and shutil.which("winget") is not None,
        "download_url": CHROME_DOWNLOAD_URL,
    }


def install_chrome(timeout=600):
    """用 winget 安裝 Google Chrome（會跳出 Windows 的系統管理員確認視窗，需使用者按「是」）。
    回傳 (成功與否, 訊息)。只在使用者按下安裝鈕時由伺服器呼叫。"""
    if not sys.platform.startswith("win"):
        return False, "自動安裝只支援 Windows，請手動安裝 Chrome：" + CHROME_DOWNLOAD_URL
    winget = shutil.which("winget")
    if not winget:
        return False, "這台電腦沒有 winget，請手動安裝 Chrome：" + CHROME_DOWNLOAD_URL
    cmd = [winget, "install", "-e", "--id", "Google.Chrome", "--silent",
           "--accept-package-agreements", "--accept-source-agreements"]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "安裝逾時，請手動安裝 Chrome：" + CHROME_DOWNLOAD_URL
    except OSError as e:
        return False, f"無法執行 winget（{e}），請手動安裝 Chrome：" + CHROME_DOWNLOAD_URL
    if find_browser():
        return True, "Chrome 安裝完成"
    tail = (p.stdout or p.stderr or "").strip().splitlines()[-3:]
    return False, "安裝沒有完成（可能在系統管理員視窗按了「否」）：" + " ".join(tail)
