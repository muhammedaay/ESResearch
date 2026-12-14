@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0.." || exit /b 1
if exist .venv (echo Use a fresh extraction. & exit /b 1)
set UV_NO_CONFIG=1
set UV_PYTHON_DOWNLOADS=never
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
uv venv --offline --python 3.13.5 .venv || exit /b 1
".venv\Scripts\python.exe" prototype\setup.py %*
exit /b %errorlevel%
