"""Constrained response schema for the existing local assistant model."""
def obj(properties,required=None):
    return {"type":"object","properties":properties,"required":list(properties) if required is None else required,"additionalProperties":False}
def text(n=1000):return {"type":"string","maxLength":n}
def array(item,n=30):return {"type":"array","items":item,"maxItems":n}
def enum(*values):return {"type":"string","enum":list(values)}
LINE=obj({"who":text(24),"kind":enum("speech","narration","sfx","thought","aside","whisper","shout"),"text":text(600)},["kind","text"])
CUT_FIELDS={"who":array(text(24),2),"shot":enum("wide","full","knee","waist","face","eyes","hands","detail"),
            "angle":enum("eye","low","high","side","back","over","top","dutch"),"loc":text(40),
            "action":text(350),"scene":text(500),"description":text(600),"lines":array(LINE,10)}
CUT=obj(CUT_FIELDS)
PLAN=obj({"title":text(120),"read":enum("ltr","rtl"),
          "locations":{"type":"object","additionalProperties":text(500)},
          "pages":array(obj({"note":text(600),"cuts":array(CUT,12)}),12)})
CHAR=obj({"key":{"type":"string","pattern":"^[a-z][a-z0-9_]{0,23}$"},"name":text(80),"appearance":text(600),
          "personality":text(400),"anima":text(600),"tags":text(400)})
def proposal(kind,fields):return obj({"kind":{"const":kind},"title":text(120),**fields})
RESPONSE=obj({"reply":text(2000),"questions":array(text(400),3),"proposal":{"anyOf":[
    {"type":"null"},
    proposal("profile",{"changes":obj({"style":text(1000),"lore":text(4000)},[])}),
    proposal("characters",{"characters":array(CHAR,12)}),
    proposal("plan",{"plan":PLAN}),
    proposal("cuts",{"edits":array(obj({"cut":{"type":"integer","minimum":1,"maximum":120},
                                      "changes":obj(CUT_FIELDS,[])}),30)}),
    proposal("redraw",{"cuts":array({"type":"integer","minimum":1,"maximum":120},120),"reason":text(500)}),
    proposal("export",{})
]}})

