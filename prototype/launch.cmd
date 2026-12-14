@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0.." || exit /b 1
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
if not exist ".venv\Scripts\python.exe" (echo Run prototype\setup.cmd first. & exit /b 1)
".venv\Scripts\python.exe" prototype\desktop.py %*
exit /b %errorlevel%
