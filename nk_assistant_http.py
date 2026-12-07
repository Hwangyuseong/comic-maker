"""HTTP integration kept separate from the original studio."""
from pathlib import Path
import json, mimetypes
import nk_assistant

def page(kit,key):
    text=(Path(__file__).parent/"assistant_ui"/"index.html").read_text(encoding="utf-8")
    return text.replace("/*SESSION*/","window.NKK="+json.dumps(key)+";")

def get(app,path,q):
    a=app.assistant
    if path=="/api/assistant/image":return a.images.read(q.get("id","")),"image/png"
    if path=="/api/assistant/effort":
        import nk_basalt
        qa_cfg=app.nk.load_presets().get("qa",{})
        return {"effort":nk_basalt.get_effort(qa_cfg,kit=a.kit),"options":list(nk_basalt.EFFORTS)},"application/json; charset=utf-8"
    if path=="/api/assistant/studio/state":return a.studio.state(q),"application/json; charset=utf-8"
    if path=="/api/assistant/projects":return a.index(), "application/json; charset=utf-8"
    if path=="/api/assistant/studio/projects":return __import__("nk_studio_series").projects(a.studio,q),"application/json; charset=utf-8"
    if path=="/api/assistant/studio/story":return __import__("nk_studio_series").story(a.studio,q),"application/json; charset=utf-8"
    if path=="/api/assistant/studio/project":return __import__("nk_studio_series").project_state(a.studio,q),"application/json; charset=utf-8"
    if path=="/api/assistant/series/list":return __import__("nk_series").listing(a),"application/json; charset=utf-8"
    if path=="/api/assistant/series/state":return __import__("nk_series").state(a,q),"application/json; charset=utf-8"
    if path=="/api/assistant/series/file":
        import nk_series
        name=q.get("name","")
        if name not in nk_series.FILES.values():raise ValueError("내려받을 수 없는 파일입니다.")
        return (a.kit/name).read_bytes(),"text/markdown; charset=utf-8"
    if path=="/api/assistant/state":return a.state(q.get("project","")), "application/json; charset=utf-8"
    if path=="/api/assistant/download":
        p=a.load(q.get("project",""));e=a.episode(p,q.get("episode",""))
        file=q.get("file","")
        if not any(file in x["files"] for x in e["exports"]):raise ValueError("내보낸 파일이 아닙니다.")
        fp=(a.kit/file).resolve()
        if not fp.is_relative_to((a.kit/"episodes").resolve()) or not fp.is_file():raise ValueError("파일이 없습니다.")
        return fp.read_bytes(),mimetypes.guess_type(fp.name)[0] or "application/octet-stream"
    raise ValueError("없는 비서 API입니다.")

def post(app,path,b):
    a=app.assistant
    if path=="/api/assistant/delete-preview":return __import__("nk_assistant_delete").preview(a,b)
    if path=="/api/assistant/effort":
        import nk_basalt
        eff=nk_basalt.set_effort(b.get("effort"),kit=a.kit)
        return {"ok":True,"effort":eff}
    if path=="/api/assistant/delete":return __import__("nk_assistant_delete").delete(a,b)
    if path=="/api/assistant/upload":return a.images.upload(b)
    if path=="/api/assistant/studio/upload":return a.studio.upload(b)
    if path=="/api/assistant/studio/task":return __import__("nk_studio_tasks").action(a.studio,b)
    if path=="/api/assistant/studio/delete-preview":return __import__("nk_studio_delete").preview(a.studio,b)
    if path=="/api/assistant/studio/delete":return __import__("nk_studio_delete").delete(a.studio,b)
    if path=="/api/assistant/studio/cut-delete-preview":return __import__("nk_studio_delete").cut_preview(a.studio,b)
    if path=="/api/assistant/studio/cut-delete":return __import__("nk_studio_delete").cut_delete(a.studio,b)
    if path=="/api/assistant/studio/charref":return __import__("nk_studio_charref").action(a.studio,b)
    if path=="/api/assistant/studio/new":return a.studio.new(b)
    if path=="/api/assistant/studio/project-new":return __import__("nk_studio_series").project_new(a.studio,b)
    if path=="/api/assistant/studio/project-start":return __import__("nk_studio_series").project_start(a.studio,b)
    if path in ("/api/assistant/studio/project-rename","/api/assistant/studio/project-delete-preview","/api/assistant/studio/project-delete"):
        return getattr(__import__("nk_studio_series"),path.rsplit("/",1)[1].replace("-","_"))(a.studio,b)
    if path=="/api/assistant/studio/story-refresh":return __import__("nk_studio_series").story_refresh(a.studio,b)
    if path=="/api/assistant/studio/project-options":return __import__("nk_studio_series").project_options(a.studio,b)
    if path=="/api/assistant/studio/project-bible":return __import__("nk_studio_series").project_bible(a.studio,b)
    if path=="/api/assistant/studio/chat":return a.studio.chat(b)
    if path=="/api/assistant/studio/apply":return a.studio.apply(b)
    if path.startswith("/api/assistant/series/"):
        import nk_series
        fn={"new":nk_series.new,"mode":nk_series.set_mode,"episode":nk_series.add_episode,"add-character":nk_series.add_character,
            "remove-character":nk_series.remove_character,"approve":nk_series.approve,"format":nk_series.set_format,
            "request":nk_series.build,"save":nk_series.save,"local":nk_series.local,"make":nk_series.make}.get(path.rsplit("/",1)[1])
        if fn:return fn(a,b)
    if path=="/api/assistant/create":return a.create(b)
    if path=="/api/assistant/import":return a.import_episode(b)
    if path=="/api/assistant/chat":return a.chat(b)
    if path=="/api/assistant/action":return a.action(b)
    raise ValueError("없는 비서 API입니다.")


def studio_page(html):
    html=html.replace("</head>",'<link rel="stylesheet" href="/studio-assistant.css"><link rel="stylesheet" href="/series-helper.css"><link rel="stylesheet" href="/studio-ui.css"></head>',1)
    html=html.replace("</header>",'<button id="series-helper-toggle">📖 연재 도우미</button><button id="studio-assistant-toggle">✦ 비서</button></header>',1)
    return html.replace("</body>",'<script src="/studio-assistant.js"></script><script src="/series-helper.js"></script><script src="/studio-ui.js"></script></body>',1)
