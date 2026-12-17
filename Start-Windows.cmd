@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv || goto fail
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements.txt || goto fail
"%PY%" windows_start.py || goto fail
exit /b 0
:fail
echo Startup failed. Check the messages above. Python 3.12 with the Python launcher is required.
pause
exit /b 1
