@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0.." || exit /b 1
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
".venv\Scripts\python.exe" prototype\verify.py
exit /b %errorlevel%
