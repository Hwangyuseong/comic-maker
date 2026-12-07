"""연재 도우미: 원래 방식(외부 AI 글콘티 붙여 넣기)을 단계별로 돕는다.

단계: 작품 설정집 -> 인물 설정 -> (회차마다) 줄거리 먼저 -> 글콘티 -> 그리기 -> 회차 요약.
창작은 외부 AI(채팅·코딩 에이전트)가 맡는다. 이 모듈은 요청 글을 만들고, 붙여 넣은 답을 확인해 저장하고,
글콘티는 원래 검사(nk ep paste)와 원래 그리기(nk ep auto)로 넘긴다.
'로컬 AI로 직접' 을 켜면 같은 요청 글과 첨부 파일 내용을 이 PC의 로컬 모델에 보내 답 초안을 만든다.

저장: series/<연재 id>/series.yaml (연재 정보·인물·회차), bible.md (설정집), drafts/ (로컬 AI 초안)
"""
import re, threading, time
from pathlib import Path
import yaml

SID_RE = re.compile(r"^sr_[0-9a-f]{8}$")
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,30}$")
STEPS = ("bible", "character", "plot", "conti", "summary")
FILES = {"char": "AI_캐릭터_만들기.md", "conti": "AI_글콘티_만들기.md"}
LOCAL_MODEL = "qwen4-35b-a3b-uncensored"
CTX = {"bible": 16384, "character": 16384, "plot": 32768, "conti": 32768, "summary": 24576}
DWPOSE = Path("models") / "dwpose" / "dw-ll_ucoco_384.onnx"

_running = {}          # sid -> {"step","no","started"}
_lock = threading.RLock()


# ------------------------------------------------------------------ 저장
def _root(kit):
    return Path(kit) / "series"


def _dir(kit, sid):
    if not SID_RE.match(str(sid or "")):
        raise ValueError("연재를 다시 선택해 주세요.")
    d = _root(kit) / sid
    if not (d / "series.yaml").is_file():
        raise ValueError("없는 연재입니다.")
    return d


def _load(kit, sid):
    d = _dir(kit, sid)
    s = yaml.safe_load((d / "series.yaml").read_text(encoding="utf-8")) or {}
    s.setdefault("characters", []); s.setdefault("episodes", []); s.setdefault("mode", "external")
    return d, s


def _save(d, s):
    tmp = d / "series.yaml.tmp"
    tmp.write_text(yaml.safe_dump(s, allow_unicode=True, sort_keys=False), encoding="utf-8")
    tmp.replace(d / "series.yaml")


def _text(path):
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _short(v, n):
    return str(v or "").strip()[:n]


def _episode(s, no):
    try:
        no = int(no)
    except (TypeError, ValueError):
        raise ValueError("회차를 골라 주세요.")
    for e in s["episodes"]:
        if int(e["no"]) == no:
            return e
    raise ValueError("%d화가 없습니다. '새 화'를 먼저 만들어 주세요." % no)


def _char_file(kit, name):
    return Path(kit) / "characters" / (name + ".yaml")


def _char_info(kit, name):
    p = _char_file(kit, name)
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.is_file() else None


# ------------------------------------------------------------------ 목록·상태
def listing(a):
    out = []
    root = _root(a.kit)
    if root.is_dir():
        for d in sorted(root.iterdir()):
            if SID_RE.match(d.name) and (d / "series.yaml").is_file():
                s = yaml.safe_load((d / "series.yaml").read_text(encoding="utf-8")) or {}
                out.append({"id": d.name, "title": s.get("title", d.name), "episodes": len(s.get("episodes") or [])})
    return {"series": out}


def new(a, b):
    import uuid
    title = _short(b.get("title"), 80)
    if not title:
        raise ValueError("연재 제목을 적어 주세요.")
    sid = "sr_" + uuid.uuid4().hex[:8]
    d = _root(a.kit) / sid
    d.mkdir(parents=True)
    _save(d, {"title": title, "created": time.strftime("%Y-%m-%d %H:%M"), "mode": "external", "characters": [], "episodes": []})
    return {"ok": True, "id": sid}


def _ep_status(app, ep):
    """회차 그림 상태: 계획표·검사·그린 컷·완성 파일"""
    d = Path(app.ep_dir(ep, "0"))
    out = {"plan": (d / "plan.yaml").is_file(), "drawn": len(list((d / "cuts").glob("cut*.png"))) if (d / "cuts").is_dir() else 0,
           "done": (d / "out").is_dir() and any((d / "out").glob("*.png"))}
    if (d / "conti.yaml").is_file():
        try:
            c = yaml.safe_load((d / "conti.yaml").read_text(encoding="utf-8")) or {}
            out["cuts"] = len(c.get("cuts") or []) or sum(len(p.get("cuts") or []) for p in c.get("pages") or [])
            out["format"] = c.get("format")
        except Exception:
            pass
    return out


def state(a, q):
    d, s = _load(a.kit, q.get("id"))
    sid = d.name
    chars = []
    for name in s["characters"]:
        info = _char_info(a.kit, name)
        chars.append({"name": name, "name_ko": (info or {}).get("name_ko") or name, "exists": info is not None,
                      "story": (info or {}).get("story") or {}})
    eps = []
    for e in s["episodes"]:
        x = dict(e)
        x["status"] = _ep_status(a.app, e["ep"])
        eps.append(x)
    drafts = {}
    dd = d / "drafts"
    if dd.is_dir():
        for f in dd.glob("*.md"):
            drafts[f.stem] = f.read_text(encoding="utf-8")
    with _lock:
        run = dict(_running.get(sid) or {})
    others = [n for n in _all_characters(a.kit) if n not in s["characters"]]
    return {"id": sid, "title": s.get("title"), "mode": s.get("mode", "external"), "bible": _text(d / "bible.md"),
            "characters": chars, "episodes": eps, "drafts": drafts, "running": run, "other_characters": others,
            "models_ok": (Path(a.kit) / DWPOSE).is_file(), "kit": str(a.kit)}


def _all_characters(kit):
    p = Path(kit) / "characters"
    return sorted(f.stem for f in p.glob("*.yaml") if not f.name.startswith("_")) if p.is_dir() else []


def set_mode(a, b):
    d, s = _load(a.kit, b.get("id"))
    s["mode"] = "local" if b.get("mode") == "local" else "external"
    _save(d, s)
    return {"ok": True, "mode": s["mode"]}


def add_episode(a, b):
    d, s = _load(a.kit, b.get("id"))
    no = max([int(e["no"]) for e in s["episodes"]] or [0]) + 1
    ep = "%s_ep%02d" % (d.name, no)
    s["episodes"].append({"no": no, "ep": ep, "format": "page", "plot": "", "plot_ok": False, "check": None, "summary": "", "request": {}})
    _save(d, s)
    return {"ok": True, "no": no, "ep": ep}


def add_character(a, b):
    """이미 있는 캐릭터 파일을 이 연재에 넣기 (다른 작품에서 만든 캐릭터 재사용)"""
    d, s = _load(a.kit, b.get("id"))
    name = str(b.get("name") or "")
    if name not in _all_characters(a.kit):
        raise ValueError("없는 캐릭터 파일입니다.")
    if name not in s["characters"]:
        s["characters"].append(name); _save(d, s)
    return {"ok": True}


def remove_character(a, b):
    """연재 목록에서만 뺌 (캐릭터 파일은 그대로)"""
    d, s = _load(a.kit, b.get("id"))
    s["characters"] = [n for n in s["characters"] if n != b.get("name")]
    _save(d, s)
    return {"ok": True}


def approve(a, b):
    d, s = _load(a.kit, b.get("id"))
    e = _episode(s, b.get("no"))
    if not e.get("plot"):
        raise ValueError("저장한 줄거리가 없습니다.")
    e["plot_ok"] = bool(b.get("ok", True)); _save(d, s)
    return {"ok": True}


def set_format(a, b):
    d, s = _load(a.kit, b.get("id"))
    e = _episode(s, b.get("no"))
    e["format"] = "strip" if b.get("format") == "strip" else "page"
    _save(d, s)
    return {"ok": True}


# ------------------------------------------------------------------ 요청 글
def _context(a, s, d, upto=None):
    """연재 정보 묶음: 설정집 + 인물 설정 + 지난 화 요약 (매 요청에 넣어 앞뒤가 맞게)"""
    parts = []
    bible = _text(d / "bible.md").strip()
    if bible:
        parts.append("## 작품 설정집\n" + bible)
    rows = []
    for name in s["characters"]:
        info = _char_info(a.kit, name) or {}
        st = info.get("story") or {}
        row = "- %s (짧은 이름 `%s`)" % (info.get("name_ko") or name, name)
        if info.get("personality"):
            row += " — 성격·말투: " + str(info["personality"])
        for k, label in (("role", "역할"), ("speech", "말투"), ("goal", "목표"), ("weakness", "약점"), ("start", "현재 상태")):
            if st.get(k):
                row += "\n  - %s: %s" % (label, st[k])
        if st.get("speech_examples"):
            row += "\n  - 대사 예시: " + " / ".join(str(x) for x in st["speech_examples"][:4])
        if isinstance(st.get("relationships"), dict) and st["relationships"]:
            row += "\n  - 관계: " + "; ".join("%s: %s" % (k, v) for k, v in st["relationships"].items())
        rows.append(row)
    if rows:
        parts.append("## 인물 설정 (대사는 이 말투대로)\n" + "\n".join(rows))
    past = [e for e in s["episodes"] if e.get("summary") and (upto is None or int(e["no"]) < int(upto))]
    if past:
        parts.append("## 지난 화 요약 (이어지게 쓸 것, 설정과 충돌 금지)\n" + "\n\n".join("### %d화\n%s" % (int(e["no"]), e["summary"].strip()) for e in past[-3:]))
    return "\n\n".join(parts)


def _cast_line(a, s, names):
    out = []
    for n in names or s["characters"]:
        info = _char_info(a.kit, n) or {}
        out.append("%s(%s)" % (info.get("name_ko") or n, n))
    return ", ".join(out)


def _req_lines(a, s, e, r):
    L = ["- 등장: " + _cast_line(a, s, r.get("cast")),
         "- 쪽수: %d쪽" % int(r.get("pages") or 3),
         "- 그림체(작가): " + _short(r.get("artist"), 80),
         "- 내용: %d화. %s" % (int(e["no"]), _short(r.get("idea"), 3000))]
    for k, label in (("mood", "분위기"), ("scene", "꼭 넣을 장면"), ("tags", "꼭 넣을 태그"), ("ending", "끝 반전·마무리")):
        if _short(r.get(k), 500):
            L.append("- %s: %s" % (label, _short(r.get(k), 500)))
    return L


def build(a, b):
    """단계별 요청 글 -> {attach:[{name,path}], text}"""
    step = b.get("step")
    if step not in STEPS:
        raise ValueError("모르는 단계입니다.")
    d, s = _load(a.kit, b.get("id"))
    kit = Path(a.kit)
    if step == "bible":
        cur = _text(d / "bible.md").strip()
        fix = _short(b.get("revise"), 3000)
        if cur and fix:
            text = ("아래 연재 만화 '작품 설정집'을 이렇게 고쳐서, 같은 형식의 전체 설정집을 다시 써 줘.\n고칠 점: %s\n\n[지금 설정집]\n%s\n\n"
                    "마크다운만 출력한다." % (fix, cur))
        else:
            idea = _short(b.get("idea"), 4000)
            if not idea:
                raise ValueError("작품 아이디어(장르·세계관·분위기)를 적어 주세요.")
            text = ("너는 연재 만화의 기획 작가다. 아래 아이디어로 연재 만화 '%s'의 작품 설정집을 한국어 마크다운으로 써 줘.\n"
                    "되묻지 말고, 빈 부분은 아이디어에 어울리게 정한다.\n\n"
                    "형식 (제목을 그대로):\n"
                    "# 작품 제목\n"
                    "## 장르·분위기·독자\n"
                    "## 세계관 (시대, 장소, 사회, 규칙 5~10줄)\n"
                    "## 주요 장소 (장소마다 한국어 설명 한 줄 + 배경 그림용 영어 묘사 한 줄: 바닥, 하늘이나 벽, 주변 사물, 빛·시간대 — 6단어 이상)\n"
                    "## 핵심 갈등과 큰 줄거리 (연재 전체 방향, 1부 목표)\n"
                    "## 등장인물 구상 (이름, 역할, 한 줄 소개 — 외모는 다음 단계에서 정함)\n"
                    "## 지킬 규칙 (설정 충돌 방지 체크리스트 5줄)\n\n"
                    "[아이디어]\n%s\n\n마크다운만 출력한다." % (s.get("title"), idea))
        return {"attach": [], "text": text}
    if step == "character":
        brief = _short(b.get("brief"), 3000)
        if not brief:
            raise ValueError("만들 인물을 설명해 주세요 (이름, 역할, 생김새 아이디어).")
        ctx = _context(a, s, d)
        text = ("첨부한 파일의 규칙대로 캐릭터 파일(YAML)을 만들어 줘. 되묻지 말고, 아래 연재 설정에 어울리게 정해서 바로 YAML을 줘.\n"
                "name 은 영어 소문자·숫자·밑줄만, 이미 있는 이름(%s)과 겹치지 않게.\n\n[만들 인물]\n%s\n\n"
                "YAML 맨 끝에 아래 칸을 더 쓴다 (값은 한국어, 이야기·대사 작가가 읽음):\n"
                "story:\n"
                "  role: \"이야기 속 역할 한 줄\"\n"
                "  speech: \"말투 설명 한 줄\"\n"
                "  speech_examples: [\"대사 예시 1\", \"대사 예시 2\", \"대사 예시 3\"]\n"
                "  relationships: {다른 인물 이름: \"관계 한 줄\"}\n"
                "  goal: \"목표\"\n"
                "  weakness: \"약점·두려움\"\n"
                "  start: \"1화 시점의 상태\"\n\n"
                "%s\n\nYAML 코드 블록 하나만 출력한다 (저장 안내는 쓰지 않는다)."
                % (", ".join(_all_characters(a.kit)) or "없음", brief, ("[연재 설정]\n" + ctx) if ctx else ""))
        return {"attach": [{"name": FILES["char"], "path": str(kit / FILES["char"])}], "text": text}
    e = _episode(s, b.get("no"))
    if step == "plot":
        r = dict(e.get("request") or {})
        for k in ("idea", "pages", "mood", "scene", "tags", "ending", "artist", "cast"):
            if k in b:
                r[k] = b[k]
        if not _short(r.get("idea"), 10):
            raise ValueError("이번 화 내용을 적어 주세요.")
        if not s["characters"]:
            raise ValueError("인물을 먼저 만들어 주세요.")
        e["request"] = r; _save(d, s)
        fix = _short(b.get("revise"), 3000)
        if fix and e.get("plot"):
            text = "줄거리를 이렇게 고쳐 줘: %s\n\n[지금 줄거리]\n%s\n\n고친 줄거리만 같은 형식으로 (YAML 없이)." % (fix, e["plot"].strip())
        else:
            text = "\n".join(["첨부한 파일의 규칙대로 만화 계획표를 써 줘."] + _req_lines(a, s, e, r) +
                             ["", "줄거리 먼저: 이번에는 줄거리만 보여 줘. 내가 좋다고 하면 그때 계획표(YAML)를 써 줘."])
            ctx = _context(a, s, d, upto=e["no"])
            if ctx:
                text += "\n\n[연재 정보 — 이야기·대사·장소를 이 설정에 맞게]\n" + ctx
        return {"attach": [{"name": FILES["conti"], "path": str(kit / FILES["conti"])}], "text": text}
    if step == "conti":
        if not e.get("plot") or not e.get("plot_ok"):
            raise ValueError("줄거리를 먼저 저장하고 승인해 주세요.")
        r = e.get("request") or {}
        chk = e.get("check") or {}
        if b.get("fix") and chk.get("fix_prompt"):
            return {"attach": [], "text": chk["fix_prompt"]}
        text = "\n".join(["좋아. 아래 줄거리대로 첨부한 파일의 규칙에 맞춰 계획표(YAML)를 써 줘. 줄거리 단계는 끝났으니 이번 답은 YAML만."] +
                         _req_lines(a, s, e, r) + ["", "[승인한 줄거리]", e["plot"].strip()])
        ctx = _context(a, s, d, upto=e["no"])
        if ctx:
            text += "\n\n[연재 정보 — 이야기·대사·장소를 이 설정에 맞게]\n" + ctx
        return {"attach": [{"name": FILES["conti"], "path": str(kit / FILES["conti"])}], "text": text}
    # summary
    plan = Path(a.app.ep_dir(e["ep"], "0")) / "plan.yaml"
    if not plan.is_file():
        raise ValueError("이 화의 계획표가 아직 없습니다.")
    text = ("아래는 연재 만화 '%s' %d화의 줄거리와 계획표다. 다음 화를 쓸 작가가 참고하도록 한국어 마크다운으로 요약해 줘.\n"
            "## 줄거리 (5줄 이내)\n## 인물 변화 (인물마다 한 줄)\n## 남은 떡밥·약속\n## 다음 화로 이어질 장면 (한 줄)\n\n"
            "[줄거리]\n%s\n\n[계획표]\n%s\n\n마크다운만 출력한다."
            % (s.get("title"), int(e["no"]), (e.get("plot") or "").strip(), _text(plan)[:30000]))
    return {"attach": [], "text": text}


# ------------------------------------------------------------------ 답 저장
def _strip_fence(t):
    t = str(t or "").strip()
    m = re.match(r"^```[a-zA-Z]*\s*\n(.*?)\n```\s*$", t, re.S)
    return m.group(1).strip() if m else t


def save(a, b):
    step = b.get("step")
    text = str(b.get("text") or "")
    if not text.strip():
        raise ValueError("붙여 넣은 답이 없습니다.")
    if len(text) > 200000:
        raise ValueError("답이 너무 깁니다.")
    d, s = _load(a.kit, b.get("id"))
    if step == "bible":
        (d / "bible.md").write_text(_strip_fence(text) + "\n", encoding="utf-8")
        _clear_draft(d, step)
        return {"ok": True}
    if step == "character":
        name = save_character(a, s, text, overwrite=bool(b.get("overwrite")))
        if name not in s["characters"]:
            s["characters"].append(name)
        _save(d, s); _clear_draft(d, step)
        return {"ok": True, "name": name}
    e = _episode(s, b.get("no"))
    if step == "plot":
        if re.search(r"^\s*pages\s*:", text, re.M):
            raise ValueError("계획표(YAML)가 아니라 줄거리 답을 붙여 넣어 주세요. 계획표는 '글콘티' 단계에 넣습니다.")
        e["plot"] = _strip_fence(text); e["plot_ok"] = False
        _save(d, s); _clear_draft(d, "plot_%d" % e["no"])
        return {"ok": True}
    if step == "conti":
        res = check_conti(a, s, e, text)
        _save(d, s); _clear_draft(d, "conti_%d" % e["no"])
        return res
    if step == "summary":
        e["summary"] = _strip_fence(text); _save(d, s); _clear_draft(d, "summary_%d" % e["no"])
        return {"ok": True}
    raise ValueError("모르는 단계입니다.")


def save_character(a, s, text, overwrite=False):
    import nk_plan
    try:
        info, _ = nk_plan._extract_yaml(text)
    except Exception as ex:
        raise ValueError("답에서 YAML을 못 읽었습니다: %s" % ex)
    if not isinstance(info, dict):
        raise ValueError("답에서 캐릭터 YAML을 찾지 못했습니다.")
    name = str(info.get("name") or "")
    if not NAME_RE.match(name):
        raise ValueError("name 은 영어 소문자로 시작하는 소문자·숫자·밑줄 2~31자여야 합니다: %r" % name)
    miss = [k for k in ("name_ko", "tags_short", "anima") if not str(info.get(k) or "").strip()]
    if miss:
        raise ValueError("캐릭터 파일에 빠진 칸: " + ", ".join(miss))
    info["trigger"] = info.get("trigger") or name
    p = _char_file(a.kit, name)
    if p.exists() and name not in s["characters"]:
        raise ValueError("'%s' 캐릭터 파일이 이미 있습니다 (다른 작품용). name 을 바꿔 달라고 하거나, 목록에서 '기존 캐릭터 넣기'로 쓰세요." % name)
    if p.exists() and not overwrite:
        raise ValueError("'%s' 은 이 연재에 이미 있습니다. 덮어쓰려면 '덮어쓰기'를 켜고 저장하세요." % name)
    p.parent.mkdir(parents=True, exist_ok=True)
    head = "# 연재 도우미로 만든 캐릭터 (%s · %s)\n" % (s.get("title"), time.strftime("%Y-%m-%d %H:%M"))
    p.write_text(head + yaml.safe_dump(info, allow_unicode=True, sort_keys=False), encoding="utf-8")
    refresh_aifile(a)
    return name


def refresh_aifile(a):
    """새 캐릭터가 글콘티용 첨부 파일 목록에 들어가게 (원래 '글콘티용 첨부 파일 만들기'와 같은 내용)"""
    import nk_easy
    text = nk_easy.build_aifile(a.app.nk, str(a.kit))
    (Path(a.kit) / nk_easy.AI_FILE).write_text(text, encoding="utf-8")


def check_conti(a, s, e, text):
    """원래 '글콘티 검사하기'와 같은 검사 (nk ep paste). 세로 웹툰이면 계획표에 format: strip 을 넣는다."""
    if e.get("format") == "strip":
        text = _with_format(text, "strip")
    res = a.app.check_plan({"root": "0", "ep": e["ep"], "text": text})
    if not (Path(a.kit) / DWPOSE).is_file():
        res.setdefault("notes", []).insert(0, "DWPose 모델(models/dwpose/dw-ll_ucoco_384.onnx)이 없어 자세 잡는 컷에서 그리기가 멈춥니다. 안내서의 필수 모델을 먼저 받아 주세요.")
    e["check"] = {k: res.get(k) for k in ("passed", "can_make", "error", "fix_prompt", "notes", "title", "pages", "cuts", "est_s")}
    e["check"]["at"] = time.strftime("%Y-%m-%d %H:%M")
    return dict(res, ok=True)


def _with_format(text, fmt):
    """YAML 답의 맨 위에 format 줄을 넣음 (코드 블록이 있으면 그 안에)"""
    m = re.search(r"```(?:yaml|yml)?\s*\n", text)
    pos = m.end() if m else 0
    body = text[pos:]
    body = re.sub(r"^format\s*:.*\n", "", body, flags=re.M)
    return text[:pos] + "format: %s\n" % fmt + body


def make(a, b):
    d, s = _load(a.kit, b.get("id"))
    e = _episode(s, b.get("no"))
    chk = e.get("check") or {}
    if not chk.get("can_make"):
        raise ValueError("글콘티 검사를 먼저 통과(또는 '그대로 만들기' 가능) 상태로 만들어 주세요.")
    if not (Path(a.kit) / DWPOSE).is_file():
        raise ValueError("DWPose 모델이 없어 그리기가 중간에 멈춥니다. 안내서의 필수 모델을 먼저 받아 주세요.")
    if _ep_status(a.app, e["ep"])["drawn"]:
        raise ValueError("이미 그린 컷이 있습니다. 이어 그리기는 작업실 화면의 '이어서 만들기'를 쓰세요.")
    args, note, rid = a.app.make_job({"kind": "auto", "ep": e["ep"], "root": "0"})
    name = a.app.add_job(args, "[연재 도우미] " + note, rid)
    e["job"] = name; _save(d, s)
    return {"ok": True, "job": name}


# ------------------------------------------------------------------ 로컬 AI로 직접
def _draft_key(step, no):
    return step if step in ("bible", "character") else "%s_%d" % (step, int(no))


def _clear_draft(d, key):
    (d / "drafts" / (key + ".md")).unlink(missing_ok=True)


def local(a, b):
    step = b.get("step")
    d, s = _load(a.kit, b.get("id"))
    sid = d.name
    no = b.get("no")
    key = _draft_key(step, no)
    if step == "conti" and b.get("fix"):
        # 고칠 점은 앞 답을 본 상태에서 고쳐야 함: 첫 요청 + 앞 답(계획표) + 고칠 점
        e = _episode(s, no)
        fixp = (e.get("check") or {}).get("fix_prompt")
        prev = _text(Path(a.app.ep_dir(e["ep"], "0")) / "plan.yaml")
        if not fixp or not prev:
            raise ValueError("고칠 점이 없습니다.")
        req = build(a, dict(b, fix=False))
        convo = [{"role": "user", "content": req["text"]}, {"role": "assistant", "content": prev}, {"role": "user", "content": fixp}]
    else:
        req = build(a, b)
        convo = [{"role": "user", "content": req["text"]}]
    system = "\n\n".join(Path(x["path"]).read_text(encoding="utf-8") for x in req["attach"])
    with _lock:
        cur = _running.get(sid)
        if cur and not cur.get("error"):
            raise ValueError("로컬 AI가 이미 쓰는 중입니다.")
        _running[sid] = {"step": step, "no": no, "started": time.time()}
    threading.Thread(target=_local_worker, args=(a, d, sid, step, key, system, convo), daemon=True).start()
    return {"ok": True}


def _unload(url):
    import json, urllib.request
    import nk_basalt
    if nk_basalt.is_basalt_model(LOCAL_MODEL):
        nk_basalt.unload(nk_basalt.base_url(), LOCAL_MODEL)
        return
    try:
        req = urllib.request.Request(url.rstrip("/") + "/api/generate", data=json.dumps({"model": LOCAL_MODEL, "keep_alive": 0}).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=30).read()
    except Exception:
        pass


def _local_worker(a, d, sid, step, key, system, convo):
    import nk_plan
    try:
        messages = ([{"role": "system", "content": system}] if system else []) + convo
        url = a.app.nk.load_presets().get("qa", {}).get("ollama", "http://127.0.0.1:11434")
        with a.app.gpu:
            a.check_gpu_queue()
            try:
                out, _ = nk_plan._ollama_chat(url, LOCAL_MODEL, messages, CTX.get(step, 16384), 0.4)
            finally:
                _unload(url)       # 그림 엔진과 그래픽카드를 같이 쓰므로 바로 내림 (원래 함수는 2분 동안 올려 둠)
        out = re.sub(r"^\s*<think>.*?</think>\s*", "", out or "", flags=re.S).strip()
        if not out:
            raise ValueError("로컬 AI 답이 비었습니다.")
        (d / "drafts").mkdir(exist_ok=True)
        (d / "drafts" / (key + ".md")).write_text(out, encoding="utf-8")
        with _lock:
            _running.pop(sid, None)
    except Exception as ex:
        with _lock:     # 오류는 다음 실행 전까지 패널에 보여 줌
            _running[sid] = {"step": step, "error": str(ex)[:600], "started": 0}
