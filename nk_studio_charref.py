"""Character reference images: make candidates, lock one per character, and reference it in every cut it appears in.

The locked image id is stored in the character file (assistant_ref), so any work that casts the character reuses it.
assistant_ref: 'none' records the user's choice to draw that character from text only.
"""
import hashlib, re, time
from pathlib import Path
import yaml

N_CANDIDATES = 3
SIZE = (832, 1216)
SHEET = "full body, standing, front view, looking at viewer, simple background, white background"
NONE = "none"
STRENGTH = {"assistant_ref_strength": 1.0, "assistant_ref_guidance": 4.5}


def _key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
        raise ValueError("인물을 다시 선택해 주세요.")
    return value


def _conti(folder):
    p = Path(folder) / "conti.yaml"
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}


def char_path(kit, name):
    return Path(kit) / "characters" / (_key(name) + ".yaml")


def cand_dir(folder, key):
    return Path(folder) / ".assistant" / "charsheet" / _key(key)


def cast(studio, rid, ep):
    """Characters of a work with their reference state, for the panel."""
    if not ep:
        return []
    folder = Path(studio.app.ep_dir(ep, rid)); out = []
    for key, name in (_conti(folder).get("chars") or {}).items():
        try:
            p = char_path(studio.a.kit, str(name))
        except ValueError:
            continue
        if not p.exists():
            continue
        ch = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        ref = ch.get("assistant_ref")
        d = cand_dir(folder, key)
        cands = sorted(x.name for x in d.glob("cand_*.png")) if d.is_dir() else []
        out.append({"key": key, "name": name, "name_ko": ch.get("name_ko") or key, "subject_type": ch.get("subject_type"),
                    "ref": ref if ref and ref != NONE else None, "skip": ref == NONE, "candidates": cands})
    return out


def missing(studio, rid, ep, cuts=None):
    """Korean names of characters in the given cuts (all when None) with no locked image and no 'text only' choice."""
    folder = Path(studio.app.ep_dir(ep, rid)); conti = _conti(folder)
    keys = None
    if cuts is not None:
        flat = conti.get("cuts") or [c for pg in conti.get("pages") or [] for c in pg.get("cuts") or []]
        keys = set()
        for c in flat:
            if int(c.get("id", 0)) in cuts:
                keys.update(x.get("char") for x in c.get("cast") or [])
                if c.get("char") and c.get("char") != "none":
                    keys.add(c["char"])
                if not c.get("cast") and not c.get("char") and conti.get("char"):
                    keys.add(conti["char"])
    return [x["name_ko"] for x in cast(studio, rid, ep) if not x["ref"] and not x["skip"] and (keys is None or x["key"] in keys)]


def _write_char(studio, rid, ep, key, value):
    from nk_studio_tasks import write_owned
    folder = Path(studio.app.ep_dir(ep, rid)); name = (_conti(folder).get("chars") or {}).get(_key(key))
    if not name:
        raise ValueError("이 작품의 인물이 아닙니다.")
    p = char_path(studio.a.kit, str(name)); ch = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if value is None:
        ch.pop("assistant_ref", None)
    else:
        ch["assistant_ref"] = value
    _, _, fp = studio.target({"root": rid, "ep": ep}); d = studio.read(fp)
    write_owned(studio, d, p, yaml.safe_dump(ch, allow_unicode=True, sort_keys=False))
    if value and value != NONE and value not in d.setdefault("uploads", []):
        d["uploads"].append(value)          # so deleting the work also considers the image
    from nk_assistant import atomic
    atomic(fp, d)


def action(studio, b):
    """lock (candidate file or attachment id) / unlock / skip / generate / first_cut"""
    rid, ep, _ = studio.target(b)
    if not ep:
        raise ValueError("작품을 먼저 선택해 주세요.")
    act = b.get("action"); key = b.get("key")
    with studio.a.lock:
        busy = [t for t in studio.state(b)["tasks"] if t["status"] in ("queued", "running", "submitting", "paused")]
        if act in ("generate", "first_cut") and busy:
            raise ValueError("진행·대기 중인 작업이 끝난 뒤 다시 눌러 주세요.")
        if act == "lock":
            if b.get("candidate"):
                f = cand_dir(studio.app.ep_dir(ep, rid), key) / Path(str(b["candidate"])).name
                if not re.fullmatch(r"cand_\d+\.png", f.name) or not f.is_file():
                    raise ValueError("후보 그림을 다시 선택해 주세요.")
                image = studio.a.images.put(f.read_bytes(), "인물 기준 그림")
            else:
                studio.a.images.read(b.get("image", ""))
                image = {"id": b["image"]}
            _write_char(studio, rid, ep, key, image["id"])
            return {"ok": True, "ref": image["id"]}
        if act == "unlock":
            _write_char(studio, rid, ep, key, None); return {"ok": True}
        if act == "skip":
            _write_char(studio, rid, ep, key, NONE); return {"ok": True}
        if act == "generate":
            keys = [_key(key)] if key else [x["key"] for x in cast(studio, rid, ep)]
            if not keys:
                raise ValueError("이 작품에 등록된 인물이 없습니다.")
            return queue_sheets(studio, rid, ep, keys)
        if act == "first_cut":
            todo = missing(studio, rid, ep, [1])
            if todo:
                raise ValueError("기준 그림을 고정하지 않은 인물: " + ", ".join(todo))
            from nk_studio_tasks import record_task
            _, _, fp = studio.target({"root": rid, "ep": ep}); d = studio.read(fp)
            if any(c["id"] == 1 and c.get("img") for c in studio.snapshot(rid, ep)["cuts"]):
                raise ValueError("1번 컷은 이미 있습니다. 다음 컷은 비서에게 요청해 주세요.")
            task = record_task(studio, rid, ep, d, {"kind": "create"}, ["ep", "studio-job", ep], "첫 컷 생성", [1])
            return {"ok": True, "job": task["job"]}
    raise ValueError("지원하지 않는 인물 작업입니다.")


def queue_sheets(studio, rid, ep, keys):
    from nk_studio_tasks import record_task
    _, _, fp = studio.target({"root": rid, "ep": ep}); d = studio.read(fp)
    names = {x["key"]: x["name_ko"] for x in cast(studio, rid, ep)}
    note = "인물 기준 그림 후보 (" + ", ".join(names.get(k, k) for k in keys) + ")"
    task = record_task(studio, rid, ep, d, {"kind": "charsheet"}, ["ep", "studio-charsheet", ep], note, [], extra={"chars": keys})
    return {"ok": True, "job": task["job"]}


def generate(nk, kit, ep, folder, keys):
    """Draw N_CANDIDATES full-body sheets per character with the work's own style tags (no image reference)."""
    import nk_webtoon as W, nk_animatest, nk_animacut as A
    cfg = nk.load_presets(); conti = _conti(folder); c = nk.Comfy(cfg.get("server", "auto"))
    v = {"unet": A.DEFAULT["unet"], "steps": int(A.DEFAULT["steps"]), "cfg": float(A.DEFAULT["cfg"]), "sampler": A.DEFAULT["sampler"],
         "scheduler": "simple", "shift": None}
    base = int(time.time()) % 90000
    for key in keys:
        name = (conti.get("chars") or {}).get(key)
        ch = yaml.safe_load(char_path(kit, str(name)).read_text(encoding="utf-8")) or {}
        import nk_studio_wear
        creature = ch.get("subject_type") == "creature"
        # A clothes-less fixed look gets a portrait: cuts only take the face and hair from it, and the cut's own
        # text decides the clothes. A full-body clothes-less reference would show a bare body.
        bare = nk_studio_wear.humanoid(ch) and not nk_studio_wear.has_clothes(ch)
        framing = ("portrait, head and shoulders, front view, looking at viewer, simple background, white background"
                   if bare else SHEET)
        head = ", ".join(x for x in (nk.anima_head(A.rating_for(conti, cfg)), str(conti.get("anima_tags") or ""),
                                     "no humans, animal focus" if creature else W.head_tags(ch), "solo", str(ch.get("tags_full") or ""),
                                     framing.replace("standing, ", "") if creature else framing) if x)
        text = head + ". The character: " + str(ch.get("anima") or "")
        if creature:
            text += " Full body view of the whole animal."
        elif bare:
            text += " Head and shoulders portrait of the face and hair. The shoulders are at the bottom edge."
        else:
            # A look that names only the face and hair came out as a head portrait: the whole figure is asked for in words too.
            text += " Full body view from head to shoes: the whole figure with legs and feet is visible, standing upright, arms relaxed at the sides."
        neg = A.neg_for(conti) + ", multiple views, character sheet, reference sheet"
        if bare:
            neg += ", full body, feet, shoes, detailed background"
        else:
            neg += ", cropped, portrait, close-up, upper body, bust, head shot, face focus, cowboy shot, out of frame, cropped legs"
        # A reference picture shows the described look. Without this an animal came out as an unclothed human body.
        neg += ", nude, completely nude, nipples" + (", 1girl, 1boy, human, humanoid, anthro, furry, kemonomimi, animal ears on human" if creature else "")
        out = cand_dir(folder, key); out.mkdir(parents=True, exist_ok=True)
        for old in out.glob("cand_*.png"):
            old.unlink()
        for i in range(N_CANDIDATES):
            g = nk_animatest.graph(v, text, neg, SIZE[0], SIZE[1], base + 101 * i, "nk/%s_charsheet/%s_%d" % (ep, key, i + 1))
            with nk.with_rating(A.rating_for(conti, cfg)):
                ims = (c.wait(c.queue(g), "%s_%d" % (key, i + 1)).get("10") or {}).get("images") or []
            if not ims:
                raise ValueError(str(ch.get("name_ko") or key) + " 기준 그림 생성에 실패했습니다.")
            c.fetch(ims[0], str(out / ("cand_%d.png" % (i + 1))))


# ------------------------------------------------------------ used by nk_animacut / nk_auto for every cut
def locked_cuts(conti):
    """Ids of two-person cuts whose cast all have a locked image (conti['_cast'] = loaded character files)."""
    loaded = conti.get("_cast") or {}
    out = set()
    for c in conti.get("cuts") or []:
        keys = [str(r.get("char")) for r in c.get("cast") or []]
        refs = [(loaded.get(k) or {}).get("assistant_ref") for k in keys]
        if keys and all(r and r != NONE for r in refs):
            out.add(int(c["id"]))
    return out


def cut_reference(nk, kit, conti, ep, comfy, W, cut, dry, cache):
    """(uploaded image, strength overrides) built from the locked images of the characters in this cut, or None.

    Two-person cuts use both locked images side by side, left character first. When only one of two people has a
    locked image the cut is drawn without it: a single reference would turn both people into that character.
    """
    import nk_animacut as A
    import nk_studio_wear
    roles = cut.get("_roles") or []
    if roles:
        chars = [ch for r, ch in sorted(roles, key=lambda rc: 1 if str((rc[0] or {}).get("side")) == "right" else 0) if ch]
    else:
        chars = A.cut_chars(W, cut)
    refs = [ch.get("assistant_ref") for ch in chars]
    if not chars or any(not r or r == NONE for r in refs):
        if any(r and r != NONE for r in refs):
            print("[charref] cut %s: 일부 인물만 기준 그림이 있어 참조 없이 그림" % cut.get("id"))
        return None
    # 이 컷에서 옷이 바뀐 사람(nk_studio_wear: _wear), 알몸을 요구한 컷(_nude)과 고정 외형에 옷이 없는 사람은
    # 기준 그림의 머리·얼굴만 참조. 전신 그림을 그대로 쓰면 평소 옷(또는 맨몸)이 따라온다.
    # 비인간 체형(사슴·용)은 머리만 자르면 몸을 잃으므로 전신 그대로.
    heads = tuple(nk_studio_wear.humanoid(ch) and (bool(ch.get("_wear")) or bool(ch.get("_nude")) or not nk_studio_wear.has_clothes(ch)) for ch in chars)
    ids = tuple(refs)
    if (ids, heads) in cache:
        return cache[(ids, heads)]
    files = [Path(kit) / "_assistant" / "images" / (x + ".png") for x in ids]
    if any(not re.fullmatch("[0-9a-f]{32}", x) for x in ids) or any(not f.is_file() for f in files):
        raise ValueError("고정한 인물 기준 그림 파일이 없습니다. 패널에서 다시 고정해 주세요.")
    if dry:
        cache[(ids, heads)] = ("charref.png", STRENGTH); return cache[(ids, heads)]
    from PIL import Image, ImageOps
    images = []
    for f, head in zip(files, heads):
        with Image.open(f) as im:
            src = nk_studio_wear.head_crop(im) if head else im.convert("RGB")
            images.append(ImageOps.contain(src, (768, 1024)))
    sheet = Image.new("RGB", (sum(i.width for i in images), max(i.height for i in images)), "white"); x = 0
    for im in images:
        sheet.paste(im, (x, (sheet.height - im.height) // 2)); x += im.width
    tag = "|".join(ids) + ("" if not any(heads) else "|head:" + "".join("1" if h else "0" for h in heads))
    out = Path(W.ep_dir(kit, ep)) / ".assistant" / ("charref_" + hashlib.sha256(tag.encode()).hexdigest()[:12] + ".png")
    out.parent.mkdir(parents=True, exist_ok=True); sheet.save(out)
    from nk_studio_reference import preflight
    preflight(nk.load_presets())
    cache[(ids, heads)] = (comfy.upload_input(str(out), out.name, "nk_studio/" + ep), STRENGTH)
    return cache[(ids, heads)]
