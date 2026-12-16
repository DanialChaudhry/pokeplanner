@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto setup
if not exist "frontend\dist\index.html" goto setup
echo Keep this window open. Press Ctrl+C to stop PokePlanner.
".venv\Scripts\python.exe" scripts\serve_local.py --demo
if errorlevel 1 pause
exit /b
:setup
echo First launch requires setup. Follow docs\quick-start.md, then reopen this file.
pause
exit /b 1
