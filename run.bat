@echo off
setlocal
cd /d "%~dp0"
echo Starting SchoolScraper...
rem Use the project venv (env) if present, otherwise the system python
if exist ".\env\Scripts\python.exe" (
    ".\env\Scripts\python.exe" src\server.py
) else (
    python src\server.py
)
pause
