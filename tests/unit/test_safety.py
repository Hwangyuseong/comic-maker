# -*- coding: utf-8 -*-
"""등급별 필터 테스트: safe 일 때만 전연령 필터 적용, 그 외(free/explicit 등)는 단어 차단 없이 그대로 통과"""
import argparse
import nk


def test_safe_text_respects_rating():
    assert nk.safe_text("masterpiece, nsfw, 1boy, nude, smile", rating="safe") == "masterpiece, 1boy, smile"
    assert "naked" not in nk.safe_text("A naked cat boy sits on a bench.", rating="safe").lower()
    assert nk.safe_text("1girl, park, sunny", rating="safe") == "1girl, park, sunny"
    assert nk.safe_text("masterpiece, nsfw, 1girl, smile", rating="explicit") == "masterpiece, nsfw, 1girl, smile"
    assert nk.safe_text("1girl, n, s, f, w, nsfw, explicit, smile", rating="free") == "1girl, n, s, f, w, nsfw, explicit, smile"


def test_safe_graph_pos_and_neg():
    g = {"5": {"class_type": "CLIPTextEncode", "inputs": {"text": "best quality, explicit, cat boy, gore"}},
         "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "worst quality"}},
         "7": {"class_type": "TextEncodeQwenImageEditPlus", "inputs": {"prompt": "Make him topless"}},
         "3": {"class_type": "KSampler", "inputs": {"positive": ["5", 0], "negative": ["6", 0]}}}
    nk.safe_graph(g, rating="safe")
    pos, neg = g["5"]["inputs"]["text"], g["6"]["inputs"]["text"]
    assert "explicit" not in pos and "gore" not in pos and "cat boy" in pos
    assert neg.startswith(nk.SAFE_NEG) and "worst quality" in neg
    assert "topless" not in g["7"]["inputs"]["prompt"].lower()

    g2 = {"5": {"class_type": "CLIPTextEncode", "inputs": {"text": "best quality, explicit, cat boy, gore, n, s, f, w"}},
          "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "worst quality"}},
          "3": {"class_type": "KSampler", "inputs": {"positive": ["5", 0], "negative": ["6", 0]}}}
    nk.safe_graph(g2, rating="explicit")
    pos2, neg2 = g2["5"]["inputs"]["text"], g2["6"]["inputs"]["text"]
    assert pos2 == "best quality, explicit, cat boy, gore, n, s, f, w"
    assert neg2 == "worst quality"


def test_queue_always_runs_the_guard(monkeypatch):
    sent = {}
    c = nk.Comfy.__new__(nk.Comfy)
    c.client_id = "t"
    monkeypatch.setattr(c, "_resolve_files", lambda g: None, raising=False)
    monkeypatch.setattr(c, "_post", lambda path, data: (sent.__setitem__("g", data["prompt"]) or {"prompt_id": "x"}), raising=False)
    g = {"5": {"class_type": "CLIPTextEncode", "inputs": {"text": "nsfw, cat, n, s, f, w"}}}
    c.queue(g, raw=True)
    assert sent["g"]["5"]["inputs"]["text"] == "nsfw, cat, n, s, f, w"
    with nk.with_rating("safe"):
        g_safe = {"5": {"class_type": "CLIPTextEncode", "inputs": {"text": "nsfw, cat"}}}
        c.queue(g_safe, raw=True)
    assert sent["g"]["5"]["inputs"]["text"] == "cat"


def test_prompt_respects_rating_setting():
    s = {"quality": "off", "rating": "explicit", "negative": "lowres"}
    pos, neg = nk.compose_prompt(s, None, "park")
    assert "explicit" in pos and "safe" not in pos and "nsfw" not in neg

    s_safe = {"quality": "off", "rating": "safe", "negative": "lowres"}
    pos_s, neg_s = nk.compose_prompt(s_safe, None, "park")
    assert "safe" in pos_s and "nsfw" in neg_s and "explicit" in neg_s

    s_free = {"quality": "off", "rating": "free", "negative": "lowres"}
    pos_f, neg_f = nk.compose_prompt(s_free, None, "park")
    assert pos_f == "park" and neg_f == "lowres"


def test_rating_option_supports_all_ratings():
    import nk as m
    ap = argparse.ArgumentParser()
    m.add_common(ap)
    act = next(a for a in ap._actions if "--rating" in a.option_strings)
    assert list(act.choices) == list(nk.VALID_RATINGS)
