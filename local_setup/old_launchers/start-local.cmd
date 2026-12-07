@echo off
setlocal
cd /d "%~dp0"
set "NK_PYTHON=%~dp0.venv\Scripts\python.exe"
set "PYTHONUTF8=1"
if not exist "%NK_PYTHON%" (
  echo Missing .venv. Run: python -m venv .venv
  echo Then: .venv\Scripts\python.exe -m pip install -r requirements.txt
  pause
  exit /b 1
)
"%NK_PYTHON%" -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8765/',timeout=2); assert b'window.NKK' in r.read()" >nul 2>&1
if not errorlevel 1 (
  start "" "http://127.0.0.1:8765/"
  exit /b 0
)
call "%~dp0nk.bat" ep web
pause
endlocal
