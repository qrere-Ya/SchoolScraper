"""執行日誌與環境檢查：讓 EXE 出狀況時留下可回報的紀錄，而不是視窗一閃就消失。"""
import os
import sys
import tempfile


class _Tee:
    """把輸出同時寫到原本的主控台與日誌檔；任一邊失敗都不影響程式。"""

    def __init__(self, stream, fh):
        self._stream = stream
        self._fh = fh

    def write(self, s):
        if self._stream is not None:
            try:
                self._stream.write(s)
            except Exception:
                pass
        try:
            self._fh.write(s)
            self._fh.flush()
        except Exception:
            pass
        return len(s)

    def flush(self):
        for t in (self._stream, self._fh):
            try:
                if t is not None:
                    t.flush()
            except Exception:
                pass

    def isatty(self):
        return False

    def __getattr__(self, name):
        if self._stream is None:
            raise AttributeError(name)
        return getattr(self._stream, name)


def log_path():
    """日誌放在 EXE 旁邊（原始碼執行則放專案根目錄）；寫不進去就改放暫存資料夾。"""
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for folder in (base, tempfile.gettempdir()):
        path = os.path.join(folder, "SchoolScraper.log")
        try:
            with open(path, "a", encoding="utf-8"):
                pass
            return path
        except OSError:
            continue
    return None


def setup_log():
    """把 stdout／stderr 同步寫進日誌檔（每次啟動覆寫舊檔）。回傳日誌路徑，失敗回傳 None。"""
    path = log_path()
    if not path:
        return None
    try:
        fh = open(path, "w", encoding="utf-8", errors="replace")
    except OSError:
        return None
    sys.stdout = _Tee(sys.stdout, fh)
    sys.stderr = _Tee(sys.stderr, fh)
    return path


def is_admin():
    """Windows 上是否以系統管理員身分執行；其他系統一律回傳 False。"""
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def pause_if_frozen():
    """EXE 異常結束時停住視窗，讓使用者看得到錯誤；原始碼執行不停。"""
    if getattr(sys, "frozen", False):
        try:
            input("\n發生錯誤，請把上方訊息（或 SchoolScraper.log）截圖回報。按 Enter 鍵關閉...")
        except Exception:
            pass
