@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo Starting SchoolScraper...

rem 1) 優先使用專案內的虛擬環境 env；沒有就自動建立 .venv 並安裝所需套件（第一次需要網路，約數分鐘）
set "PY=.\env\Scripts\python.exe"
if not exist "%PY%" set "PY=.\.venv\Scripts\python.exe"
if not exist "%PY%" (
    where python >nul 2>nul
    if errorlevel 1 (
        echo [錯誤] 找不到 Python。請安裝 Python 3.10 到 3.12，或改用發行版的 SchoolScraper.exe。
        pause
        exit /b 1
    )
    echo 第一次執行：建立虛擬環境並安裝套件，請稍候...
    python -m venv .venv
    if errorlevel 1 goto :fail
    ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
    ".\.venv\Scripts\python.exe" -m pip install -r requirements-run.txt
    if errorlevel 1 goto :fail
    set "PY=.\.venv\Scripts\python.exe"
)

"%PY%" src\server.py
pause
exit /b 0

:fail
echo [錯誤] 套件安裝失敗。若你的 Python 是 3.13 以上，請改裝 Python 3.11 或 3.12，或直接使用發行版的 SchoolScraper.exe。
rmdir /s /q .venv 2>nul
pause
exit /b 1
