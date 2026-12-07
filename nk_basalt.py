"""Basalt local OpenAI-compatible client for comic-maker assistant & QA."""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

BASALT_URL = os.environ.get("NK_BASALT", "http://127.0.0.1:8080").rstrip("/")
BASALT_MODEL = "qwen4-35b-a3b-uncensored"
BASALT_MODELS = frozenset({"qwen4-35b-a3b-uncensored", "qwen4-35b-a3b"})
BASALT_EXE = Path(r"C:\AI\basalt\bin\basalt.exe")
BASALT_CFG = Path(r"C:\AI\basalt\basalt_config.json")

EFFORTS = ("off", "low", "high", "xhigh")
DEFAULT_EFFORT = "high"
_EFFORT_FILE = Path(__file__).resolve().parent / "_assistant" / "reasoning_effort.json"
_MIN_TOKENS_FOR_EFFORT = {"off": 0, "low": 16384, "high": 24576, "xhigh": 32768}
_MIN_TIMEOUT_FOR_EFFORT = {"off": 240.0, "low": 360.0, "high": 480.0, "xhigh": 600.0}


def normalize_effort(value: str | None, fallback: str = DEFAULT_EFFORT) -> str:
    if value is None:
        return fallback
    s = str(value).strip().lower()
    if s in ("none", "off", "false", "0"):
        return "off"
    if s in ("low",):
        return "low"
    if s in ("medium", "med", "high"):
        return "high"
    if s in ("xhigh", "max", "maximum"):
        return "xhigh"
    raise ValueError("추론 강도는 off, low, high, xhigh 중 하나여야 합니다.")


def effort_path(kit: Path | str | None = None) -> Path:
    if kit is not None:
        return Path(kit) / "_assistant" / "reasoning_effort.json"
    return _EFFORT_FILE


def get_effort(qa_cfg: dict | None = None, kit: Path | str | None = None) -> str:
    if os.environ.get("NK_REASONING_EFFORT"):
        try:
            return normalize_effort(os.environ["NK_REASONING_EFFORT"])
        except ValueError:
            pass
    try:
        fp = effort_path(kit)
        if fp.is_file():
            data = json.loads(fp.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("effort"):
                return normalize_effort(data["effort"])
    except Exception:
        pass
    if qa_cfg and qa_cfg.get("reasoning_effort"):
        try:
            return normalize_effort(qa_cfg["reasoning_effort"])
        except ValueError:
            pass
    return DEFAULT_EFFORT


def set_effort(value: str, kit: Path | str | None = None) -> str:
    eff = normalize_effort(value)
    fp = effort_path(kit)
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(json.dumps({"effort": eff}, ensure_ascii=False, indent=2), encoding="utf-8")
    return eff


def _thinking_payload(effort: str) -> dict:
    if effort == "off":
        return {"enable_thinking": False, "reasoning_effort": "none"}
    return {"enable_thinking": True, "reasoning_effort": effort}


def is_basalt_model(model: str | None) -> bool:
    if not model:
        return False
    return str(model).split(":", 1)[0] in BASALT_MODELS


def base_url(qa_cfg: dict | None = None) -> str:
    if os.environ.get("NK_BASALT"):
        return os.environ["NK_BASALT"].rstrip("/")
    return str((qa_cfg or {}).get("basalt") or BASALT_URL).rstrip("/")


def is_alive(url: str = BASALT_URL) -> bool:
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/health", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def ensure(url: str = BASALT_URL, wait_s: float = 30.0) -> None:
    if is_alive(url):
        return
    if not (BASALT_EXE.is_file() and BASALT_CFG.is_file()):
        return
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(
        [str(BASALT_EXE), "serve", "--config", str(BASALT_CFG), "--lazy"],
        cwd=str(BASALT_CFG.parent),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
    )
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        if is_alive(url):
            return
        time.sleep(0.5)


def _image_data_url(b64: str) -> str:
    s = str(b64).strip()
    if s.startswith("data:image/"):
        return s
    mime = "image/jpeg" if s.startswith("/9j/") else "image/webp" if s.startswith("UklGR") else "image/png"
    return f"data:{mime};base64,{s}"


def convert_messages(messages: list[dict]) -> list[dict]:
    out: list[dict] = []
    for m in messages:
        imgs = m.get("images") or []
        content = m.get("content", "")
        if imgs:
            parts: list[dict] = []
            if content:
                parts.append({"type": "text", "text": str(content)})
            for img in imgs:
                parts.append({"type": "image_url", "image_url": {"url": _image_data_url(img)}})
            out.append({"role": m.get("role", "user"), "content": parts})
        else:
            out.append({"role": m.get("role", "user"), "content": str(content)})
    return out


def unload(url: str = BASALT_URL, model: str | None = None, wait_s: float = 30.0) -> None:
    u = url.rstrip("/")
    payload = {"model": model} if model else {}
    try:
        req = urllib.request.Request(
            u + "/v1/unload",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
    except Exception:
        return
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(u + "/v1/models", timeout=5) as r:
                items = json.loads(r.read().decode("utf-8")).get("data", [])
            busy = [
                x.get("id")
                for x in items
                if (x.get("status") or {}).get("value") in ("loaded", "loading")
                and (model is None or x.get("id") == model)
            ]
            if not busy:
                return
        except Exception:
            return
        time.sleep(0.4)


def _response_format(schema) -> dict | None:
    if isinstance(schema, dict):
        return {"type": "json_schema", "json_schema": {"name": "response", "schema": schema}}
    if schema == "json":
        return {"type": "json_object"}
    return None


def chat_json(
    url: str,
    model: str,
    messages: list[dict],
    schema=None,
    *,
    temperature: float = 0.3,
    max_tokens: int = 6500,
    timeout: float = 240.0,
    unload_after: bool = True,
    reasoning_effort: str | None = None,
    qa_cfg: dict | None = None,
    kit: Path | str | None = None,
    urlopen=None,
) -> dict:
    u = url.rstrip("/")
    if urlopen is None:
        ensure(u)
        urlopen = urllib.request.urlopen
    effort = normalize_effort(reasoning_effort) if reasoning_effort is not None else get_effort(qa_cfg, kit=kit)
    eff_max_tokens = max(int(max_tokens), _MIN_TOKENS_FOR_EFFORT.get(effort, 0))
    eff_timeout = max(float(timeout), _MIN_TIMEOUT_FOR_EFFORT.get(effort, 240.0))
    body: dict = {
        "model": model,
        "messages": convert_messages(messages),
        "stream": True,
        "temperature": float(temperature),
        "max_tokens": eff_max_tokens,
        **_thinking_payload(effort),
    }
    rf = _response_format(schema)
    if rf is not None:
        body["response_format"] = rf
    req = urllib.request.Request(
        u + "/v1/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    content = ""
    decoder = json.JSONDecoder()
    started = time.monotonic()
    try:
        with urlopen(req, timeout=eff_timeout) as r:
            for raw_line in r:
                if time.monotonic() - started > eff_timeout:
                    raise ValueError("답변 시간이 길어졌습니다. 요청을 더 작은 단계로 나누거나 추론 강도를 낮춰 주세요.")
                line = raw_line.decode("utf-8", "replace").strip() if isinstance(raw_line, (bytes, bytearray)) else str(raw_line).strip()
                if not line or line.startswith(":"):
                    continue
                if line.startswith("data:"):
                    line = line[5:].strip()
                if line == "[DONE]":
                    break
                item = json.loads(line)
                if item.get("error"):
                    err = item["error"]
                    raise ValueError(str(err.get("message") if isinstance(err, dict) else err))
                choices = item.get("choices") or []
                if choices:
                    delta = choices[0].get("delta") or choices[0].get("message") or {}
                    piece = delta.get("content") or ""
                    content += piece
                if len(content) > 150000:
                    raise ValueError("비서 응답이 너무 깁니다. 컷 수를 줄여 다시 요청해 주세요.")
                if content.strip():
                    try:
                        data, _ = decoder.raw_decode(content.lstrip())
                        if isinstance(data, dict) and "reply" in data:
                            return data
                    except json.JSONDecodeError:
                        pass
    finally:
        if unload_after:
            unload(u, model)
    if not content.strip():
        raise ValueError("비서 응답이 비어 있습니다. 다시 시도해 주세요.")
    return json.loads(content)


def chat_text(
    url: str,
    model: str,
    messages: list[dict],
    *,
    temperature: float = 0.4,
    max_tokens: int = 8192,
    schema=None,
    timeout: float = 600.0,
    unload_after: bool = False,
    reasoning_effort: str | None = None,
    qa_cfg: dict | None = None,
    kit: Path | str | None = None,
) -> tuple[str, dict]:
    u = url.rstrip("/")
    ensure(u)
    effort = normalize_effort(reasoning_effort) if reasoning_effort is not None else get_effort(qa_cfg, kit=kit)
    eff_max_tokens = max(int(max_tokens), _MIN_TOKENS_FOR_EFFORT.get(effort, 0))
    eff_timeout = max(float(timeout), _MIN_TIMEOUT_FOR_EFFORT.get(effort, 600.0))
    body: dict = {
        "model": model,
        "messages": convert_messages(messages),
        "stream": False,
        "temperature": float(temperature),
        "max_tokens": eff_max_tokens,
        **_thinking_payload(effort),
    }
    rf = _response_format(schema)
    if rf is not None:
        body["response_format"] = rf
    req = urllib.request.Request(
        u + "/v1/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=eff_timeout) as r:
            res = json.loads(r.read().decode("utf-8"))
    finally:
        if unload_after:
            unload(u, model)
    choices = res.get("choices") or []
    msg = (choices[0].get("message") or {}) if choices else {}
    text = msg.get("content") or msg.get("reasoning_content") or ""
    return text, res
