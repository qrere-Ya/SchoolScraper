@echo off
setlocal
cd /d "%~dp0"
echo Starting SchoolScraper...
".\env\Scripts\python.exe" src\server.py
pause