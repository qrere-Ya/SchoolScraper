import os
import webbrowser
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn
from contextlib import asynccontextmanager
from src.core.scraper import run_audit

class AuditRequest(BaseModel):
    student_id: str
    password: str
    is_eng: bool
    is_headless: bool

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
        result = await run_audit(req.student_id, req.password, req.is_eng, req.is_headless)
        if result is None:
            raise HTTPException(status_code=401, detail="登入失敗，請檢查學號與密碼")
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# 修正靜態檔案掛載路徑，指向 src/www
base_dir = os.path.dirname(os.path.abspath(__file__))
static_dir = os.path.join(base_dir, "www")
app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=16888)
