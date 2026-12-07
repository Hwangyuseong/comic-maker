# -*- coding: utf-8 -*-
"""컷 옷(wear), 장소 실내/실외 부정어, 미성년 노출 막기, 같은 장면 되풀이 — 서버 없음"""
import copy
import os

import pytest
import yaml
from PIL import Image, ImageDraw

import nk_plan
import nk_studio_contract as contract
import nk_studio_series as series
import nk_studio_wear as S
import nk_webtoon as W

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIX = os.path.join(KIT, "tests", "fixtures", "selftest01", "plan.yaml")

TEEN = {"name": "t", "anima": "A cute teenage boy with short spiky brown hair. He has a sturdy build, wearing a bright yellow hoodie and denim shorts.",
        "tags_full": "1boy, teenage, yellow hoodie, brown hair", "tags_short": "1boy, teenage"}
ADULT = {"name": "a", "anima": "A woman in her thirties with long red hair and green eyes. She wears a navy office suit and black heels.",
         "tags_full": "1girl, red hair, navy suit", "tags_short": "1girl"}


# ---------------------------------------------------------------- location: inside / outside
@pytest.mark.parametrize("desc,neg", [
    ("A neighborhood bathhouse with steam rising, warm wooden floors, and a large sliding door.", nk_plan.LOC_NEG_PLAIN),  # 모름 -> 아무것도 막지 않음
    ("indoors, public bath, tiled walls, large bathtub, steam", nk_plan.LOC_NEG_INDOORS),
    ("A quiet reading room with tall shelves and a high ceiling", nk_plan.LOC_NEG_INDOORS),
    ("A wide grassy plain under a bright blue sky, distant mountains", nk_plan.LOC_NEG),
    ("park, grass, tree, blue sky, outdoors, day", nk_plan.LOC_NEG),
    ("A shop front seen from outside, with a view into the room through glass", nk_plan.LOC_NEG_PLAIN),   # 둘 다 -> 막지 않음
])
def test_location_side_from_sentence_or_tags(desc, neg):
    assert nk_plan._loc_neg(desc) == neg
    assert "indoors" not in neg or "in" != nk_plan._loc_side(desc)     # 실내 장소에 'indoors' 부정어가 붙지 않음


# ---------------------------------------------------------------- usual clothes out, cut clothes in
def test_split_outfit_keeps_the_look():
    look, outfit = S.split_outfit(TEEN["anima"])
    assert "hoodie" not in look and "spiky brown hair" in look and "sturdy build" in look
    assert "hoodie" in outfit
    look, outfit = S.split_outfit(ADULT["anima"])
    assert look == "A woman in her thirties with long red hair and green eyes." and "suit" in outfit
    assert S.split_outfit("A small white rabbit with long ears.") == ("A small white rabbit with long ears.", "")


def test_dressed_copy_replaces_clothes_and_leaves_the_file_alone():
    before = copy.deepcopy(ADULT)
    d = S.dressed(ADULT, "striped pajamas")
    assert "suit" not in d["anima"] and d["anima"].endswith("Wearing striped pajamas.")
    assert "navy suit" not in d["tags_full"] and "red hair" in d["tags_full"]
    assert d["_wear"] == "striped pajamas" and ADULT == before
    assert S.dressed(ADULT, "") is ADULT


def test_minor_detection():
    assert S.is_minor(TEEN)
    assert S.is_minor({"anima": "A 15-year-old girl with a ponytail."})
    assert not S.is_minor({"anima": "A 25-year-old man with short hair."})
    assert not S.is_minor(ADULT)


def test_strip_nudity_words():
    assert S.strip_nudity("1boy, completely nude, steam, naked, bathtub") == "1boy, steam, bathtub"


# ---------------------------------------------------------------- plan cut wear -> conti world.wear -> dressed people
def _plan():
    p = yaml.safe_load(open(FIX, encoding="utf-8"))
    info = {k: yaml.safe_load(open(os.path.join(os.environ["NK_CHARS"], v + ".yaml"), encoding="utf-8")) for k, v in p["cast"].items()}
    return p, info


def test_cut_wear_compiles_and_carries_on_at_the_same_place():
    p, info = _plan()
    cuts = p["pages"][0]["cuts"]
    cuts[1]["wear"] = "red swim trunks"          # 2번: 수영복
    cuts[2]["wear"] = ""                         # 3번: 같은 장소, 비워 둠 -> 이어 입음
    cuts[3]["wear"] = "usual"                    # 4번: 평소 옷으로
    conti, _ = nk_plan.compile_plan(p, info, KIT)
    wear = conti["world"]["wear"]
    assert {"tags": "red swim trunks", "desc": "red swim trunks", "cuts": "2", "replace": True} in wear
    assert {"tags": "red swim trunks", "desc": "red swim trunks", "cuts": "3", "replace": True} in wear
    assert not any(w["cuts"] == "4" for w in wear)


def test_cut_wear_per_person():
    p, info = _plan()
    p["pages"][0]["cuts"][3]["wear"] = {"hero": "striped pajamas"}
    conti, _ = nk_plan.compile_plan(p, info, KIT)
    assert {"who": "hero", "tags": "striped pajamas", "desc": "striped pajamas", "cuts": "4", "replace": True} in conti["world"]["wear"]


def _conti(wear, people=(("hero", TEEN), ("buddy", ADULT))):
    cast = dict(people)
    c = {"world": {"wear": wear, "locations": {}}, "cuts": [
        {"id": 1, "_char": cast["hero"], "_charkey": "hero"},
        {"id": 2, "_roles": [({"char": "hero"}, cast["hero"]), ({"char": "buddy"}, cast["buddy"])], "_char": cast["hero"]},
        {"id": 3, "_char": cast["buddy"], "_charkey": "buddy"}]}
    return c


def test_dress_cast_only_touches_cuts_with_wear():
    c = _conti([{"tags": "a white towel wrapped around the waist", "cuts": "1-2", "replace": True},
               {"who": "buddy", "tags": "a bathrobe", "cuts": "2", "replace": True}, {"tags": "green hat", "cuts": "3"}])
    S.dress_cast(c)
    one, two, three = c["cuts"]
    assert "hoodie" not in one["_char"]["anima"] and "towel" in one["_char"]["anima"]
    (_, h), (_, b) = two["_roles"]
    assert "towel" in h["anima"] and "towel" in b["anima"] and "bathrobe" in b["anima"]
    assert three["_char"] is ADULT                                        # 더하는 wear(모자)만 있는 컷은 평소 옷 그대로
    assert "hoodie" in TEEN["anima"]


def test_minor_guard_is_off_unless_the_work_turns_it_on():
    c = _conti([])
    c["world"]["wear"] = [{"tags": "nude, steam", "cuts": "1,3"}]
    t1, n1, _ = W._world_for(c, c["cuts"][0])                            # 기본: 작품 설정 없음 -> 그대로
    assert "nude" in t1 and S.MINOR_NEG not in n1
    c["minor_guard"] = True                                              # 작품 plan.yaml minor_guard: true
    t1, n1, _ = W._world_for(c, c["cuts"][0])
    assert "nude" not in t1 and "steam" in t1 and S.MINOR_NEG in n1
    t3, n3, _ = W._world_for(c, c["cuts"][2])                            # 어른 혼자 컷은 손대지 않음
    assert S.MINOR_NEG not in n3


def test_minor_guard_passes_from_plan_to_conti():
    p, info = _plan()
    assert "minor_guard" not in nk_plan.compile_plan(p, info, KIT)[0]
    p["minor_guard"] = True
    assert nk_plan.compile_plan(p, info, KIT)[0]["minor_guard"] is True


# ---------------------------------------------------------------- reference picture: head only when clothes change
def test_has_clothes_reads_the_fixed_look_not_accessories():
    assert S.has_clothes(ADULT) and S.has_clothes(TEEN)
    assert not S.has_clothes({"anima": "A slim teenage boy with a calm face and slightly long black hair.", "tags_full": "1boy, black hair"})
    # 장신구(모자·안경·스카프·탑햇)만으로는 옷이 아니다: 전신 기준 그림으로 쓸 수 없다
    assert not S.has_clothes({"anima": "A girl with silver hair.", "tags_full": "1girl, hair ribbon, red scarf, glasses, top hat"})
    assert S.has_clothes({"anima": "A boy with brown hair.", "tags_full": "1boy, school uniform"})
    assert S.has_clothes({"anima": "A boy with brown hair.", "tags_full": "1boy", "anima_back": "He wears a blue coat."})
    assert S.has_clothes({"anima": "A boy with brown hair.", "tags_full": "1boy", "compose_name": "boy in a blue coat"})


def test_only_people_get_the_head_only_reference_treatment():
    assert S.humanoid({"subject_type": "human"}) and S.humanoid({"subject_type": "anthro"})
    assert S.humanoid({"tags_full": "1boy, black hair"})                      # subject_type 없는 옛 사람 파일
    assert not S.humanoid({"subject_type": "creature", "tags_full": "1girl, deer"})
    assert not S.humanoid({"anima": "A giant quadrupedal deer with silver antlers.", "tags_full": "deer, quadruped, silver fur"})


def test_head_crop_stops_at_the_neck():
    im = Image.new("RGB", (400, 1000), "white")
    d = ImageDraw.Draw(im)
    d.ellipse((120, 20, 280, 220), fill=(90, 50, 20))      # 머리 (폭 160)
    d.rectangle((180, 220, 220, 260), fill=(230, 160, 110))  # 목 (폭 40)
    d.rectangle((80, 260, 320, 700), fill=(250, 220, 0))     # 노란 옷
    d.rectangle((140, 700, 260, 990), fill=(40, 80, 160))    # 바지
    h = S.head_crop(im)
    assert h.height < 300
    assert (250, 220, 0) not in [h.getpixel((x, h.height - 1)) for x in range(h.width)]   # 옷 색이 안 들어감


# ---------------------------------------------------------------- writer: repeated cut, repeated line
def test_repeated_cut_and_line_are_sent_back_once():
    earlier = [{"description": "도윤이 팔을 벌린 채 뜨거운 물속으로 퐁당 뛰어든다.", "lines": [{"kind": "thought", "text": "수영하기 전에 몸부터 녹여야지."}]}]
    batch = [{"description": "도윤이 팔을 벌린 채 뜨거운 물속으로 퐁당 뛰어든다!", "who": ["doyun"], "shot": "full", "scene": "a b c d e f g h",
              "lines": [{"kind": "speech", "text": "수영하기 전에 몸부터 녹여야지!"}]},
             {"description": "하준이 수건을 접어 머리에 얹는다.", "who": ["hajun"], "shot": "face", "scene": "a b c d e f g h",
              "lines": [{"kind": "speech", "text": "좋다."}]}]
    assert contract.repeated_cuts(batch, earlier) == [0]
    msg = series.weak(batch, {"수영하기 전에 몸부터 녹여야지."}, earlier)
    assert "똑같은 장면" in msg and "이미 쓴 대사" in msg


def test_native_cut_schema_has_wear():
    assert "wear" in contract.NATIVE_CUT["properties"] and "wear" in contract.NATIVE_CUT["required"]
    contract.validate_plan({"locations": {}, "pages": [{"cuts": [{"action": "sitting", "scene": "He sits in the bath.", "wear": "a white towel"}]}]}, "lineart")
    with pytest.raises(ValueError):
        contract.validate_plan({"locations": {}, "pages": [{"cuts": [{"action": "sitting", "scene": "He sits.", "wear": "수건"}]}]}, "lineart")


# ---------------------------------------------------------------- project switch (series.yaml minor_guard) wins over the plan
def _project(tmp_path, value):
    ep = tmp_path / "episodes" / "work_x"
    ep.mkdir(parents=True)
    (ep / "assistant-settings.yaml").write_text("series: sr_1234abcd\nepisode_no: 1\n", encoding="utf-8")
    sr = tmp_path / "series" / "sr_1234abcd"
    sr.mkdir(parents=True)
    doc = {"title": "t", "episodes": []}
    if value is not None:
        doc["minor_guard"] = value
    (sr / "series.yaml").write_text(yaml.safe_dump(doc), encoding="utf-8")
    return str(tmp_path), str(ep)


@pytest.mark.parametrize("value", [True, False, None])
def test_project_guard_reads_the_project_switch(tmp_path, value):
    kit, ep = _project(tmp_path, value)
    assert S.project_guard(kit, ep) is value


def test_project_guard_without_project(tmp_path):
    ep = tmp_path / "episodes" / "solo"
    ep.mkdir(parents=True)
    assert S.project_guard(str(tmp_path), str(ep)) is None
    (ep / "assistant-settings.yaml").write_text("series: ../../etc\n", encoding="utf-8")
    assert S.project_guard(str(tmp_path), str(ep)) is None


def test_wear_neg_and_wording_survive_compile():
    p, info = _plan()
    cuts = p["pages"][0]["cuts"]
    cuts[1]["wear"] = "towel around waist, topless male"
    cuts[1]["wear_neg"] = "naked towel"
    conti, _ = nk_plan.compile_plan(p, info, KIT)
    e2 = next(w for w in conti["world"]["wear"] if w["cuts"] == "2")
    e3 = next(w for w in conti["world"]["wear"] if w["cuts"] == "3")          # 같은 장소 다음 컷: 옷과 부정어를 이어 받음
    assert e2["neg"] == "naked towel" and e3["neg"] == "naked towel" and e3["desc"] == "towel around waist, topless male"


def test_topless_male_is_not_nudity():
    assert S.strip_nudity("towel around waist, topless male, topless") == "towel around waist, topless male"


# ---------------------------------------------------------------- asks_nude: a cut that itself asks for nudity
def test_asks_nude_from_the_cut_words():
    assert S.asks_nude({"scene": "solo, completely nude, steam, bathtub"})
    assert S.asks_nude({"scene": "sitting", "anima_act": "He sits naked and pours water over his head."})
    assert S.asks_nude({"scene": "x", "_roles": [({"char": "a", "pos": "naked, standing"}, {})]})       # 한 사람의 자리 말
    assert S.asks_nude({"scene": "solo", "_char": {"anima": "A boy, completely nude, with short hair."}})   # 고정 외형이 맨몸
    assert not S.asks_nude({"scene": "solo, sitting on stool, pouring water", "anima_act": "He sits on a stool.",
                            "_char": {"anima": "A boy wearing a hoodie.", "tags_full": "1boy, hoodie"}})
    assert not S.asks_nude({}) and not S.asks_nude(None)


def test_undressed_copy_takes_the_usual_clothes_out():
    before = copy.deepcopy(TEEN)
    d = S.undressed(TEEN)
    assert "hoodie" not in d["anima"] and "teenage boy" in d["anima"] and d.get("_nude")
    assert "hoodie" not in d["tags_full"] and "1boy" in d["tags_full"]
    assert TEEN == before                                        # 원본 캐릭터 파일은 그대로
    assert not S.has_clothes(d)


def test_dress_cast_undresses_a_nude_cut_and_lets_named_clothes_win():
    c = _conti([])
    c["cuts"][0]["scene"] = "solo, completely nude, steam"
    S.dress_cast(c)
    assert c["cuts"][0]["_char"].get("_nude") and "hoodie" not in c["cuts"][0]["_char"]["anima"]
    assert "hoodie" in TEEN["anima"]
    # 알몸 요청 컷에 그 컷의 옷(wear)이 있으면 옷이 이긴다 (수건 등)
    c2 = _conti([{"tags": "a white towel wrapped around the waist", "cuts": "1", "replace": True}])
    c2["cuts"][0]["scene"] = "solo, completely nude, towel"
    S.dress_cast(c2)
    assert "towel" in c2["cuts"][0]["_char"]["anima"] and not c2["cuts"][0]["_char"].get("_nude")
    # 노출 낱말이 없는 컷은 전처럼 손대지 않는다
    c3 = _conti([])
    S.dress_cast(c3)
    assert c3["cuts"][0]["_char"] is TEEN


def test_minor_guard_yields_to_an_explicit_nude_cut():
    c = _conti([])
    c["world"]["wear"] = [{"tags": "nude, steam", "cuts": "1"}]     # replace 없는 것: 컷 옷 교체는 아님
    c["minor_guard"] = True
    t1, n1, _ = W._world_for(c, c["cuts"][0])
    assert "nude" not in t1 and "steam" in t1 and S.MINOR_NEG in n1      # 컷에 노출 낱말 없음: 전처럼 차단
    c["cuts"][0]["scene"] = "solo, completely nude, steam"
    t1, n1, _ = W._world_for(c, c["cuts"][0])
    assert "nude" in t1 and S.MINOR_NEG not in n1                       # 컷이 스스로 알몸을 요구: 통과


def test_missing_limbs_are_left_out_of_the_doll():
    import sys
    sys.path.insert(0, os.path.join(KIT, "tools"))
    from pose3d import render as R
    d = type("D", (), {})()
    d.hidden = {"l_leg", "r_shin", "l_farm"}
    names = ["torso", "thigh_l", "shin_l", "foot_l", "kneecap_l", "thigh_r", "shin_r", "foot_r", "kneecap_r", "uarm_l", "farm_l", "hand_l", "uarm_r"]
    kept = [p[1] for p in R._visible(d, [("cap", n) for n in names])]
    assert kept == ["torso", "thigh_r", "kneecap_r", "uarm_l", "uarm_r"]


def test_d7_keeps_every_tag_and_long_descriptions():
    db = {"castle": 5000, "ruins": 5000, "sunset": 5000, "purple_sky": 900, "smile": 90000, "snowball": 800}
    text, changed = nk_plan._fix_tags(db, "snow-covered ruined castle ruins at sunset with purple sky, gentle smile", W)
    parts = [x.strip() for x in text.split(",")]
    assert parts[0] == "snow-covered ruined castle ruins at sunset with purple sky"      # 긴 설명은 그대로 남김
    assert {"castle", "ruins", "sunset", "purple sky", "smile"} <= set(parts)            # 태그는 하나만이 아니라 모두
    assert "gentle smile" not in parts                                                   # 짧은 말은 태그로만
    assert nk_plan._fix_tags({}, "anything", W) == ("anything", [])
