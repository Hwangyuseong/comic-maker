@echo off
chcp 65001 >nul
setlocal
REM 만화 작업실 한 번에 켜기: 그림 엔진(ComfyUI) -> 검수 AI(Ollama) 확인 -> 작업실(브라우저)
cd /d "%~dp0"
set "NK_PYTHON=%~dp0.venv\Scripts\python.exe"
set "PYTHONUTF8=1"
if not exist "%NK_PYTHON%" (
  echo [!] .venv 가 없습니다. 먼저 설치하세요:
  echo     python -m venv .venv
  echo     .venv\Scripts\python.exe -m pip install -r requirements.txt
  pause
  exit /b 1
)

REM ---- 1. 그림 엔진 (다른 앱이 이미 켠 엔진이 있으면 그대로 씀)
"%NK_PYTHON%" nk_launch.py comfy
if errorlevel 2 goto comfy_wrong
if not errorlevel 1 goto comfy_ok
echo [1/3] 그림 엔진(ComfyUI)을 켭니다. 새 창이 최소화되어 열립니다 (그 창을 닫으면 엔진이 꺼집니다).
start "ComfyUI - comic" /min cmd /c "cd /d C:\AI\ComfyUI && C:\AI\ComfyUI\venv_h3\Scripts\python.exe -X utf8 main.py --listen 127.0.0.1 --port 8188 --output-directory C:\AI\output --extra-model-paths-config C:\AI\ComfyUI\extra_model_paths.yaml --disable-auto-launch --offline --disable-all-custom-nodes --whitelist-custom-nodes ComfyUI-Impact-Pack ComfyUI-Anima-Ref-Adapter ComfyUI-Anima-CharRef-LLLite --fast-disk"
echo       준비될 때까지 기다리는 중 (최대 3분)...
"%NK_PYTHON%" nk_launch.py wait-comfy 180
if errorlevel 2 goto comfy_wrong
if errorlevel 1 (
  echo [!] 그림 엔진이 3분 안에 준비되지 않았습니다. 최소화된 'ComfyUI - comic' 창의 오류를 확인하세요.
  echo     작업실은 켜 둡니다 ^(그림 그리기만 안 됨^).
  goto ollama
)
:comfy_ok
echo [1/3] 그림 엔진 준비됨
goto ollama
:comfy_wrong
echo [!] 켜져 있는 그림 엔진에 만화용 기능이 빠져 있습니다 ^(다른 앱이 켠 엔진^).
echo     그 앱을 정상 종료한 뒤 이 파일을 다시 실행하세요. 작업실은 켜 둡니다.

REM ---- 2. 검수 AI (꺼져 있으면 알림만)
:ollama
"%NK_PYTHON%" nk_launch.py ollama
if errorlevel 1 (
  echo [2/3] 검수 AI^(Ollama^)가 꺼져 있습니다. 비서·자동 검수·로컬 AI를 쓰려면 Ollama 앱을 켜 주세요.
) else (
  echo [2/3] 검수 AI 준비됨
)

REM ---- 3. 작업실 (이미 켜져 있으면 브라우저만)
"%NK_PYTHON%" nk_launch.py web
if not errorlevel 1 (
  echo [3/3] 작업실이 이미 켜져 있습니다. 브라우저를 엽니다.
  start "" "http://127.0.0.1:8765/"
  timeout /t 3 >/dev/null 2>&1
  exit /b 0
)
echo [3/3] 작업실을 켭니다. 이 창을 닫으면 작업실이 꺼집니다.
call "%~dp0nk.bat" ep web
pause
endlocal
