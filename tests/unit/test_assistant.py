"""Assistant boundaries and isolated engine integration, without GPU calls."""
import copy,json,threading,time,urllib.request,urllib.error
from pathlib import Path
from types import SimpleNamespace
from http.server import ThreadingHTTPServer
import pytest
from PIL import Image
from nk_assistant import Assistant,atomic,flat,image_signature,plan_digest

CHAR={"key":"hero","name":"하루","appearance":"검은 단발, 초록 재킷","personality":"차분함","anima":"A young woman with short black hair and a green jacket.","tags":"1girl, short black hair, green jacket"}
def plan():
    return {"title":"기차역에서","read":"ltr","locations":{"station":"quiet train station platform, wooden benches, morning sunlight"},
      "pages":[{"note":"출발","cuts":[{"who":["hero"],"shot":"waist","angle":"eye","loc":"station","action":"standing","scene":"She waits by the platform.","description":"승강장에서 기다리는 하루","lines":[{"who":"hero","kind":"speech","text":"출발하자."}]},
      {"who":[],"shot":"wide","angle":"eye","loc":"station","action":"train approaching","scene":"A train arrives at the station.","description":"기차가 역에 들어온다.","lines":[]}]}]}
class App:
    def __init__(self,kit):
        self.kit=str(kit);self.gpu=threading.Lock();self.jobs=[]
        self.nk=SimpleNamespace(load_presets=lambda:{"qa":{}})
    def episodes(self,rid):return []
    def add_job(self,args,label,rid):
        name=f"{len(self.jobs)}.json";self.jobs.append((args,label,rid));return name

@pytest.fixture
def studio(tmp_path):
    a=Assistant(App(tmp_path));p=a.create({"title":"시험"});p=a.load(p["id"]);p["characters"]=[copy.deepcopy(CHAR)]
    e=p["episodes"][0];e["plan"]=a.validate_plan(p,e,plan());a.save(p)
    a.preflight=lambda:"http://127.0.0.1:8188"
    return a,p,e
def act(a,p,e,action,**kw):return a.action({"project":p["id"],"episode":e["id"],"action":action,**kw})
def load(a,p):p=a.load(p["id"]);return p,p["episodes"][0]
def complete(a,p,e,kind="sample",cuts=None):
    r=act(a,p,e,kind,cuts=cuts or [])
    p,e=load(a,p);run=e["runs"][-1];d=Path(a.kit)/"episodes"/run["ep"];(d/"cuts").mkdir()
    for cid in run["cuts"]:Image.new("RGB",(64,64),"teal").save(d/"cuts"/f"cut{cid:02d}.png")
    atomic(d/"assistant-result.json",{"status":"done","files":[]})
    a.state(p["id"]);return run

def test_gates_and_idempotence(studio):
    a,p,e=studio
    with pytest.raises(ValueError,match="콘티"):act(a,p,e,"sample")
    act(a,p,e,"approve")
    with pytest.raises(ValueError,match="대표"):act(a,p,e,"remaining")
    one=act(a,p,e,"sample",request="same")
    assert act(a,p,e,"sample",request="same")==one
    assert len(a.app.jobs)==1
    snap=json.loads((Path(a.kit)/"episodes"/a.app.jobs[0][0][2]/"assistant-job.json").read_text(encoding="utf-8"))
    assert snap["cuts"]==[1] and snap["kind"]=="sample"

def test_adopt_then_remaining_and_dialogue_does_not_redraw(studio):
    a,p,e=studio;act(a,p,e,"approve");r=complete(a,p,e)
    with pytest.raises(ValueError,match="대표"):act(a,p,e,"remaining")
    act(a,p,e,"adopt",run=r["id"],cut=1)
    p,e=load(a,p);sig=image_signature(p,e,1)
    act(a,p,e,"edit_cut",cut=1,lines=[{"who":"hero","kind":"speech","text":"같이 가자."}])
    state=a.state(p["id"])["episodes"][0]
    assert state["cuts"][0]["image"] and not state["approved_current"]
    p,e=load(a,p);assert image_signature(p,e,1)==sig
    act(a,p,e,"approve");act(a,p,e,"remaining")
    p,e=load(a,p);assert e["runs"][-1]["cuts"]==[2]

def test_selected_scope_cannot_escalate(studio):
    a,p,e=studio
    for q in [{"kind":"profile","changes":{"style":"new"}},{"kind":"plan","plan":plan()},
              {"kind":"cuts","edits":[{"cut":2,"changes":{"description":"changed"}}]},
              {"kind":"redraw","cuts":[2]}]:
        with pytest.raises(ValueError):a.validate_proposal(p,e,q,[1])

def test_adaptation_quotes_and_explicit_overrides(studio):
    a,p,e=studio;p["mode"]="adapt";e["source"]="하루가 말했다. 출발하자.";a.save(p)
    pp=plan();flat(pp)[0]["lines"][0]["text"]="없는 대사"
    with pytest.raises(ValueError,match="원문"):a.validate_plan(p,e,pp)
    act(a,p,e,"edit_cut",cut=1,lines=[{"who":"hero","kind":"speech","text":"명시적 수정"}])
    p,e=load(a,p);assert e["source"]=="하루가 말했다. 출발하자."
    a.validate_proposal(p,e,{"kind":"cuts","edits":[{"cut":2,"changes":{"description":"기차 도착"}}]},[2])

def test_stale_proposal_and_undo(studio):
    a,p,e=studio
    q=a.validate_proposal(p,e,{"kind":"profile","changes":{"style":"watercolor"}},[])
    q.update(id="v_test",revision=p["revision"]);e["proposal"]=q;a.save(p)
    act(a,p,e,"apply",proposal="v_test")
    with pytest.raises(ValueError):act(a,p,e,"apply",proposal="v_test")
    assert a.load(p["id"])["style"]=="watercolor"
    act(a,p,e,"undo");assert a.load(p["id"])["style"]==""

def test_stale_candidate_not_adopted(studio):
    a,p,e=studio;act(a,p,e,"approve");r=complete(a,p,e)
    act(a,p,e,"settings",style="new style")
    with pytest.raises(ValueError,match="과거"):act(a,p,e,"adopt",run=r["id"],cut=1)

def test_unrelated_character_does_not_invalidate(studio):
    a,p,e=studio;sig=image_signature(p,e,1)
    p["characters"].append(dict(CHAR,key="other",name="다른 인물"))
    assert sig==image_signature(p,e,1)
    assert image_signature(dict(p,format="strip"),e,1)!=sig

def test_serial_preserves_cast_and_separates_source(studio):
    a,p,e=studio;act(a,p,e,"settings",source="원문")
    result=act(a,p,e,"new_episode",title="2화")
    p=a.load(p["id"]);assert p["characters"][0]["key"]=="hero"
    assert p["episodes"][0]["source"]=="원문" and p["episodes"][1]["source"]==""
    assert p["episodes"][1]["id"]==result["episode"]

def test_used_character_cannot_disappear(studio):
    a,p,e=studio
    with pytest.raises(ValueError,match="사용 중"):a.validate_proposal(p,e,{"kind":"characters","characters":[dict(CHAR,key="other")]},[])

def test_async_chat_proposal_is_not_autoapplied(studio):
    a,p,e=studio;a.chat_fn=lambda messages:{"reply":"화풍 제안입니다.","proposal":{"kind":"profile","changes":{"style":"anime"}}}
    a.chat({"project":p["id"],"episode":e["id"],"text":"화풍을 제안해줘"})
    for _ in range(100):
        if not a.active:break
        time.sleep(.01)
    p,e=load(a,p);assert p["style"]=="" and e["proposal"]["kind"]=="profile"
    assert e["chat_status"]=="idle"

@pytest.mark.parametrize("fmt",["page","strip"])
def test_real_compile_and_export_without_gpu(studio,monkeypatch,fmt):
    import nk,nk_assistant_jobs as J
    a,p,e=studio;p["format"]=fmt;a.save(p)
    act(a,p,e,"approve");r=complete(a,p,e);act(a,p,e,"adopt",run=r["id"],cut=1)
    r=complete(a,p,e,"remaining");act(a,p,e,"adopt_all",run=r["id"])
    act(a,p,e,"export");p,e=load(a,p);run=e["runs"][-1]
    monkeypatch.delenv("NK_HOME",raising=False)
    old=__import__("os").environ.get("NK_CHARS")
    J.run(nk,str(a.kit),SimpleNamespace(ep=run["ep"]))
    result=json.loads((Path(a.kit)/"episodes"/run["ep"]/"assistant-result.json").read_text(encoding="utf-8"))
    assert result["status"]=="done"
    assert any(f.endswith("comic.zip") for f in result["files"])
    assert any(f.endswith("book.pdf") for f in result["files"])
    assert __import__("os").environ.get("NK_CHARS")==old
    p=a.state(p["id"]);assert p["episodes"][0]["exports"][0]["current"]

def test_snapshot_seeds_repeat_on_resume_but_not_new_candidate(studio):
    import nk,nk_assistant_jobs as J,yaml
    a,p,e=studio;act(a,p,e,"approve");r=complete(a,p,e)
    _,d,_=J.prepare(nk,str(a.kit),r["ep"]);c=yaml.safe_load((d/"conti.yaml").read_text(encoding="utf-8"))
    _,d,_=J.prepare(nk,str(a.kit),r["ep"]);assert c==yaml.safe_load((d/"conti.yaml").read_text(encoding="utf-8"))
    r2=complete(a,p,e,"redraw",[1]);_,d2,_=J.prepare(nk,str(a.kit),r2["ep"])
    assert flat(c)[0]["seed"]!=flat(yaml.safe_load((d2/"conti.yaml").read_text(encoding="utf-8")))[0]["seed"]

def test_http_auth_and_download_manifest(studio):
    import nk_web
    a,p,e=studio;a.app.assistant=a
    server=ThreadingHTTPServer(("127.0.0.1",0),nk_web.make_handler(a.app))
    t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
    url="http://127.0.0.1:"+str(server.server_port)
    try:
        with pytest.raises(urllib.error.HTTPError) as ex:urllib.request.urlopen(url+"/api/assistant/projects")
        assert ex.value.code==403
        req=urllib.request.Request(url+"/api/assistant/state?project="+p["id"],headers={"X-NK-K":nk_web.PAGE_KEY})
        with urllib.request.urlopen(req) as r:assert json.load(r)["id"]==p["id"]
        req=urllib.request.Request(url+"/api/assistant/action",data=b"{}",headers={"X-NK":"1"})
        with pytest.raises(urllib.error.HTTPError) as ex:urllib.request.urlopen(req)
        assert ex.value.code==403
        from nk_assistant_http import get
        with pytest.raises(ValueError):get(a.app,"/api/assistant/download",{"project":p["id"],"episode":e["id"],"file":"../../presets.yaml"})
    finally:server.shutdown();server.server_close()


def test_import_copies_without_mutating_legacy(studio):
    import yaml
    a,p,e=studio
    d=Path(a.kit)/"episodes"/"old";d.mkdir(parents=True)
    c=Path(a.kit)/"characters";c.mkdir()
    (c/"hero.yaml").write_text(yaml.safe_dump({"name_ko":"하루","anima":CHAR["anima"],"tags_full":CHAR["tags"]},allow_unicode=True),encoding="utf-8")
    doc=plan();doc["cast"]={"hero":"hero"}
    text=yaml.safe_dump(doc,allow_unicode=True)
    (d/"plan.yaml").write_text(text,encoding="utf-8")
    imported=a.import_episode({"ep":"old"})
    assert imported["episodes"][0]["cuts"][0]["data"]["description"]==flat(doc)[0]["description"]
    assert not imported["episodes"][0]["approved_current"]
    assert (d/"plan.yaml").read_text(encoding="utf-8")==text
    with pytest.raises(ValueError):a.import_episode({"ep":"../../outside"})

def test_restart_marks_orphaned_run_retryable(studio):
    a,p,e=studio;act(a,p,e,"approve");act(a,p,e,"sample")
    new=Assistant(a.app)
    p,e=load(new,p)
    assert e["runs"][0]["status"]=="failed"
    assert "재시작" in e["runs"][0]["error"]


def test_structured_stream_stops_after_complete_object(studio,monkeypatch):
    import io
    import nk_assistant as A
    a,p,e=studio
    packets=[{"choices":[{"delta":{"content":'{"reply":"ok","questions":[],"proposal":null}'}}]},
             {"choices":[{"delta":{"content":" "*20000}}]}]
    response=io.BytesIO(b"\n".join(b"data: "+json.dumps(x).encode() for x in packets))
    captured={}
    def open_req(req,timeout):
        captured.update(json.loads(req.data))
        return response
    monkeypatch.setattr(A.urllib.request,"urlopen",open_req)
    assert a._ollama([{"role":"user","content":"hello"}])["reply"]=="ok"
    assert captured["stream"] and isinstance(captured["response_format"],dict)
    assert captured["model"]=="qwen4-35b-a3b-uncensored"
    assert response.closed


def test_one_structural_repair_then_proposal(studio):
    a,p,e=studio;calls=[]
    bad={"reply":"제안","proposal":{"kind":"plan","plan":plan()}}
    bad["proposal"]["plan"]["locations"]={}
    good={"reply":"수정한 제안","proposal":{"kind":"plan","plan":plan()}}
    def chat(messages):
        calls.append(messages)
        return copy.deepcopy(bad if len(calls)==1 else good)
    a.chat_fn=chat
    a.chat({"project":p["id"],"episode":e["id"],"text":"콘티 요청"})
    for _ in range(100):
        if not a.active:break
        time.sleep(.01)
    p,e=load(a,p)
    assert len(calls)==2 and e["proposal"]["kind"]=="plan"
    assert e["plan"]==plan()

def test_unambiguous_speaker_is_preserved(studio):
    a,p,e=studio;pp=plan();flat(pp)[0]["lines"][0].pop("who")
    validated=a.validate_plan(p,e,pp)
    assert flat(validated)[0]["lines"][0]["who"]=="hero"



def image_bytes(color="red"):
    import io
    out=io.BytesIO();Image.new("RGB",(80,40),color).save(out,format="PNG");return out.getvalue()

def test_image_upload_validation_and_normalization(studio):
    import base64
    a,p,e=studio
    entry=a.images.upload({"data":base64.b64encode(image_bytes()).decode(),"name":"reference.png"})
    assert entry["size"]==[80,40] and a.images.read(entry["id"]).startswith(b"\x89PNG")
    for token in ("../../presets",entry["id"]+"x"):
        with pytest.raises(ValueError):a.images.read(token)
    with pytest.raises(ValueError):a.images.upload({"data":"not-valid-base64"})
    with pytest.raises(ValueError):a.images.put(b"not an image")
    with pytest.raises(ValueError):a.images.validate([entry]*4)

def test_image_history_sends_at_most_three_actual_images(studio):
    import base64
    a,p,e=studio;x=a.images.put(image_bytes(),"red.png")
    history=[{"role":"user","text":str(i),"attachments":[x]} for i in range(5)]
    messages=a.images.messages(history)
    assert sum(len(m.get("images",[])) for m in messages)==3
    assert "images" not in messages[0]
    assert base64.b64decode(messages[-1]["images"][0])==a.images.read(x["id"])

def test_new_project_chat_passes_attachment_to_model(studio):
    a,p,e=studio;seen=[]
    a.chat_fn=lambda messages:seen.extend(messages) or {"reply":"이미지 확인","proposal":None}
    x=a.images.put(image_bytes(),"red.png")
    a.chat({"project":p["id"],"episode":e["id"],"text":"무슨 색?","attachments":[x]})
    for _ in range(100):
        if not a.active:break
        time.sleep(.01)
    assert any(m.get("images") for m in seen)
    p,e=load(a,p);assert e["messages"][0]["attachments"][0]["id"]==x["id"]

def setup_legacy(a,monkeypatch):
    d=Path(a.kit)/"episodes"/"legacy";d.mkdir(parents=True)
    (d/"plan.yaml").write_text("title: Original\n",encoding="utf-8")
    monkeypatch.setattr(a.app,"base",lambda r:str(a.kit),raising=False)
    monkeypatch.setattr(a.app,"ep_dir",lambda ep,r:str(Path(a.kit)/"episodes"/ep),raising=False)
    monkeypatch.setattr(a.app,"episode",lambda ep,r:{"title":"원래 작품","cuts":[{"id":1,"scene":"a platform","who":["hero"],"lines":["hello"],"img":None}]},raising=False)
    monkeypatch.setattr(a,"check_gpu_queue",lambda:None)
    return d

def wait_studio(a):
    for _ in range(200):
        if not a.studio.active:return
        time.sleep(.01)
    raise AssertionError("worker did not finish")

def test_original_studio_reads_existing_project_without_copy(studio,monkeypatch):
    a,p,e=studio;d=setup_legacy(a,monkeypatch);original=(d/"plan.yaml").read_bytes();seen=[]
    def model(messages,schema=None):
        seen.extend(messages);return {"reply":"선택한 컷 확인","proposal":None}
    monkeypatch.setattr(a,"_ollama",model)
    x=a.images.put(image_bytes(),"검증.png")
    a.studio.chat({"root":"0","ep":"legacy","cuts":[1],"text":"이 그림을 봐줘","attachments":[x]})
    wait_studio(a)
    assert any(m.get("images") for m in seen)
    assert "원래 작품" in seen[1]["content"]
    assert (d/"plan.yaml").read_bytes()==original
    assert len(list(a.home.glob("p_*.json")))==1
    assert a.studio.state({"ep":"legacy"})["status"]=="idle"

def test_original_studio_requires_review_before_original_queue(studio,monkeypatch):
    a,p,e=studio;d=setup_legacy(a,monkeypatch)
    monkeypatch.setattr(a,"_ollama",lambda messages,schema=None:{"reply":"제안","proposal":{"kind":"fix","cut":1,"reason":"컷 다시 그리기","sentence":"She is smiling."}})
    monkeypatch.setattr(a.app,"make_job",lambda b:(["ep","fix",b["ep"],str(b["cut"])],"수정","0"),raising=False)
    # A remark is not an order: the proposal waits for the user's go-ahead.
    a.studio.chat({"ep":"legacy","cuts":[1],"text":"표정이 좀 어두운 것 같아"})
    wait_studio(a)
    state=a.studio.state({"ep":"legacy"});q=state["proposal"]
    assert q and not a.app.jobs and "아직 적용 전" in state["messages"][-1]["text"]
    a.studio.apply({"ep":"legacy","proposal":q["id"]})
    assert len(a.app.jobs)==1 and a.app.jobs[0][0][2]=="legacy"
    with pytest.raises(ValueError):a.studio.apply({"ep":"legacy","proposal":q["id"]})

def test_original_studio_runs_a_direct_redraw_request_at_once(studio,monkeypatch):
    a,p,e=studio;d=setup_legacy(a,monkeypatch)
    monkeypatch.setattr(a,"_ollama",lambda messages,schema=None:{"reply":"웃는 표정으로 바꿨습니다.","proposal":{"kind":"fix","cut":1,"reason":"컷 다시 그리기","sentence":"She is smiling."}})
    monkeypatch.setattr(a.app,"make_job",lambda b:(["ep","fix",b["ep"],str(b["cut"])],"수정","0"),raising=False)
    a.studio.chat({"ep":"legacy","cuts":[1],"text":"웃게 바꿔줘"})
    wait_studio(a)
    state=a.studio.state({"ep":"legacy"})
    assert state["proposal"] is None and len(a.app.jobs)==1 and state["tasks"][-1]["cuts"]==[1]
    assert "접수했습니다" in state["messages"][-1]["text"]

def test_original_studio_rejects_scope_and_stale_changes(studio,monkeypatch):
    a,p,e=studio;d=setup_legacy(a,monkeypatch)
    monkeypatch.setattr(a,"_ollama",lambda messages,schema=None:{"reply":"제안","proposal":{"kind":"fix","cut":2,"reason":"","sentence":""}})
    a.studio.chat({"ep":"legacy","cuts":[1],"text":"고쳐줘"});wait_studio(a)
    s=a.studio.state({"ep":"legacy"})
    assert s["status"]=="idle" and not s["proposal"] and not a.app.jobs
    assert s["messages"][-1]["text"].startswith("제안") and "컷" in s["messages"][-1]["text"]
    monkeypatch.setattr(a,"_ollama",lambda messages,schema=None:{"reply":"제안","proposal":{"kind":"letter","cut":0,"reason":"조립","sentence":""}})
    a.studio.chat({"ep":"legacy","cuts":[],"text":"다시 조립"});wait_studio(a)
    q=a.studio.state({"ep":"legacy"})["proposal"]
    (d/"plan.yaml").write_text("title: Changed\n",encoding="utf-8")
    with pytest.raises(ValueError,match="바뀌"):a.studio.apply({"ep":"legacy","proposal":q["id"]})

def test_original_page_keeps_controls_and_adds_assistant(studio):
    import nk_web,nk_assistant_http
    original=nk_web.PAGE
    html=nk_assistant_http.studio_page(original)
    assert "studio-assistant-toggle" in html and "/studio-assistant.js" in html
    for marker in ('id="b-pause"','id="b-aifile"','id="root"','id="detail"','function loadEp'):
        assert marker in original and marker in html
