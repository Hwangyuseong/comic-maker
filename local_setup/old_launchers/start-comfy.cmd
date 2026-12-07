@echo off
setlocal
cd /d "C:\AI\ComfyUI"
"C:\AI\ComfyUI\venv_h3\Scripts\python.exe" -X utf8 main.py --listen 127.0.0.1 --port 8188 --output-directory "C:\AI\output" --extra-model-paths-config "C:\AI\ComfyUI\extra_model_paths.yaml" --disable-auto-launch --offline --disable-all-custom-nodes --whitelist-custom-nodes ComfyUI-Impact-Pack ComfyUI-Anima-Ref-Adapter ComfyUI-Anima-CharRef-LLLite --fast-disk
pause
endlocal
