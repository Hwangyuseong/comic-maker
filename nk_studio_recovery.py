"""Repair the rejected part of a studio proposal before anything is saved or queued."""
import json
import re

from nk_assistant import CastReferenceError, CrowdedCut, cast_aliases, clone, map_cut_names, unknown_names
from nk_assistant_schema import array, enum, obj, text
from nk_studio_contract import NATIVE_CHAR, NATIVE_CUT


def correct_names(assistant, issue, groups):
    aliases = cast_aliases([{"key": key, "name": name} for key, name in issue.characters.items()])
    affected, contexts, unresolved = [], [], {}
    for cuts in groups:
        for index, raw in enumerate(cuts):
            cut = map_cut_names(raw, lambda k: aliases.get(k.strip().casefold()) or k.strip(), issue.characters)
            missing = unknown_names(cut, issue.characters)
            if not missing:
                continue
            affected.append((cuts, index, cut))
            contexts.append({k: cut.get(k) for k in ("who", "scene", "description", "lines")})
            unresolved.update(dict.fromkeys(missing))
    if not affected:
        return False
    schema = obj({"reply": text(100), "names": obj({k: enum("", *issue.characters) for k in unresolved})})
    context = {"registered": issue.characters, "cuts": contexts, "unresolved": list(unresolved)}
    answer = assistant._ollama([
        {"role": "system", "content": "Match each unresolved label to the same registered person using the shots and dialogue. If it refers to different people across these shots, is ambiguous, or denotes a missing person, return an empty string. Never invent a match."},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)}], schema=schema)
    names = answer.get("names")
    if not isinstance(names, dict) or set(names) != set(unresolved) or any(k not in issue.characters for k in names.values()):
        return False
    for cuts, index, cut in affected:
        cuts[index] = map_cut_names(cut, lambda k: names.get(k, k), issue.characters)
    return True


def split_shot(assistant, issue):
    cut = issue.cut
    members = cut["who"]
    cast = [members[i:i+2] for i in range(0, len(members), 2)]
    dialogue = [[] for group in cast]
    panel = 0
    for line in cut.get("lines", []):
        # Keep the exchange in order. A returning speaker can speak from off-panel.
        panel = next((i for i in range(panel, len(cast)) if line.get("who") in cast[i]), panel)
        dialogue[panel].append(line)
    fields = {k: NATIVE_CUT["properties"][k] for k in ("shot", "angle", "scene", "action", "description")}
    ids = [str(i+1) for i in range(len(cast))]
    layout = {key: {"who": who, "lines": lines} for key, who, lines in zip(ids, cast, dialogue)}
    answer = assistant._ollama([
        {"role": "system", "content": "Storyboard the original moment as the numbered shots in layout. Each shot shows exactly its listed cast, in the same place. Stage the visible action to suit that shot's dialogue. Write action and scene in English, description in Korean."},
        {"role": "user", "content": json.dumps({"original":cut, "layout":layout}, ensure_ascii=False)}
    ], schema=obj({"reply": text(100), "shots": obj({key: obj(fields) for key in ids})}))
    shots = answer.get("shots")
    if not isinstance(shots, dict) or set(shots) != set(ids):
        return None
    result = []
    for key in ids:
        shot = shots[key]
        if not isinstance(shot, dict) or not fields.keys() <= shot.keys():
            return None
        result.append(dict(cut, **{k: shot[k] for k in fields}, **layout[key]))
    return result


def requires_single_frame(request):
    return bool(re.search(r'(?<![가-힣\d])(?:한|같은|하나의|단일|1)\s*(?:장(?!면)|화면|컷|프레임)|단체\s*(?:샷|사진)', request))


def plain_draw(text_, selected, cuts):
    """A fully identified, unqualified drawing request already supplies every job parameter."""
    if len(selected) != 1:
        return None
    match = re.fullmatch(r'\s*(?:(?P<num>\d+)\s*번(?:째)?\s*|이\s*)컷(?:을|만)?\s*(?:그대로\s*)?(?:다시\s*)?(?:그려\s*(?:줘|주세요)|그리자|생성해\s*(?:줘|주세요))\s*[.!~]*', text_)
    if not match or (match["num"] and int(match["num"]) != selected[0]):
        return None
    cut = next((c for c in cuts if c["id"] == selected[0]), None)
    if not cut:
        return None
    return {"kind": "fix" if cut.get("img") else "next", "cut": cut["id"], "reason": f"{cut['id']}번 컷 그리기", "sentence": ""}


def repair_cast(assistant, proposal, issue, request, available=150):
    q = clone(proposal)
    kind = q.get("kind")
    if kind == "repair":
        if q.get("cut") != issue.number or isinstance(issue, CrowdedCut):
            return None
        groups = [[q["scene"]]]
        index = 0
    elif kind in ("create", "episode", "rewrite", "extend"):
        groups = [q["cuts"]] if kind == "extend" else [page["cuts"] for page in q["plan"]["pages"] if page.get("cuts")]
        index = issue.number - 1
    else:
        return None
    if isinstance(issue, CastReferenceError):
        if not correct_names(assistant, issue, groups):
            return None
        if kind == "repair":
            q["scene"] = groups[0][0]
        return q
    for cuts in groups:
        if index >= len(cuts):
            index -= len(cuts)
            continue
        counts = re.findall(r'(\d+)\s*컷', request)
        limit = min(available, int(counts[-1])) if counts else available
        current_count = sum(map(len, groups))
        if requires_single_frame(request) or current_count >= limit:
            return None
        shots = split_shot(assistant, issue)
        if not shots or current_count + len(shots) - 1 > limit:
            return None
        cuts[index:index+1] = shots
        return q
    return None


def repair_look(assistant, proposal, issue, messages):
    rows = proposal["characters"]
    targets = [row for row in rows if row["key"] in issue.keys]
    fields = ("appearance", "anima", "tags", "compose_name")
    item = obj(dict({k: NATIVE_CHAR["properties"][k] for k in fields}, key=enum(*issue.keys)))
    schema = obj({"reply": text(300), "proposal": obj({"kind": {"const": "character"}, "characters": array(item, len(targets))})})
    prompt = (str(issue) + "\n다음 인물만 고치세요. 대화와 첨부에서 정한 외형·옷·요청 범위를 유지하세요. "
              "세부 수정이면 해당 특징만, 전면 재설계 요청이면 새 디자인을 작성하세요. "
              "이름표는 한 번씩 그대로 씁니다.\n" + json.dumps(targets, ensure_ascii=False))
    answer = assistant._ollama(messages + [{"role": "user", "content": prompt}], schema=schema)
    changes = (answer.get("proposal") or {}).get("characters", [])
    if not isinstance(changes, list) or len(changes) != len(targets) or any(not isinstance(r, dict) or not set(fields) <= r.keys() for r in changes):
        return None
    by_key = {r.get("key"): r for r in changes}
    if set(by_key) != set(issue.keys):
        return None
    updated = [dict(r, **{k: by_key[r["key"]][k] for k in fields}) if r["key"] in by_key else r for r in rows]
    return dict(proposal, characters=updated)
