"""연재 도우미: 설정집 -> 인물 -> 줄거리 승인 -> 글콘티(원래 검사) -> 그리기 -> 요약, 로컬 AI 선택."""
import time
from pathlib import Path
import yaml, pytest
from test_studio_execution import native
import nk_series as S

CHAR_YAML = """```yaml
# 파일 이름: characters/kael.yaml
name: kael
name_ko: "카엘"
personality: "과묵한 기사"
tags_short: "1boy, blonde hair, armor"
tags_full: "1boy, blonde hair, armor, blue cape"
anima: "An adult knight with short blonde hair and silver armor."
story:
  role: "주인공 기사"
  speech: "짧고 단호함"
  speech_examples: ["뒤로 빠져.", "끝내자."]
  relationships: {selin: "등을 맡기는 동료"}
  goal: "용 토벌"
  weakness: "동료를 잃는 것"
  start: "토벌대의 마지막 생존자"
```
저장 안내: 메모장에 ..."""

PLAN = """```yaml
title: "붉은 용"
pages_wanted: 1
cast: {kael: kael}
main: kael
locations:
  cave: "cave, lava, rock, embers, indoors"
pages:
  - note: "기"
    cuts:
      - who: [kael]
        shot: knee
        angle: low
        loc: cave
        action: "standing, serious"
        lines:
          - {who: kael, text: "끝내자."}
```"""


@pytest.fixture
def s(native, monkeypatch):
    a, _ = native
    kit = Path(a.kit)
    for f in S.FILES.values():
        (kit / f).write_text("# 규칙 " + f, encoding="utf-8")
    monkeypatch.setattr(S, "refresh_aifile", lambda a: None)
    monkeypatch.setattr(S, "_unload", lambda url: None)
    sid = S.new(a, {"title": "용의 대륙"})["id"]
    return a, sid


def test_new_series_and_listing(s):
    a, sid = s
    assert S.listing(a)["series"] == [{"id": sid, "title": "용의 대륙", "episodes": 0}]
    st = S.state(a, {"id": sid})
    assert st["mode"] == "external" and st["bible"] == "" and st["episodes"] == []
    with pytest.raises(ValueError):
        S.state(a, {"id": "../x"})


def test_bible_request_save_and_revise(s):
    a, sid = s
    with pytest.raises(ValueError, match="아이디어"):
        S.build(a, {"id": sid, "step": "bible"})
    r = S.build(a, {"id": sid, "step": "bible", "idea": "용이 사는 대륙의 토벌대"})
    assert r["attach"] == [] and "용이 사는 대륙" in r["text"] and "## 주요 장소" in r["text"]
    S.save(a, {"id": sid, "step": "bible", "text": "```markdown\n# 용의 대륙\n## 세계관\n화산 대륙\n```"})
    assert S.state(a, {"id": sid})["bible"].startswith("# 용의 대륙")
    r = S.build(a, {"id": sid, "step": "bible", "revise": "마법을 4원소로"})
    assert "마법을 4원소로" in r["text"] and "화산 대륙" in r["text"]


def test_character_save_validates_and_protects_other_files(s):
    a, sid = s
    r = S.build(a, {"id": sid, "step": "character", "brief": "카엘, 금발 기사"})
    assert r["attach"][0]["name"] == "AI_캐릭터_만들기.md" and "story:" in r["text"] and "speech_examples" in r["text"]
    assert S.save(a, {"id": sid, "step": "character", "text": CHAR_YAML})["name"] == "kael"
    info = yaml.safe_load((Path(a.kit) / "characters" / "kael.yaml").read_text(encoding="utf-8"))
    assert info["trigger"] == "kael" and info["story"]["goal"] == "용 토벌"
    with pytest.raises(ValueError, match="덮어쓰"):
        S.save(a, {"id": sid, "step": "character", "text": CHAR_YAML})
    S.save(a, {"id": sid, "step": "character", "text": CHAR_YAML, "overwrite": True})
    other = S.new(a, {"title": "다른 연재"})["id"]
    with pytest.raises(ValueError, match="이미 있습니다"):
        S.save(a, {"id": other, "step": "character", "text": CHAR_YAML})
    with pytest.raises(ValueError, match="빠진 칸"):
        S.save(a, {"id": sid, "step": "character", "text": "name: bad_one\nname_ko: x"})
    with pytest.raises(ValueError, match="name"):
        S.save(a, {"id": sid, "step": "character", "text": "name: ../evil\nname_ko: x\ntags_short: a\nanima: b"})
    S.add_character(a, {"id": other, "name": "kael"})
    assert [c["name"] for c in S.state(a, {"id": other})["characters"]] == ["kael"]


def _ready(a, sid):
    S.save(a, {"id": sid, "step": "bible", "text": "# 용의 대륙\n화산 대륙"})
    S.save(a, {"id": sid, "step": "character", "text": CHAR_YAML})
    return S.add_episode(a, {"id": sid})


def test_plot_request_has_series_context_and_needs_approval(s):
    a, sid = s
    ep = _ready(a, sid)
    assert ep == {"ok": True, "no": 1, "ep": sid + "_ep01"}
    r = S.build(a, {"id": sid, "step": "plot", "no": 1, "idea": "둥지에 들어간다", "pages": 2, "mood": "진지"})
    t = r["text"]
    assert r["attach"][0]["name"] == "AI_글콘티_만들기.md" and "줄거리 먼저" in t and "- 쪽수: 2쪽" in t
    assert "화산 대륙" in t and "카엘(kael)" in t and "뒤로 빠져." in t and "selin: 등을 맡기는 동료" in t
    with pytest.raises(ValueError, match="줄거리 답"):
        S.save(a, {"id": sid, "step": "plot", "no": 1, "text": PLAN})
    S.save(a, {"id": sid, "step": "plot", "no": 1, "text": "제목: 붉은 용\n1쪽: 둥지\n반전: 살아 돌아옴"})
    with pytest.raises(ValueError, match="승인"):
        S.build(a, {"id": sid, "step": "conti", "no": 1})
    S.approve(a, {"id": sid, "no": 1})
    t = S.build(a, {"id": sid, "step": "conti", "no": 1})["text"]
    assert "YAML만" in t and "반전: 살아 돌아옴" in t and "둥지에 들어간다" in t
    r = S.build(a, {"id": sid, "step": "plot", "no": 1, "revise": "반전을 바꿔"})
    assert "반전을 바꿔" in r["text"] and "1쪽: 둥지" in r["text"]


def test_conti_uses_original_check_and_strip_format(s, monkeypatch):
    a, sid = s
    _ready(a, sid)
    S.save(a, {"id": sid, "step": "plot", "no": 1, "text": "줄거리"}); S.approve(a, {"id": sid, "no": 1})
    seen = []
    a.app.check_plan = lambda b: seen.append(b) or {"passed": False, "can_make": True, "error": "", "fix_prompt": "고칠 점:\n- 태그", "notes": [], "title": "붉은 용", "pages": 1, "cuts": 1}
    S.set_format(a, {"id": sid, "no": 1, "format": "strip"})
    r = S.save(a, {"id": sid, "step": "conti", "no": 1, "text": PLAN})
    assert seen[0]["ep"] == sid + "_ep01" and "```yaml\nformat: strip\ntitle:" in seen[0]["text"]
    assert r["can_make"] and S.build(a, {"id": sid, "step": "conti", "no": 1, "fix": True})["text"].startswith("고칠 점")
    ep = S.state(a, {"id": sid})["episodes"][0]
    assert ep["check"]["fix_prompt"] and ep["format"] == "strip"
    assert not (Path(a.kit) / S.DWPOSE).exists() and "DWPose" in r["notes"][0]


def test_make_queues_original_auto_job_only_when_ready(s):
    a, sid = s
    _ready(a, sid)
    with pytest.raises(ValueError, match="검사"):
        S.make(a, {"id": sid, "no": 1})
    d, ser = S._load(a.kit, sid)
    ser["episodes"][0]["check"] = {"can_make": True}; S._save(d, ser)
    with pytest.raises(ValueError, match="DWPose"):
        S.make(a, {"id": sid, "no": 1})
    p = Path(a.kit) / S.DWPOSE; p.parent.mkdir(parents=True); p.write_bytes(b"x")
    a.app.make_job = lambda b: (["ep", "auto", b["ep"]], b["ep"] + " 만들기", "0")
    r = S.make(a, {"id": sid, "no": 1})
    assert a.app.jobs[-1][0] == ["ep", "auto", sid + "_ep01"] and "연재 도우미" in a.app.jobs[-1][1] and r["job"]


def test_summary_goes_into_next_episode_request(s):
    a, sid = s
    _ready(a, sid)
    with pytest.raises(ValueError, match="계획표"):
        S.build(a, {"id": sid, "step": "summary", "no": 1})
    folder = Path(a.app.ep_dir(sid + "_ep01", "0")); folder.mkdir(parents=True)
    (folder / "plan.yaml").write_text(PLAN, encoding="utf-8")
    assert "끝내자." in S.build(a, {"id": sid, "step": "summary", "no": 1})["text"]
    S.save(a, {"id": sid, "step": "summary", "no": 1, "text": "## 줄거리\n카엘이 용을 쓰러뜨림"})
    S.add_episode(a, {"id": sid})
    t = S.build(a, {"id": sid, "step": "plot", "no": 2, "idea": "귀환"})["text"]
    assert "### 1화" in t and "카엘이 용을 쓰러뜨림" in t
    t1 = S.build(a, {"id": sid, "step": "plot", "no": 1, "idea": "다시"})["text"]
    assert "카엘이 용을 쓰러뜨림" not in t1          # 지난 화만 (이번 화 자신은 빼고)


def test_local_mode_writes_draft_with_attachment_as_system(s, monkeypatch):
    a, sid = s
    S.set_mode(a, {"id": sid, "mode": "local"})
    calls = []
    import nk_plan
    monkeypatch.setattr(nk_plan, "_ollama_chat", lambda url, model, messages, ctx, temp: calls.append((model, messages, ctx)) or ("# 설정집 초안", {}))
    S.local(a, {"id": sid, "step": "bible", "idea": "용"})
    for _ in range(300):
        if not S._running.get(sid):
            break
        time.sleep(.01)
    st = S.state(a, {"id": sid})
    assert st["mode"] == "local" and st["drafts"]["bible"] == "# 설정집 초안" and not st["running"]
    assert calls[0][0] == S.LOCAL_MODEL and calls[0][1][-1]["role"] == "user"
    _ready(a, sid)
    S.local(a, {"id": sid, "step": "plot", "no": 1, "idea": "둥지"})
    for _ in range(300):
        if not S._running.get(sid):
            break
        time.sleep(.01)
    msgs = calls[-1][1]
    assert msgs[0]["role"] == "system" and "AI_글콘티_만들기.md" in msgs[0]["content"] and calls[-1][2] == 32768


def test_local_error_is_shown_and_next_run_allowed(s, monkeypatch):
    a, sid = s
    import nk_plan
    def boom(*x):
        raise OSError("ollama down")
    monkeypatch.setattr(nk_plan, "_ollama_chat", boom)
    S.local(a, {"id": sid, "step": "bible", "idea": "용"})
    for _ in range(300):
        if (S._running.get(sid) or {}).get("error"):
            break
        time.sleep(.01)
    assert "ollama down" in S.state(a, {"id": sid})["running"]["error"]
    monkeypatch.setattr(nk_plan, "_ollama_chat", lambda *x: ("ok", {}))
    S.local(a, {"id": sid, "step": "bible", "idea": "용"})


def test_plan_strip_format_compiles_to_flat_cuts(tmp_path, monkeypatch):
    import nk, nk_plan
    kit = tmp_path
    (kit / "characters").mkdir()
    (kit / "characters" / "kael.yaml").write_text(yaml.safe_dump({"name": "kael", "name_ko": "카엘", "tags_short": "1boy, blonde hair", "anima": "A knight."}), encoding="utf-8")
    ep = kit / "episodes" / "t1"; ep.mkdir(parents=True)
    (ep / "plan.yaml").write_text(PLAN.replace("```yaml\n", "```yaml\nformat: strip\n"), encoding="utf-8")
    monkeypatch.setattr("nk_webtoon.check", lambda *x, **k: None)
    monkeypatch.delenv("NK_CHARS", raising=False)
    nk_plan.run_compile(nk, str(kit), nk_plan.argparse_ns(ep="t1", dry=False, plan="plan.yaml"))
    c = yaml.safe_load((ep / "conti.yaml").read_text(encoding="utf-8"))
    assert c["format"] == "strip" and "pages" not in c and len(c["cuts"]) == 1
    assert "rect" not in c["cuts"][0] and c["cuts"][0]["size"]
