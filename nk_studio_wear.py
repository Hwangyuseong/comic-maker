"""Per-cut clothes: a cut may dress people differently from their fixed look (bath towel, swimsuit, pajamas, uniform).

A character's fixed look may leave clothes out, and then each cut decides the clothes. A cut that names clothes
(plan cut `wear` -> conti world.wear) used to get the new clothes as tags while the fixed look still said 'wearing a
bright yellow hoodie', and the hoodie won. Here every cut that has wear gets its own copy of the person with the
usual-clothes words taken out and the cut's clothes put in their place. The locked reference picture is cut down to
the head for those cuts, and for a fixed look that has no clothes at all (see head_crop, has_clothes, humanoid).

A cut that itself asks for nudity (nude/naked/completely nude ... in its own scene/action/anima_act words, a person's
position words, or the fixed look text) gets the same treatment without wear: undressed() takes the usual-clothes words
and clothes tags out and puts nothing in - the cut's own words carry the nudity - and the locked reference picture is
head-only for it (_nude). The minor guard yields to such a cut: an explicit nudity request is not blocked by the
work's default.

Minor guard (per work, off by default): a work with `minor_guard: true` in plan.yaml (-> conti) gets, in every cut
with a person under 18 that does not itself ask for nudity (asks_nude), the nudity words removed from the prompt and
added to the negative. Other works are unchanged.
"""
import copy
import re

# Usual-clothes clause in a fixed look sentence: ', wearing a bright yellow hoodie and denim shorts.' / 'He wears ...'
_WEAR_CLAUSE = re.compile(
    r"(?:,\s*|\s+and\s+|\s+)?(?:\b(?:he|she|they|it)\s+(?:is\s+|are\s+)?)?\b(?:wearing|wears|dressed in|clad in|clothed in)\b[^.;]*",
    re.I)
CLOTHES = (r"shirt|t-shirt|dress|coat|cloak|cape|robe|jacket|uniform|armou?r|hoodie|sweater|pants|trousers|shorts|skirt|kimono|"
           r"hanbok|vest|tunic|suit|overalls|apron|gown|outfit|clothes|clothing|blouse|leotard|jumpsuit|poncho|top|tee|jeans|blazer|"
           r"cardigan|sweatpants|leggings|sneakers|boots|sandals|shoes|socks|swimsuit|pajamas|jersey|tracksuit|scarf|hood|necktie|tie|"
           r"collar|sleeves?|belt|gloves|hat|cap")
_CLOTHES_TAG = re.compile(r"\b(" + CLOTHES + r")s?\b", re.I)
TEXT_FIELDS = ("anima", "anima_back", "anima_body", "anima_upper", "anima_hands", "anima_lora_desc", "anima_chest")
TAG_FIELDS = ("tags_full", "tags_short")
# A fixed look with only accessories (a hat, glasses, a scarf) is still a clothes-less look: it cannot serve
# as a full-body outfit reference. These are garments, not accessories.
_GARMENT = re.compile(
    r"\b(?:shirt|t-shirt|dress|coat|cloak|cape|robe|jacket|uniform|armou?r|hoodie|sweater|pants|trousers|shorts|skirt|"
    r"kimono|hanbok|vest|tunic|suit|overalls|apron|gown|outfit|clothes|clothing|blouse|leotard|jumpsuit|poncho|crop top|"
    r"tank top|tee|jeans|blazer|cardigan|sweatpants|leggings|sneakers|boots|sandals|shoes|socks|swimsuit|pajamas|jersey|"
    r"tracksuit)s?\b", re.I)


def has_clothes(ch):
    """True when the fixed look itself names an outfit. A clothes-less look is referenced by the face and hair only,
    so the cut's own text can dress the person without the reference picture bringing back its outfit."""
    return bool(ch) and any(_GARMENT.search(str(ch.get(k) or "")) for k in TEXT_FIELDS + TAG_FIELDS + ("compose_name",))


def humanoid(ch):
    """True for people and animal people; a quadruped/mascot creature is referenced as a whole animal, not a head."""
    kind = (ch or {}).get("subject_type")
    if kind in ("human", "anthro"):
        return True
    if kind == "creature":
        return False
    tags = " ".join(str((ch or {}).get(k) or "") for k in ("tags_short", "tags_full", "tags"))
    return bool(re.search(r"(^|[,\s])1(?:boy|girl|other)([,\s]|$)", tags))

_MINOR = re.compile(r"\b(teen|teens|teenage|teenager|child|children|kid|kids|toddler|little (?:boy|girl)|young (?:boy|girl)|"
                    r"schoolboy|schoolgirl|shota|loli|elementary school|middle school|junior high|high school(?:er)?)\b", re.I)
_AGE = re.compile(r"\b(\d{1,2})[- ]?(?:year|yr)s?[- ]?old\b", re.I)
_NUDE = re.compile(r"\b(?:completely nude|nude|naked|nudity|topless(?! male)|bottomless|no clothes|without clothes|unclothed|undressed|"
                   r"skinny dipping|nipples?|genitals?|penis|pussy|nsfw)\b", re.I)
MINOR_NEG = "nsfw, nude, completely nude, naked, genitals"


def split_outfit(text):
    """(look without the usual-clothes clause, the removed clause). Text without such a clause comes back unchanged."""
    t = str(text or "")
    parts = [m.group(0) for m in _WEAR_CLAUSE.finditer(t)]
    if not parts:
        return t, ""
    look = _WEAR_CLAUSE.sub("", t)
    look = re.sub(r"\s+([,.;])", r"\1", look)
    look = re.sub(r"([,;])\s*\.", ".", look)
    look = re.sub(r"\.\s*\.", ".", look)
    look = re.sub(r"\s{2,}", " ", look).strip()
    return look, " ".join(p.strip(" ,") for p in parts)


def strip_clothes_tags(tags):
    return ", ".join(t.strip() for t in str(tags or "").split(",") if t.strip() and not _CLOTHES_TAG.search(t))


def is_minor(ch):
    """A person drawn as under 18: teenage/child words, or an age under 18, in the look or tags."""
    if not ch:
        return False
    t = " ".join(str(ch.get(k) or "") for k in TEXT_FIELDS + TAG_FIELDS + ("compose_name",))
    if _MINOR.search(t):
        return True
    return any(int(a) < 18 for a in _AGE.findall(t))


def dressed(ch, wear):
    """Copy of a character for one cut: usual clothes out, the cut's clothes in. wear='' -> the character itself."""
    wear = " ".join(str(wear or "").split()).strip(" ,.")
    if not ch or not wear:
        return ch
    out = copy.copy(ch)
    for k in TEXT_FIELDS:
        if not out.get(k):
            continue
        look, _ = split_outfit(out[k])
        look = re.sub(r"\s+", " ", look).strip().rstrip(".")
        out[k] = (look + ". " if look else "") + "Wearing " + wear + "."
    for k in TAG_FIELDS:
        if out.get(k):
            out[k] = strip_clothes_tags(out[k])
    out["_wear"] = wear
    return out


def undressed(ch):
    """Copy of a character for a cut that asks for nudity and names no clothes of its own: the usual-clothes words and
    clothes tags come out and nothing replaces them - the cut's own text carries the nudity. _nude marks the locked
    reference picture for head-only use, the same way _wear does."""
    if not ch:
        return ch
    out = copy.copy(ch)
    for k in TEXT_FIELDS:
        if not out.get(k):
            continue
        look, _ = split_outfit(out[k])
        out[k] = re.sub(r"\s+", " ", look).strip().rstrip(".")
    for k in TAG_FIELDS:
        if out.get(k):
            out[k] = strip_clothes_tags(out[k])
    out["_nude"] = True
    return out


def _parse(spec):
    import nk_webtoon as W
    return W._parse_range(spec)


def cut_wear(conti, cut, who):
    """Clothes replacing the usual ones that this cut gives person `who` (character key), '' if none. Entries with who apply to that person only."""
    cid = int(cut["id"])
    got = []
    for e in ((conti or {}).get("world") or {}).get("wear") or []:
        # only clothes that replace the usual ones; plan-level wear (a hat over the usual clothes) is added as tags elsewhere
        if not isinstance(e, dict) or not e.get("replace") or not e.get("tags") or cid not in _parse(e.get("cuts")):
            continue
        if e.get("who") and str(e["who"]) != str(who):
            continue
        got.append(str(e.get("desc") or e["tags"]))
    return ", ".join(got)


def dress_cast(conti):
    """After load_conti: give each cut with clothes its own dressed copies of the people in it. A cut that itself asks
    for nudity (asks_nude) and names no clothes gets undressed copies instead, so the usual clothes do not win over
    the naked request. Clothes it names (world.wear) still replace the usual ones as before."""
    for cut in conti.get("cuts") or []:
        nude = asks_nude(cut)
        if cut.get("_roles"):
            roles = []
            for r, ch in cut["_roles"]:
                wear = cut_wear(conti, cut, r.get("char"))
                roles.append((r, undressed(ch) if nude and not wear else dressed(ch, wear)))
            cut["_roles"] = roles
            cut["_char"] = roles[0][1]
        elif cut.get("_char") is not None:
            wear = cut_wear(conti, cut, cut.get("_charkey"))
            cut["_char"] = undressed(cut["_char"]) if nude and not wear else dressed(cut["_char"], wear)


def cut_people(cut):
    if cut.get("_roles"):
        return [ch for _, ch in cut["_roles"] if ch]
    return [cut["_char"]] if cut.get("_char") else []


def minor_in(cut):
    return any(is_minor(ch) for ch in cut_people(cut))


def project_guard(kit, ep_folder):
    """The minor_guard switch of the project (series) this episode belongs to: True/False, or None (not in a project, or never set).
    The link is the episode's assistant-settings.yaml (series: <id>); the switch is series/<id>/series.yaml minor_guard."""
    import os
    import yaml
    try:
        st = os.path.join(ep_folder, "assistant-settings.yaml")
        sid = str((yaml.safe_load(open(st, encoding="utf-8")) or {}).get("series") or "") if os.path.isfile(st) else ""
        if not re.fullmatch(r"sr_[0-9a-f]{6,32}", sid):
            return None
        doc = yaml.safe_load(open(os.path.join(kit, "series", sid, "series.yaml"), encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return None
    return bool(doc["minor_guard"]) if "minor_guard" in doc else None


def asks_nude(cut):
    """Does the cut itself ask for nudity: the strip_nudity word list (nude/naked/completely nude/genitals ...) in the
    cut's own scene/action/anima_act/sentence words, a person's position words, or the fixed look text of someone in
    it. An explicit ask overrides the work's default minor block (guard_on) and takes the usual clothes out of the cut
    (dress_cast), so a naked request is neither stripped from the prompt nor fought by the negative."""
    if not cut:
        return False
    words = [str(cut.get(k) or "") for k in ("scene", "action", "anima_act", "sentence")]
    for r, _ch in cut.get("_roles") or []:
        words.append(str((r or {}).get("pos") or ""))
    for ch in cut_people(cut):
        words += [str(ch.get(k) or "") for k in TEXT_FIELDS]
    return _NUDE.search(" ".join(words)) is not None


def guard_on(conti, cut):
    """The work turned the minor guard on (plan minor_guard: true), this cut has a person under 18, and the cut does
    not itself ask for nudity: an explicit nude/naked request passes through unblocked (asks_nude)."""
    on = str((conti or {}).get("minor_guard", "")).strip().lower() in ("true", "on", "yes", "1")
    return on and minor_in(cut) and not asks_nude(cut)


def strip_nudity(text):
    t = _NUDE.sub("", str(text or ""))
    t = re.sub(r"\s*,\s*(,\s*)+", ", ", t)
    return re.sub(r"\s{2,}", " ", t).strip(" ,")


def head_crop(image):
    """Head-and-hair part of a full-body reference picture on a white background (PIL image -> PIL image).

    A cut that changes clothes must not reference the usual clothes, but still needs the face and hair.
    The neck is the narrowest row of the figure between the hair and the shoulders; without a clear neck
    (long hair over the shoulders) the top 24% of the figure is used."""
    im = image.convert("RGB")
    w, h = im.size
    g = im.convert("L").point(lambda v: 255 if v < 235 else 0)
    box = g.getbbox()
    if not box:
        return im
    x0, y0, x1, y1 = box
    fh = y1 - y0
    px = g.load()
    widths = []
    for y in range(y0, y1):
        xs = [x for x in range(x0, x1, 2) if px[x, y]]
        widths.append((xs[-1] - xs[0]) if xs else 0)
    lo, hi = int(fh * 0.10), int(fh * 0.40)
    cut_at = None
    if hi > lo:
        top_w = max(widths[lo:hi])
        i = min(range(lo, hi), key=lambda k: widths[k] if widths[k] else 10 ** 6)
        before = max(widths[:i + 1])
        after = max(widths[i:hi]) if i < hi else 0
        # a real neck: clearly narrower than the head above and the shoulders below
        if widths[i] and widths[i] < 0.7 * before and widths[i] < 0.7 * max(after, top_w):
            # the narrowest row may be the chin tip: go down the narrow neck until the shoulders widen
            j = i
            while j + 1 < hi and widths[j + 1] <= widths[i] * 1.3 + 4:
                j += 1
            cut_at = y0 + max(i, j - 2)
    if cut_at is None:
        cut_at = y0 + int(fh * 0.24)
    head = im.crop((0, 0, w, min(h, cut_at + 4)))
    hb = head.convert("L").point(lambda v: 255 if v < 235 else 0).getbbox()
    if hb:
        pad = 24
        head = head.crop((max(0, hb[0] - pad), max(0, hb[1] - pad), min(head.width, hb[2] + pad), head.height))
    return head
