import os
import sys

# 直接執行 `python src/server.py` 時，sys.path[0] 是 src/ 而不是專案根目錄，找不到 `src.core`；補上根目錄
if not getattr(sys, "frozen", False):
    _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _root not in sys.path:
        sys.path.insert(0, _root)

import webbrowser
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn
from contextlib import asynccontextmanager
# Windows 主控台預設編碼（cp1252／cp950）印不出 🚀 等符號，會讓伺服器啟動失敗；一律改用 UTF-8
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # 沒有主控台（stream 為 None）或不支援 reconfigure
        pass

from src.core.scraper import run_audit, BrowserNotFound, LoginError, NeedDept, PROGRESS
from src.core import browser_finder
from src.core import depts
from src.core import rules as rules_mod
from src.core.demo_data import build_demo

class AuditRequest(BaseModel):
    student_id: str
    password: str
    is_eng: bool
    is_headless: bool
    dept: Optional[str] = None            # 學系代碼（例如 280）；空白則由學號／成績頁抬頭判斷
    cohort: Optional[int] = None          # 適用學年度（降轉、轉學可手動指定）；空白則由學號推算
    refresh_rules: bool = False           # 強制重新抓取修課計畫表
    athlete: Optional[bool] = None        # 運動績優生（體保生）：None＝自動偵測、True／False＝手動指定

@asynccontextmanager
async def lifespan(app: FastAPI):
    webbrowser.open("http://127.0.0.1:16888")
    print("\n" + "="*50)
    print("🚀 伺服器已啟動！")
    print("👉 若瀏覽器未自動開啟，請手動前往: http://127.0.0.1:16888")
    print("="*50 + "\n")
    yield

app = FastAPI(lifespan=lifespan)

@app.post("/api/audit")
async def audit_endpoint(req: AuditRequest):
    try:
        result = await run_audit(req.student_id, req.password, req.is_eng, req.is_headless,
                                 cohort=req.cohort, refresh_rules=req.refresh_rules, athlete=req.athlete, dept=req.dept)
        if result is None:
            raise HTTPException(status_code=401, detail="登入失敗，請檢查學號與密碼")
        return result
    except HTTPException:
        raise
    except LoginError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except BrowserNotFound as e:
        raise HTTPException(status_code=412, detail=str(e))
    except NeedDept as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        import traceback
        traceback.print_exc()   # 完整錯誤印在黑色主控台視窗，方便回報
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {e}")

@app.get("/api/progress")
def progress_endpoint(since: int = 0):
    """檢核進行中的進度訊息（驗證碼辨識、重試等），網頁每秒輪詢一次。"""
    return {"messages": PROGRESS[since:], "next": len(PROGRESS)}

@app.get("/api/browser")
def browser_endpoint():
    """本機有沒有可用的 Chrome／Edge。"""
    return browser_finder.browser_status()

@app.post("/api/browser/install")
async def browser_install_endpoint():
    """使用者按下「安裝 Chrome」才會呼叫：用 winget 安裝，Windows 會跳出系統管理員確認。"""
    import asyncio
    ok, msg = await asyncio.to_thread(browser_finder.install_chrome)
    return {"ok": ok, "message": msg, **browser_finder.browser_status()}

@app.get("/api/cohorts")
def cohorts_endpoint(student_id: str = ""):
    """可選學年度（自動涵蓋到最新一屆）與依學號推算的預設值。"""
    grp = depts.group_choices(student_id)
    return {"years": rules_mod.available_years(),
            "guess": rules_mod.cohort_from_student_id(student_id),
            "depts": depts.all_depts(),
            "dept_guess": depts.dept_from_student_id(student_id),
            "dept_group": ({"name": grp[0], "codes": grp[1]} if grp else None)}

@app.get("/api/rules/{year}")
def rules_endpoint(year: int, refresh: bool = False, dept: Optional[str] = None):
    """查看某屆、某學系規則與來源；refresh=true 會重新連線抓取課程計畫表。"""
    rules, meta = rules_mod.resolve_rules(year, refresh=refresh, dept=dept)
    return {"rules": rules, "meta": meta}

@app.get("/api/demo")
def demo_endpoint(cohort: int = 112):
    """示範模式：用虛構學生資料（資管系課碼）跑完整分析，不需登入校務系統。"""
    return build_demo(cohort)

# 修正靜態檔案掛載路徑，指向 src/www
# 打包成單一 EXE 時，入口腳本的 __file__ 在解壓資料夾的最上層（沒有 src/），所以改用 sys._MEIPASS/src
if getattr(sys, "frozen", False):
    base_dir = os.path.join(sys._MEIPASS, "src")
else:
    base_dir = os.path.dirname(os.path.abspath(__file__))
static_dir = os.path.join(base_dir, "www")
app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")

if __name__ == "__main__":
    import traceback
    from src.core import runlog
    _log = runlog.setup_log()
    if _log:
        print(f"📝 [LOG] 日誌檔: {_log}")
    try:
        uvicorn.run(app, host="127.0.0.1", port=16888)
    except (Exception, SystemExit):
        traceback.print_exc()
        runlog.pause_if_frozen()
        raise
