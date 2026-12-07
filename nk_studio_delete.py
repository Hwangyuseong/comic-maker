"""Previewed, hash-checked removal of app-owned records. Never global log clearing."""
import hashlib,json,os,re,time,urllib.request
from pathlib import Path
from nk_assistant import atomic,read_json,digest,clone
from nk_studio_tasks import sha,task_folder,task_states
SCOPES={'chat','chat_assets','history','work'}
COMFY=Path('C:/AI/ComfyUI');OUTPUTS=Path('C:/AI/output')

def _owner(name,eps):
    # 'styletest_c' must not claim 'styletest_c_man_animamake': the longest matching work wins.
    hits=[e for e in eps if name==e or name.startswith(e+'_')]
    return max(hits,key=len) if hits else None

def generator_leftovers(base,ep,comfy=None,outputs=None):
    """Copies the image server keeps outside the work folder: output/nk/<ep>_<step>/, uploaded pose/mask inputs, reference uploads."""
    comfy=comfy or COMFY;outputs=outputs or OUTPUTS
    eps={p.name for p in (base/'episodes').iterdir() if p.is_dir()}|{ep};out=set()
    for d in (outputs/'nk').glob(ep+'_*'):
        if d.is_dir() and _owner(d.name,eps)==ep:out.update(_files(d))
    for f in (comfy/'input'/'nk_pose').glob('*'+ep+'_*'):
        n=f.name.removeprefix('pose3d_')
        if f.is_file() and re.fullmatch(re.escape(ep)+r'_(?:cut\d+.*|sam_.*|animafix_.*)\.png',n) and _owner(n,eps)==ep:out.add(f)
    out.update(_files(comfy/'input'/'nk_studio'/ep))
    return out

def _files(p):return [x for x in p.rglob('*') if x.is_file()] if p.is_dir() else ([p] if p.is_file() else [])
def _inside(p,roots):
    p=Path(p).resolve()
    if not any(p.is_relative_to(r.resolve()) and p!=r.resolve() for r in roots):raise ValueError('삭제 경로가 관리 범위를 벗어났습니다.')
    return p

def _prune(removed,roots):
    """Remove folders left empty by this delete, never a root itself."""
    stop={Path(r).resolve() for r in roots}
    for p in sorted({Path(x).parent for x in removed},key=lambda x:len(x.parts),reverse=True):
        while p not in stop and any(p.is_relative_to(r) for r in stop) and p.is_dir() and not any(p.iterdir()):
            p.rmdir();p=p.parent

def inventory(s,b):
    rid,ep,fp=s.target(b);scope=b.get('scope')
    if scope not in SCOPES:raise ValueError('삭제 범위를 확인해 주세요.')
    d=s.read(fp);base=Path(s.app.base(rid)).resolve();folder=base/'episodes'/ep if ep else None
    if str(fp) in s.active:raise ValueError('비서 답변이 끝난 뒤 삭제해 주세요.')
    tasks=task_states(s.app,rid,ep,d['tasks'])
    if any(t['status'] in ('queued','running','submitting','paused') for t in tasks):raise ValueError('진행·대기 작업이 있습니다. 작업을 끝내거나 취소한 뒤 삭제해 주세요.')
    if scope in ('work','history','chat_assets') and not ep:raise ValueError('삭제할 작품을 선택해 주세요.')
    current=s.app.current() if hasattr(s.app,'current') else None
    if current and str(current[1])==rid and ep in current[2].get('args',[]):raise ValueError('이 작품이 실행 중이어서 삭제할 수 없습니다.')
    roots=[s.a.kit,base];comfy=COMFY;outputs=OUTPUTS
    roots += [comfy/'input',comfy/'temp',outputs]
    remove=set();restore={};kept=[];prompts=[];taskids=set()
    chosen=tasks if scope in ('work','history') else [t for t in tasks if t.get('conversation')==d['conversation']] if scope=='chat_assets' else []
    if scope=='work':
        remove.update(_files(folder));remove.update(_files(fp))
        # Native generator run products use episode-prefixed directories.
        for child in (base/'runs').glob(ep+'*'):
            if child.name==ep or child.name.startswith(ep+'_'):remove.update(_files(child))
        remove.update(generator_leftovers(base,ep,comfy,outputs))
        # The hidden test-work list names this work; drop only its line.
        tests=base/'episodes'/'_tests.txt'
        if tests.is_file():
            lines=tests.read_text(encoding='utf-8').splitlines()
            clean=[l for l in lines if l.split('#')[0].strip()!=ep]
            if len(clean)!=len(lines):restore[tests]=''.join(l+'\n' for l in clean)
    if scope=='work':
        assets=read_json(folder/'.assistant'/'assets.json',{})
        for o in assets.get('outputs',[]):
            if o.get('type') in ('output','temp'):
                target=(outputs if o['type']=='output' else comfy/'temp')/o.get('subfolder','')/o.get('filename','')
                remove.update(_files(_inside(target,roots)))
    for t in chosen:
        tf=task_folder(s.app,rid,ep,t['id']);remove.update(_files(tf));taskids.add(t['id'])
        tr=read_json(tf/'trace.json',{});prompts+=tr.get('prompts',[])
        for upload in tr.get('uploads',[]):
            p=_inside(comfy/'input'/upload,[comfy/'input'])
            # A reference may be reused by a later task. Do not remove shared inputs.
            shared=any(upload in read_json(other,{}).get('uploads',[]) for other in (base/'episodes').glob('*/.assistant/tasks/*/trace.json') if other.parent.name not in {x['id'] for x in chosen})
            if shared:kept.append(str(p))
            else:remove.update(_files(p))
        if scope in ('work','chat_assets'):
            for o in tr.get('outputs',[]):
                if o.get('type') not in ('output','temp'):continue
                target=(outputs if o['type']=='output' else comfy/'temp')/o.get('subfolder','')/o.get('filename','')
                remove.update(_files(_inside(target,roots)))
            for it in read_json(tf/'produced.json',[]):
                p=_inside(it['path'],roots)
                if not p.exists():continue
                if scope=='work' or (it.get('new') and sha(p)==it['after']):remove.add(p)
                else:kept.append(str(p))
    if scope in ('work','chat_assets'):
        for it in reversed(d['owned']):
            if scope=='chat_assets' and it.get('conversation')!=d['conversation']:continue
            p=_inside(it['path'],[s.a.kit,base])
            if not p.is_file():continue
            if scope=='chat_assets' and sha(p)!=it['after']:kept.append(str(p));continue
            # Character definitions might now be used by another work.
            if p.parent==s.a.kit/'characters':
                shared=any(p.stem in x.read_text(encoding='utf-8',errors='replace') for x in (base/'episodes').glob('*/plan.yaml') if x.parent!=folder)
                if shared:kept.append(str(p));continue
            if scope=='chat_assets' and it['before'] is not None:restore[p]=it['before']
            else:remove.add(p)
    if scope=='chat_assets' and chosen and len(chosen)==len(tasks):
        remove.update(_files(folder/'.assistant'/'reference.png'))
        remove.update(_files(folder/'.assistant'/'assets.json'))
    # Discover all queue records linked to the work, including jobs invoked from original controls.
    box=base/('_remote' if rid=='0' else '_nk');jobnames={t.get('job','')[:-5] for t in chosen if t.get('job','').endswith('.json')}
    if scope in ('work','history','chat_assets'):
        for sub in ('inbox','queue','held','paused','done'):
            for p in (box/sub).glob('*.json'):
                data=read_json(p,{})
                if ep in data.get('args',[]) and scope in ('work','history'):
                    if sub in ('inbox','queue','held','paused'):raise ValueError('이 작품의 대기 작업이 있습니다. 먼저 작업을 취소해 주세요.')
                    name=p.name.removesuffix('.job.json').removesuffix('.result.json').removesuffix('.json');jobnames.add(name)
        for jid in jobnames:
            for p in [box/'done'/(jid+'.job.json'),box/'done'/(jid+'.result.json'),box/'logs'/(jid+'.log'),box/('KILL_'+jid)]:remove.update(_files(p))
    # Attachment files are content-addressed and may be shared. Reference scan excludes records being removed.
    imageids=set(d.get('uploads',[]))|{x['id'] for m in d.get('messages',[]) for x in m.get('attachments',[])}
    if scope in ('chat','chat_assets','work'):
        for ident in imageids:
            shared=False
            # Locked character images are referenced from character files, which other works may share.
            for other in list(s.a.home.glob('*.json'))+list((base/'episodes').glob('*/**/*.yaml'))+list((s.a.kit/'characters').glob('*.yaml')):
                if other==fp or other in remove or other in restore:continue
                if ident in other.read_text(encoding='utf-8',errors='replace'):shared=True;break
            if not shared:remove.update(_files(s.a.images.folder/(ident+'.png') if hasattr(s.a.images,'folder') else s.a.home/'images'/(ident+'.png')))
    # Review labels contain the work ID and user notes; remove only matching rows.
    if scope=='work' and rid=='0':
        labelpath=s.a.kit/'_labels'/'labels.json'
        if labelpath.is_file():
            labels=read_json(labelpath,{})
            clean={k:v for k,v in labels.items() if v.get('ep')!=ep}
            if clean!=labels:restore[labelpath]=json.dumps(clean,ensure_ascii=False,indent=2)
        log=s.a.kit/'_labels'/'labels_log.jsonl'
        if log.is_file():
            lines=log.read_text(encoding='utf-8').splitlines();clean=[]
            for line in lines:
                if line.strip() and json.loads(line).get('ep')!=ep:clean.append(line)
            if len(clean)!=len(lines):restore[log]='\n'.join(clean)+('\n' if clean else '')
    # Delete mapped thumbnail caches; new thumbs always carry a source sidecar.
    for source in (base/'runs'/'_thumbs').glob('*.source.json'):
        origin=read_json(source,{}).get('source')
        if origin and Path(origin).resolve() in {p.resolve() for p in remove}:
            remove.add(source);remove.update(_files(source.with_name(source.name.replace('.source.json','.jpg'))))
    remove={_inside(p,roots) for p in remove};restore={_inside(p,roots):v for p,v in restore.items() if p not in remove}
    records=[{'path':str(p),'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(remove|set(restore)|({fp} if fp.exists() else set()),key=str)]
    token=digest({'records':records,'session':read_json(fp,{}),'scope':scope,'restore':{str(k):v for k,v in restore.items()},'prompts':prompts})
    return {'rid':rid,'ep':ep,'fp':fp,'d':d,'scope':scope,'roots':[s.a.kit,base,base/'episodes',base/'runs',comfy/'input',comfy/'input'/'nk_pose',comfy/'input'/'nk_studio',comfy/'temp',outputs,outputs/'nk'],'remove':remove,'restore':restore,'records':records,'token':token,'kept':sorted(set(kept)),'prompts':prompts,'taskids':taskids,'folder':folder}

def preview(s,b):
    with s.a.lock:
        inv=inventory(s,b)
        labels={'chat':'비서 대화와 사용하지 않는 첨부 삭제. 저장된 설정·결과는 유지합니다.','chat_assets':'현재 대화와 여기서 만든 설정·결과를 삭제합니다. 이후 수정·공유된 항목은 보존합니다.','history':'이 작품의 작업 기록·관련 로그를 삭제합니다. 작품 설정·결과는 유지합니다.','work':'이 작품과 연결된 대화·설정·결과·작업 기록을 삭제합니다.'}
        return {'token':inv['token'],'files':[r['path'] for r in inv['records']],'bytes':sum(r['bytes'] for r in inv['records']),'kept':inv['kept'],'summary':labels[inv['scope']]}

def delete(s,b):
    with s.a.lock:
        inv=inventory(s,b)
        if inv['token']!=b.get('token'):raise ValueError('삭제 대상이 변경됐습니다. 목록을 다시 확인해 주세요.')
        # Clear only this work's completed Comfy prompts, never global history.
        byserver={}
        for x in inv['prompts']:byserver.setdefault(x['server'],[]).append(x['id'])
        for server,ids in byserver.items():
            try:
                req=urllib.request.Request(server+'/history',data=json.dumps({'delete':ids}).encode(),headers={'Content-Type':'application/json'})
                with urllib.request.urlopen(req,timeout=5) as r:r.read()
            except Exception as ex:raise ValueError('생성 서버의 연결 기록을 지우지 못했습니다. 서버를 켠 뒤 다시 삭제해 주세요. 아직 로컬 파일은 삭제하지 않았습니다.') from ex
        for p in inv['remove']:p.unlink(missing_ok=True)
        _prune(inv['remove'],inv['roots'])
        for p,value in inv['restore'].items():p.write_text(value,encoding='utf-8')
        d=inv['d'];scope=inv['scope']
        if scope!='work':
            if scope in ('chat','chat_assets'):
                fresh=s.empty()
                fresh['tasks']=[dict(t,conversation=None) for t in d['tasks'] if t['id'] not in inv['taskids']]
                fresh['owned']=[dict(it,conversation=None,before=None) for it in d['owned'] if scope=='chat' or it.get('conversation')!=d['conversation']]
                d=fresh
            else:
                d['tasks']=[];d['messages']=[m for m in d['messages'] if not m.get('task')]
            atomic(inv['fp'],d)
        if inv['folder']:
            # Empty directories only; no computed recursive delete.
            dirs=[p for p in inv['folder'].rglob('*') if p.is_dir()]
            for p in sorted(dirs,key=lambda p:len(p.parts),reverse=True):
                if not any(p.iterdir()):p.rmdir()
            if scope=='work' and inv['folder'].exists() and not any(inv['folder'].iterdir()):inv['folder'].rmdir()
        return {'ok':True,'deleted':len(inv['remove']),'kept':inv['kept']}

# ------------------------------------------------------------ one cut's pictures (cut card delete)
CUT_SCOPES={'image':'현재 컷 그림','cands':'후보 그림','all':'현재 그림·후보·이전 버전·자세 안내 그림'}

def _busy(s,rid,ep,base):
    _,_,fp=s.target({'root':rid,'ep':ep});d=s.read(fp)
    if any(t['status'] in ('queued','running','submitting','paused') for t in task_states(s.app,rid,ep,d['tasks'])):raise ValueError('이 작품의 비서 작업이 진행·대기 중입니다. 끝나거나 취소한 뒤 삭제해 주세요.')
    current=s.app.current() if hasattr(s.app,'current') else None
    if current and str(current[1])==rid and ep in current[2].get('args',[]):raise ValueError('이 작품을 그리는 중이어서 삭제할 수 없습니다.')
    box=base/('_remote' if rid=='0' else '_nk')
    for sub in ('inbox','queue','held','paused'):
        for p in (box/sub).glob('*.json'):
            if ep in read_json(p,{}).get('args',[]):raise ValueError('이 작품의 대기 작업이 있습니다. 먼저 작업을 취소해 주세요.')

def cut_inventory(s,b):
    rid,ep,_=s.target(b);scope=b.get('scope')
    if not ep:raise ValueError('작품을 선택해 주세요.')
    if scope not in CUT_SCOPES:raise ValueError('삭제 범위를 확인해 주세요.')
    cid=b.get('cut')
    if type(cid)!=int:raise ValueError('삭제할 컷을 확인해 주세요.')
    if cid not in {c['id'] for c in s.app.episode(ep,rid)['cuts']}:raise ValueError('작품에 없는 컷입니다.')
    base=Path(s.app.base(rid)).resolve();folder=base/'episodes'/ep;name='cut%02d'%cid
    _busy(s,rid,ep,base)
    remove=set()
    if scope in ('image','all'):
        # cuts/, cuts_<그림체 입히기>/ ... : the shown picture and its restyled copies. cuts_old is the backup folder.
        for sub in folder.glob('cuts*'):
            if sub.is_dir() and sub.name!='cuts_old':remove.update(_files(sub/(name+'.png')))
    if scope in ('cands','all'):remove.update(_files(folder/'cands'/name))
    if scope=='all':
        remove.update(p for p in (folder/'cuts_old').glob(name+'_*') if p.is_file())
        remove.update(p for p in (folder/'poses').glob(name+'_*') if p.is_file())
    for source in (base/'runs'/'_thumbs').glob('*.source.json'):
        origin=read_json(source,{}).get('source')
        if origin and Path(origin).resolve() in {p.resolve() for p in remove}:
            remove.add(source);remove.update(_files(source.with_name(source.name.replace('.source.json','.jpg'))))
    remove={_inside(p,[base]) for p in remove}
    records=[{'path':str(p),'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(remove,key=str)]
    return {'rid':rid,'ep':ep,'cut':cid,'scope':scope,'folder':folder,'roots':[folder,folder/'cands',base/'runs'/'_thumbs'],'remove':remove,'records':records,
            'token':digest({'records':records,'scope':scope,'cut':cid,'ep':ep,'root':rid}),
            'stale_pages':bool(list(folder.glob('out*/page_*.png'))+list(folder.glob('out*/strip*.png')))}

def cut_preview(s,b):
    with s.a.lock:
        inv=cut_inventory(s,b)
        if not inv['records']:raise ValueError('이 범위에는 지울 그림이 없습니다.')
        note=' 완성된 쪽 그림(PDF 포함)에는 예전 컷이 남아 있습니다. 다시 그린 뒤 \'말풍선 다시\'로 새로 조립해 주세요.' if inv['stale_pages'] and inv['scope'] in ('image','all') else ''
        redo=' 그림이 없는 컷은 \'이어서 만들기\'로 다시 그릴 수 있습니다.' if inv['scope'] in ('image','all') else ''
        return {'token':inv['token'],'files':[r['path'] for r in inv['records']],'bytes':sum(r['bytes'] for r in inv['records']),'kept':[],
                'summary':'%d번 컷의 %s을(를) 삭제합니다. 콘티·대사·설정은 그대로입니다.%s%s'%(inv['cut'],CUT_SCOPES[inv['scope']],redo,note)}

def cut_delete(s,b):
    with s.a.lock:
        inv=cut_inventory(s,b)
        if inv['token']!=b.get('token'):raise ValueError('삭제 대상이 변경됐습니다. 목록을 다시 확인해 주세요.')
        for p in inv['remove']:p.unlink(missing_ok=True)
        _prune(inv['remove'],inv['roots'])
        cands=inv['folder']/'cands'/('cut%02d'%inv['cut'])
        if cands.is_dir() and not any(cands.iterdir()):cands.rmdir()
        return {'ok':True,'deleted':len(inv['remove'])}
