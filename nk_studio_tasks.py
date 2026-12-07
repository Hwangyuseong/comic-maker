"""Native work registration and queue-backed task cards. No synthetic progress."""
import hashlib,json,os,sys,time
from pathlib import Path
from types import SimpleNamespace
import yaml
from nk_assistant import atomic,read_json,uid,now,clone,valid_id
import nk_studio_contract as contract

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write_owned(studio,d,p,value):
    p=Path(p);before=p.read_text(encoding="utf-8") if p.exists() else None
    p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.tmp');tmp.write_text(value,encoding='utf-8');os.replace(tmp,p)
    d.setdefault('owned',[]).append({'path':str(p.resolve()),'before':before,'after':sha(p),'conversation':d['conversation']})

# Tested "C" setting (2026-11-11): weak adapter reference next to the style text.
WEAK_REF={'assistant_ref_strength':0.6,'assistant_ref_guidance':2.0}
def set_reference(doc,mode,refs,style_ref):
    """Write the reference keys of plan/conti. character = full reference; style + style_ref = weak reference."""
    use=bool(refs) and (mode=='character' or (mode=='style' and bool(style_ref)))
    doc['assistant_reference_mode']=mode
    for k in ('assistant_refs','assistant_style_ref',*WEAK_REF):doc.pop(k,None)
    if use:
        doc['assistant_refs']=list(refs)
        if mode=='style':doc.update(WEAK_REF,assistant_style_ref=True)
    return use

def register_work(s,rid,ep,q,refs,d,inherit=None):
    import nk_plan,nk_webtoon as W
    folder=Path(s.app.ep_dir(ep,rid));info={};cast={}
    inherit=inherit or {};kept=inherit.get('cast') or {};reuse=set()
    q=dict(q,characters=contract.characters(s.a,q['characters']))
    # A next episode keeps the series' style tags verbatim, so only the new plan text is checked.
    contract.validate_plan(q['plan'],'lineart' if inherit.get('anima_tags') else q['style'])
    for ch in q['characters']:
        key=ch['key'];old=s.a.kit/'characters'/(str(kept.get(key))+'.yaml')
        if key in kept and old.is_file():
            # Same character file as the earlier episode: its locked reference picture comes along.
            cast[key]=kept[key];info[key]=yaml.safe_load(old.read_text(encoding='utf-8'));reuse.add(key);continue
        name=ep+'_'+key;cast[key]=name
        info[key]=contract.char_file(ch,name)
    plan=clone(q['plan']);plan.update(title=q['title'],cast=cast,pose3d='capsule',letter='v2',auto_retry=False,anima_tags=inherit.get('anima_tags') or contract.style_tags(q['style']))
    mode=q.get('reference_mode','character');ids=[x['id'] for x in refs]
    set_reference(plan,mode,ids,q.get('style_ref'))
    conti,notes=nk_plan.compile_plan(plan,info,str(s.a.kit))
    if set_reference(conti,mode,ids,q.get('style_ref')):conti['duo_split']='off'
    if q['format']=='strip':
        W._flatten_pages(s.app.nk,conti);conti['format']='strip';conti.pop('pages',None)
        for cut in conti['cuts']:cut.pop('rect',None);cut.pop('page',None);cut['size']='832x1216'
    # Validate and compile before touching any existing authoring file.
    for key,ch in info.items():
        if key not in reuse:write_owned(s,d,s.a.kit/'characters'/(cast[key]+'.yaml'),yaml.safe_dump(ch,allow_unicode=True))
    prior=folder/'assistant-settings.yaml';prior=(yaml.safe_load(prior.read_text(encoding='utf-8')) or {}) if prior.exists() else {}
    settings={'source':q['source'],'mode':q['mode'],'style':q['style'],'format':q['format'],'reference_mode':mode,'style_ref':bool(conti.get('assistant_style_ref')),'references':refs}
    settings.update({k:prior[k] for k in ('series','episode_no') if k in prior});settings.update(inherit.get('settings') or {})
    for name,value in [('plan.yaml',plan),('conti.yaml',conti),('cover.yaml',{'enabled':False}),('assistant-settings.yaml',settings)]:
        write_owned(s,d,folder/name,yaml.safe_dump(value,allow_unicode=True,sort_keys=False))

def repair_work(s,rid,ep,q,d):
    """Merge a validated single-cut correction; retain unrelated native settings."""
    import nk_plan
    from nk_assistant import flat
    q=dict(contract.validate_repair(s,rid,ep,q,[q['cut']]),style_ref=bool(q.get('style_ref')),refs=q.get('refs') or [])
    plan,_,settings=contract.load_authoring(s,rid,ep)
    folder=Path(s.app.ep_dir(ep,rid));conti=yaml.safe_load((folder/'conti.yaml').read_text(encoding='utf-8'))
    info={key:yaml.safe_load((s.a.kit/'characters'/(name+'.yaml')).read_text(encoding='utf-8')) for key,name in plan['cast'].items()}
    for ch in q['characters']:info[ch['key']].update(contract.char_file(ch,plan['cast'][ch['key']]))
    flat(plan)[q['cut']-1].update(q['scene'])
    mode=q['reference_mode']
    if mode!='keep':
        settings['reference_mode']=mode
        wants=mode=='character' or (mode=='style' and bool(q.get('style_ref')))
        # Images attached with this request replace the stored references (works may start without any).
        if q.get('refs') and mode in ('character','style'):settings['references']=[{'id':x['id'],'name':x.get('name','')} for x in q['refs']][:3]
        refs=[x['id'] for x in settings.get('references',[])]
        if wants and not refs and mode=='character':raise ValueError('참조할 인물 이미지가 없습니다. 이미지를 첨부해서 다시 요청해 주세요.')
        if wants and refs:
            from nk_studio_reference import preflight
            preflight(s.app.nk.load_presets())
        set_reference(plan,mode,refs,q.get('style_ref'))
        settings['style_ref']=set_reference(conti,mode,refs,q.get('style_ref')) and mode=='style'
        if conti.get('assistant_refs'):conti['duo_split']='off'
    if q['style']:
        settings['style']=q['style'];plan['anima_tags']=conti['anima_tags']=contract.style_tags(q['style'])
    compiled,_=nk_plan.compile_plan(plan,info,str(s.a.kit))
    replacement=next(c for pg in compiled['pages'] for c in pg['cuts'] if c['id']==q['cut'])
    # 컷 wear는 conti의 world.wear로 그려질 때 적용된다. 계획표만 고치면 옷이 바뀌지 않으므로 다시 compile한 목록을 옮긴다.
    # (같은 장소 다음 컷이 앞 컷 옷을 이어 입는 범위도 함께 다시 계산된 값)
    conti.setdefault('world',{})['wear']=compiled.get('world',{}).get('wear') or []
    groups=[pg['cuts'] for pg in conti['pages']] if conti.get('format')=='page' else [conti['cuts']]
    for cuts in groups:
        for old in cuts:
            if old['id']==q['cut']:
                # Preserve layout/size and user controls, replace authored scene fields.
                for key in ('scene','shot','angle','loc','cast','char','anima_act','text'):
                    if key in replacement:old[key]=replacement[key]
                    else:old.pop(key,None)
    for ch in q['characters']:
        write_owned(s,d,s.a.kit/'characters'/(plan['cast'][ch['key']]+'.yaml'),yaml.safe_dump(info[ch['key']],allow_unicode=True))
    for name,value in [('plan.yaml',plan),('conti.yaml',conti),('assistant-settings.yaml',settings)]:
        write_owned(s,d,folder/name,yaml.safe_dump(value,allow_unicode=True,sort_keys=False))

def task_folder(app,rid,ep,tid):
    valid_id(tid);return Path(app.ep_dir(ep,rid))/'.assistant'/'tasks'/tid

def record_task(s,rid,ep,d,q,args,note,cuts,extra=None):
    tid=uid('task_');folder=task_folder(s.app,rid,ep,tid);folder.mkdir(parents=True)
    task={'id':tid,'conversation':d['conversation'],'kind':q['kind'],'cuts':cuts,'label':note,'created':now(),'created_s':time.time(),'status':'submitting','args':args,'signature':s.signature(rid,ep)}
    task.update(extra or {})
    atomic(folder/'task.json',task)
    d.setdefault('tasks',[]).append(task)
    _,_,session=s.target({'root':rid,'ep':ep});atomic(session,d)
    try:task['job']=s.app.add_job(['ep','studio-job',ep,tid],note,rid)
    except Exception:
        task['status']='failed';atomic(folder/'task.json',task);raise
    task['status']='queued';atomic(folder/'task.json',task);atomic(session,d);return task

def task_states(app,rid,ep,tasks):
    out=[];base=Path(app.base(rid));box=base/('_remote' if str(rid)=='0' else '_nk')
    runner=app.runner_status() if hasattr(app,'runner_status') and str(rid)=='0' else {}
    if str(rid)!='0' and getattr(app,'priv',None):runner=app.priv.state() if str(getattr(app.priv,'cur_root',''))==str(rid) else {}
    for item in tasks:
        t=clone(item);f=task_folder(app,rid,ep,t['id']);t.update(read_json(f/'task.json',{}));state=read_json(f/'state.json',{})
        job=t.get('job','');jid=job[:-5] if job.endswith('.json') else job
        result=read_json(box/'done'/(jid+'.result.json'),{})
        queued=next((x for x in ('inbox','queue','held','paused') if (box/x/job).is_file()),None) if job else None
        running=str(runner.get('job','')) in (jid,job) and bool(jid)
        if state.get('status') in ('done','failed','cancelled'):t.update(state)
        elif result:
            t.update(status='done' if result.get('rc')==0 else 'failed',error=result.get('error') or ('작업이 중단됐습니다.' if result.get('rc') else ''),elapsed_s=result.get('secs',0))
        elif running:
            t.update(state);t.update(status='running',elapsed_s=runner.get('elapsed_s') or int(time.time()-state.get('started',time.time())))
        elif queued:
            t['status']='paused' if queued=='paused' else 'queued';t['elapsed_s']=int(time.time()-t.get('created_s',time.time()))
        elif state.get('status')=='running':t.update(status='failed',error='실행기가 중단됐습니다. 다시 시도할 수 있습니다.')
        elif time.time()-t.get('created_s',time.time())>10:t.update(status='failed',error='작업 접수 기록을 찾을 수 없습니다. 다시 시도해 주세요.')
        if t.get('kind')=='charsheet':
            sheets=Path(app.ep_dir(ep,rid))/'.assistant'/'charsheet'
            t['images']=[str(p.relative_to(base)).replace('\\','/') for k in t.get('chars',[]) for p in sorted((sheets/k).glob('cand_*.png'))] if t['status']=='done' else []
        else:
            t['images']=[str(p.relative_to(base)).replace('\\','/') for p in (Path(app.ep_dir(ep,rid))/'cuts').glob('cut*.png') if not t.get('cuts') or int(p.stem[3:]) in t['cuts']] if t['status']=='done' else []
        out.append(t)
    return out

def file_inventory(folder):
    return {str(p.resolve()):sha(p) for p in Path(folder).rglob('*') if p.is_file() and '.assistant' not in p.relative_to(folder).parts}

def run(nk,kit,args):
    import nk_webtoon as W,nk_auto
    root=Path(os.environ.get('NK_HOME') or kit).resolve();folder=root/'episodes'/valid_id(args.ep);tf=folder/'.assistant'/'tasks'/valid_id(args.task)
    task=read_json(tf/'task.json')
    if not task:raise ValueError('접수된 작업을 찾을 수 없습니다.')
    command=task['args']
    if command[:2] not in (['ep','studio-job'],['ep','studio-charsheet'],['ep','fix'],['ep','cands'],['ep','letter']) or command[2]!=args.ep:raise ValueError('허용되지 않은 작업입니다.')
    before=file_inventory(folder);atomic(tf/'before.json',before)
    start=time.time();atomic(tf/'state.json',{'status':'running','started':start,'stage':'생성 준비' if task['kind']!='letter' else '페이지 조립'})
    trace={'prompts':[],'uploads':[],'outputs':[]};original=nk.Comfy
    def persist():atomic(tf/'trace.json',trace)
    class TrackedComfy(original):
        def upload_input(self,path,name,subfolder):
            v=super().upload_input(path,name,subfolder);trace['uploads'].append(v);persist();return v
        def queue(self,graph,raw=False):
            pid=super().queue(graph,raw=raw);trace['prompts'].append({'server':self.base,'id':pid});persist()
            atomic(tf/'state.json',{'status':'running','started':start,'stage':'이미지 생성','prompt':pid});return pid
        def wait(self,pid,*a,**kw):
            out=super().wait(pid,*a,**kw)
            for node in out.values():
                if isinstance(node,dict):trace['outputs'].extend(node.get('images',[]))
            persist();return out
    original_upload=W._upload_input
    def tracked_upload(*a,**kw):
        result=original_upload(*a,**kw);trace['uploads'].append(result);persist();return result
    W._upload_input=tracked_upload
    nk.Comfy=TrackedComfy
    try:
        if command[:2]==['ep','studio-charsheet']:
            import nk_studio_charref
            atomic(tf/'state.json',{'status':'running','started':start,'stage':'인물 기준 그림 후보 생성'})
            nk_studio_charref.generate(nk,kit,args.ep,folder,task.get('chars',[]))
        elif command[:2]==['ep','studio-job']:
            conti=W.load_conti(nk,str(kit),args.ep);conti['cuts']=[c for c in conti['cuts'] if int(c['id']) in task['cuts']]
            if not conti['cuts']:raise ValueError('생성할 컷이 없습니다.')
            rec={};rc=nk_auto.step_make_anima(nk,str(kit),W,SimpleNamespace(ep=args.ep,dry=False),conti,rec)
            if rc:raise ValueError('이미지 생성에 실패했습니다: '+str(rec.get('notes',rc)))
            from PIL import Image
            for cid in task['cuts']:
                with Image.open(folder/'cuts'/f'cut{cid:02d}.png') as im:im.verify()
        else:
            argv=sys.argv;sys.argv=[argv[0]]+command;whole=nk_auto.run
            if command[:2]==['ep','fix']:
                # Upstream 'fix' redraws the cut and then reruns every later stage for the whole episode.
                # In a long episode drawn a few cuts at a time that drew all 60 missing cuts. Draw the asked cut only.
                def one_cut(nk_,kit_,ns):
                    cid=int(command[3]);conti=W.load_conti(nk,str(kit),args.ep);conti['cuts']=[c for c in conti['cuts'] if int(c['id'])==cid]
                    rec={};rc=nk_auto.step_make_anima(nk,str(kit),W,SimpleNamespace(ep=args.ep,dry=False),conti,rec)
                    if rc:raise ValueError('이미지 생성에 실패했습니다: '+str(rec.get('notes',rc)))
                nk_auto.run=one_cut
            try:nk.main()
            finally:sys.argv=argv;nk_auto.run=whole
        atomic(tf/'state.json',{'status':'done','stage':'완료','elapsed_s':int(time.time()-start)})
    except BaseException as ex:
        atomic(tf/'state.json',{'status':'failed','error':str(ex)[:800],'elapsed_s':int(time.time()-start)});raise
    finally:
        nk.Comfy=original;W._upload_input=original_upload
        assets=read_json(folder/'.assistant'/'assets.json',{'uploads':[],'outputs':[]})
        assets['uploads']=list(set(assets['uploads']+trace['uploads']))
        assets['outputs']+=trace['outputs'];atomic(folder/'.assistant'/'assets.json',assets)
        after=file_inventory(folder)
        atomic(tf/'produced.json',[{'path':p,'after':h,'new':p not in before} for p,h in after.items() if before.get(p)!=h])


def action(s,b):
    rid,ep,fp=s.target(b)
    with s.a.lock:
        d=s.read(fp);task=next((t for t in d['tasks'] if t['id']==b.get('task')),None)
        if not task:raise ValueError('작업을 찾을 수 없습니다.')
        state=next(t for t in task_states(s.app,rid,ep,[task]));act=b.get('action')
        if act in ('pause','cancel') and state['status']=='queued':
            s.app.cancel(task['job'],rid)
            if act=='cancel':
                s.app.delete_job(task['job'],rid);atomic(task_folder(s.app,rid,ep,task['id'])/'state.json',{'status':'cancelled','stage':'취소됨'})
        elif act=='cancel' and state['status']=='paused':
            s.app.delete_job(task['job'],rid);atomic(task_folder(s.app,rid,ep,task['id'])/'state.json',{'status':'cancelled','stage':'취소됨'})
        elif act=='resume' and state['status']=='paused':task['job']=s.app.resume_job(task['job'],rid)
        elif act=='retry' and state['status'] in ('failed','cancelled'):
            if any(t['status'] in ('queued','running','submitting','paused') for t in task_states(s.app,rid,ep,d['tasks'])):raise ValueError('이 작품의 다른 작업이 진행 중입니다.')
            if task['signature']!=s.signature(rid,ep):raise ValueError('콘티가 변경됐습니다. 현재 컷에 대해 다시 요청해 주세요.')
            record_task(s,rid,ep,d,{'kind':task['kind']},task['args'],task['label'],task['cuts'])
        else:raise ValueError('작업 상태가 바뀌었습니다. 카드를 다시 확인해 주세요.')
        atomic(task_folder(s.app,rid,ep,task['id'])/'task.json',task)
        atomic(fp,d);return {'ok':True}
