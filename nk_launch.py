"""만화작업실.cmd 가 쓰는 확인 도구 (그림 엔진·검수 AI·작업실이 켜져 있는지).

  python nk_launch.py comfy        -> 0 만화용 엔진 준비됨 / 2 켜져 있지만 만화용 노드가 빠짐(다른 앱이 켠 엔진) / 1 꺼짐
  python nk_launch.py wait-comfy N -> N초까지 기다리며 위와 같은 값
  python nk_launch.py ollama       -> 0 켜짐 / 1 꺼짐
  python nk_launch.py web          -> 0 작업실이 켜져 있음 / 1 꺼짐
"""
import json, sys, time, urllib.request

COMFY = "http://127.0.0.1:8188"
NEED = ("AnimaLLLiteApply", "SAM3_Detect", "RegionalSampler")     # nk_assistant.preflight 와 같은 기준


def _get(url, timeout=2):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def comfy():
    try:
        nodes = json.loads(_get(COMFY + "/object_info", timeout=5))
    except Exception:
        return 1
    return 0 if all(x in nodes for x in NEED) else 2


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "comfy":
        return comfy()
    if cmd == "wait-comfy":
        end = time.time() + int(argv[2] if len(argv) > 2 else 180)
        while True:
            r = comfy()
            if r != 1 or time.time() > end:
                return r
            time.sleep(3)
    if cmd == "ollama":
        try:
            _get("http://127.0.0.1:11434/api/tags"); return 0
        except Exception:
            return 1
    if cmd == "web":
        try:
            return 0 if b"window.NKK" in _get("http://127.0.0.1:8765/") else 1
        except Exception:
            return 1
    print(__doc__)
    return 9


if __name__ == "__main__":
    sys.exit(main(sys.argv))
