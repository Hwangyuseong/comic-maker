"""Poses for cuts the studio assistant wrote.

The pose doll picks a pose from fixed tags (squatting, lying, hug ...). The assistant writes actions as free English
sentences, so everything it wrote fell back to the standing doll and was drawn standing: a squat, lying on a bench,
one person holding the other's hips. For such cuts the pose is taken from a text-only draft of the same cut instead
(the kit's own 'dw' path: draft -> skeleton -> doll).

No list of actions can cover every genre, so the test runs the other way: the doll is kept only when the sentence
says nothing but standing, walking, looking or talking.
"""
import re

# The only things the stock dolls show well. Anything else in the sentence means the pose must come from the text.
STILL = (r"stand|stands|standing|stood|walk|walks|walking|look|looks|looking|stare|stares|staring|gaze|gazes|gazing|watch|watches|watching|"
         r"face|faces|facing|smile|smiles|smiling|grin|grins|grinning|nod|nods|nodding|talk|talks|talking|speak|speaks|speaking|say|says|"
         r"wait|waits|waiting|notice|notices|see|sees|think|thinks|thinking|listen|listens|listening|frown|frowns|blush|blushes|"
         r"laugh|laughs|laughing|sigh|sighs|is|are|has|have|shows?|wears?|wearing|appears?|seems?|feels?|realizes?|wonders?")
# Verb-like words: -s/-ing/-ed endings after a subject. Crude on purpose; a miss only costs one extra draft.
VERB = r"\b[a-z]{3,}(?:ing|es|s|ed)\b"
NOT_VERB = (r"his|hers|its|this|is|was|has|as|us|yes|across|glass|grass|boss|class|dress|always|sometimes|perhaps|towards|besides|"
            r"morning|evening|building|ceiling|clothing|nothing|something|anything|everything|during|ring|king|wing|thing|string|spring|"
            r"eyes|hands|arms|legs|feet|knees|hips|shoulders|fingers|lips|ears|cheeks|brows|eyebrows|pants|shorts|shoes|sneakers|boots|glasses|"
            r"weights|machines|rows|windows|walls|doors|stairs|trees|clouds|stars|lights|shadows|ruins|mountains|streets|"
            r"red|bed|tired|surprised|determined|excited|embarrassed|worried|focused|relaxed|pleased|amazed|scared|confused")


def wants_draft(cut):
    """True unless the cut's sentences only stand, walk, look or talk."""
    text = " ".join(str(cut.get(k) or "") for k in ("scene", "anima_act")).lower()
    for w in re.findall(VERB, text):
        if not re.fullmatch(STILL, w) and not re.fullmatch(NOT_VERB, w):
            return True
    return False


def busy(cut):
    """A studio-native cut whose people are doing something (not just standing or talking)."""
    return bool(cut.get("_free_pose")) and wants_draft(cut)


GAZE = "Nobody looks at the viewer: each person's eyes are on their own hands, the equipment or the other person."
GAZE_SOLO = "The eyes are on what the hands and body are doing, not on the viewer."


def gaze_sentence(cut, people):
    """The locked reference pictures face the viewer, so people at work stared out of the picture. Say where the eyes go.
    Empty when the cut already says where someone looks."""
    text = " ".join(str(cut.get(k) or "") for k in ("scene", "anima_act")).lower()
    if not busy(cut) or not people or re.search(r"\b(look|looks|looking|stare|stares|staring|gaze|gazes|glance|glances|eyes closed|closed eyes)\b", text):
        return ""
    return GAZE if people > 1 else GAZE_SOLO


def own_action(cut, ch):
    """The sentences of the cut's action whose subject is this character, for that person's own region prompt.
    With the action only in the shared text, a barbell or a sword went to whichever person the model liked."""
    look = re.sub(r"^(the|a|an)\s+", "", str((ch or {}).get("compose_name") or "").strip(), flags=re.I).lower()
    if not look or not cut.get("_free_pose"):
        return ""
    out = []
    for s in re.split(r"(?<=[.!?])\s+", str(cut.get("anima_act") or "").strip()):
        # the subject = the first character named in the sentence
        first = re.search(r"\bthe ([a-z][a-z -]{2,40}? (?:boy|girl|man|woman|child|kid|knight|wolf|\w+))\b", s.lower())
        if s.lower().lstrip().startswith("the " + look) or (first and first.group(1) == look and s.lower().find("the " + look) < 12):
            out.append(s.strip())
    return " ".join(out)


def install(P3):
    """Wrap the kit's pose planner once. Only cuts marked _free_pose (studio-native works) are touched."""
    if getattr(P3.plan_pose, "_studio", False):
        return
    base = P3.plan_pose

    def plan_pose(cut):
        pp = base(cut)
        # A library match on a free sentence is a guess too ('pushing the barbell' became one person shoving the other).
        if pp and cut.get("_free_pose") and pp[0] != "dw" and wants_draft(cut):
            return ("dw", pp[1], pp[2], False)
        return pp
    plan_pose._studio = True
    P3.plan_pose = plan_pose
