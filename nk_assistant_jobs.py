"""Isolated adapter from assistant snapshots to the upstream Anima/lettering engine."""
from __future__ import annotations
import copy, json, os, re, shutil, zipfile
from pathlib import Path
from types import SimpleNamespace
import yaml
from nk_assistant import atomic, flat

def prepare(nk, kit, ep):
    import nk_plan, nk_webtoon as W
    if not re.fullmatch(r"asr_[0-9a-f]{12}", ep): raise ValueError("Invalid assistant run")
    kit=Path(kit).resolve(); d=kit/"episodes"/ep
    if not (d/".assistant-run").is_file(): raise ValueError("Not an assistant snapshot")
    job=json.loads((d/"assistant-job.json").read_text(encoding="utf-8"))
    chars=d/"characters";chars.mkdir(exist_ok=True)
    info={}
    for c in job["profile"]["characters"]:
        key=c["key"]
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,23}",key):raise ValueError("Invalid character key")
        info[key]={"name":key,"name_ko":c["name"],"trigger":key,"tags_short":c["tags"],
                   "tags_full":c["tags"],"anima":c["anima"],"personality":c["personality"],
                   "qa_desc":c["appearance"],"anima_face_pass":False}
        (chars/(key+".yaml")).write_text(yaml.safe_dump(info[key],allow_unicode=True),encoding="utf-8")
    plan=copy.deepcopy(job["episode"]["plan"])
    plan.update(cast={k:k for k in info},pose3d="capsule",letter="v2",auto_retry=False,
                anima_tags=nk_plan.ANIMA_DEFAULTS["anima_tags"]+", "+job["profile"]["style"])
    conti,notes=nk_plan.compile_plan(plan,info,str(kit))
    # A fresh candidate must have a new seed, but resume must keep its original seed.
    seed=int(ep[4:12],16)
    for i,c in enumerate(flat(conti),1):c["seed"]=seed+i
    if job["profile"]["format"]=="strip":
        W._flatten_pages(nk,conti)
        conti["format"]="strip"
        for c in conti["cuts"]:
            c.pop("rect",None);c.pop("page",None);c["size"]="832x1216"
        conti.pop("pages",None)
    (d/"plan.yaml").write_text(yaml.safe_dump(plan,allow_unicode=True),encoding="utf-8")
    (d/"conti.yaml").write_text(yaml.safe_dump(conti,allow_unicode=True),encoding="utf-8")
    (d/"cover.yaml").write_text("enabled: false\n",encoding="utf-8")
    (d/"compile-notes.json").write_text(json.dumps(notes,ensure_ascii=False),encoding="utf-8")
    return job,d,chars

def run(nk,kit,args):
    import nk_auto, nk_webtoon as W
    kit=Path(kit).resolve()
    job,d,chars=prepare(nk,kit,args.ep)
    saved={k:os.environ.get(k) for k in ("NK_CHARS","NK_COMFY_SERVER")}
    os.environ["NK_CHARS"]=str(chars)
    if job.get("server"):os.environ["NK_COMFY_SERVER"]=job["server"]
    try:
        atomic(d/"assistant-progress.json",{"status":"running"})
        cuts=d/"cuts";cuts.mkdir(exist_ok=True)
        if job["kind"]=="export":
            for cid in job["cuts"]:
                src=(kit/job["episode"]["images"][str(cid)]["file"]).resolve()
                if not src.is_relative_to(kit/"episodes") or not src.is_file():raise ValueError("Accepted image is missing")
                shutil.copyfile(src,cuts/f"cut{cid:02d}.png")
            W.letter(nk,str(kit),SimpleNamespace(ep=args.ep,style=None))
            out=d/"out"
            if job["profile"]["format"]=="strip":
                from PIL import Image
                pages=[Image.open(f).convert("RGB") for f in sorted(out.glob(args.ep+"_*.png"))]
                if pages:
                    pages[0].save(out/"book.pdf",save_all=True,append_images=pages[1:],resolution=120)
                    for im in pages:im.close()
            files=sorted([f for f in out.iterdir() if f.suffix in (".png",".pdf")])
            if not files:raise ValueError("No exported files")
            archive=out/"comic.zip"
            with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
                for f in files:z.write(f,f.name)
            files.append(archive)
        else:
            conti=W.load_conti(nk,str(kit),args.ep)
            conti["cuts"]=[c for c in conti["cuts"] if int(c["id"]) in job["cuts"]]
            if len(conti["cuts"])!=len(job["cuts"]):raise ValueError("Snapshot cuts do not match")
            rec={}
            rc=nk_auto.step_make_anima(nk,str(kit),W,SimpleNamespace(ep=args.ep,dry=False),conti,rec)
            files=[cuts/f"cut{i:02d}.png" for i in job["cuts"]]
            from PIL import Image
            for f in files:
                with Image.open(f) as im:im.verify()
            if rc:raise ValueError("Anima generation failed: "+str(rec.get("notes",rc)))
        atomic(d/"assistant-result.json",{"status":"done","files":[f.relative_to(kit).as_posix() for f in files]})
    except BaseException as ex:
        atomic(d/"assistant-result.json",{"status":"failed","error":str(ex)[:1200]})
        raise
    finally:
        for k,v in saved.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v

