"""Deletion for projects created by the earlier staged assistant UI."""
import json,urllib.request
from pathlib import Path
from nk_assistant import clone,digest,atomic,read_json
from nk_studio_tasks import sha
from nk_studio_delete import _files,_inside

def linked_history(a,owned):
    if not owned:return []
    cfg=a.app.nk.load_presets();server=cfg.get('server')
    if server in (None,'','auto'):server='http://127.0.0.1:8188'
    try:
        with urllib.request.urlopen(server+'/history',timeout=5) as r:history=json.load(r)
    except Exception as ex:raise ValueError('생성 서버의 연결 기록을 확인할 수 없습니다. ComfyUI를 켠 뒤 삭제해 주세요.') from ex
    names={p.name for p in owned};result=[]
    for pid,item in history.items():
        prompt=item.get('prompt',[]);graph=prompt[2] if len(prompt)>2 and isinstance(prompt[2],dict) else {}
        if any(any('/'+name+'_' in str(node.get('inputs',{}).get('filename_prefix','')).replace('\\','/') for name in names) for node in graph.values() if isinstance(node,dict)):
            result.append({'server':server,'id':pid})
    return sorted(result,key=lambda x:x['id'])

def inventory(a,b):
    pid=b.get('project');p=a.load(pid);scope=b.get('scope');a.sync(p)
    if scope not in ('chat','chat_assets','history','work'):raise ValueError('삭제 범위를 확인해 주세요.')
    if pid in a.active or any(e.get('chat_status') in ('running','waiting') for e in p['episodes']):raise ValueError('답변이 끝난 뒤 삭제해 주세요.')
    runs=[r for e in p['episodes'] for r in e['runs']]
    if any(r['status'] in ('queued','running','paused') for r in runs):raise ValueError('이 작품의 작업을 먼저 완료하거나 취소해 주세요.')
    remove=set();kept=[];fp=a.path(pid);q=clone(p);kit=a.kit.resolve();roots=[kit,Path('C:/AI/output'),Path('C:/AI/ComfyUI/input')]
    owned=list({kit/'episodes'/r['ep'] for r in runs}|{f.parent for f in (kit/'episodes').glob('asr_*/assistant-job.json') if read_json(f,{}).get('project')==pid})
    # Older projects lack conversation-level provenance. Never guess which authored setting to erase.
    if scope=='chat_assets':kept.append('이전 도우미의 설정·결과는 대화별 생성 출처가 없어 보존합니다. 전체 삭제는 작품 전체 삭제를 선택하세요.')
    if scope in ('chat','chat_assets'):
        q['undo']=[]
        for e in q['episodes']:e.update(messages=[],proposal=None,chat_status='idle',chat_error='')
    if scope in ('work','history'):
        for r in runs:
            jid=r['job'].removesuffix('.json')
            for x in [kit/'_remote'/'done'/(jid+'.job.json'),kit/'_remote'/'done'/(jid+'.result.json'),kit/'_remote'/'logs'/(jid+'.log')]:remove.update(_files(x))
        if scope=='history':
            for folder in owned:
                for name in ('assistant-result.json','assistant-progress.json','compile-notes.json','animamake.json'):remove.update(_files(folder/name))
            q['undo']=[]
            for e in q['episodes']:e['runs']=[]
        else:
            remove.add(fp)
            for folder in owned:
                other_use=any(str(folder.relative_to(kit)).replace('\\','/') in f.read_text(encoding='utf-8') for f in a.home.glob('p_*.json') if f!=fp)
                if other_use:kept.append(str(folder));continue
                remove.update(_files(folder))
                for top in (kit/'runs',Path('C:/AI/output/nk')):
                    for d in top.glob(folder.name+'*'):
                        if d.name==folder.name or d.name.startswith(folder.name+'_'):remove.update(_files(d))
                for x in Path('C:/AI/ComfyUI/input/nk_pose').glob('*'+folder.name+'_*'):remove.update(_files(x))
    imageids={x['id'] for e in p['episodes'] for m in e['messages'] for x in m.get('attachments',[])}
    for ident in imageids:
        if scope=='history':continue
        if not any(ident in f.read_text(encoding='utf-8',errors='replace') for f in list(a.home.glob('*.json'))+list((kit/'episodes').glob('*/**/*.yaml')) if f!=fp):remove.update(_files(a.images.home/(ident+'.png')))
    for side in (kit/'runs'/'_thumbs').glob('*.source.json'):
        source=read_json(side,{}).get('source')
        if source and Path(source).resolve() in {x.resolve() for x in remove}:remove.add(side);remove.update(_files(side.with_name(side.name.replace('.source.json','.jpg'))))
    remove={_inside(x,roots) for x in remove}
    prompts=linked_history(a,owned) if scope in ('work','history') else []
    records=[{'path':str(x),'hash':sha(x),'bytes':x.stat().st_size} for x in sorted(remove|{fp},key=str)]
    token=digest({'project':p,'scope':scope,'records':records,'prompts':prompts})
    return p,q,remove,records,token,kept,owned,prompts

def preview(a,b):
    with a.lock:
        p,q,remove,records,token,kept,owned,prompts=inventory(a,b)
        return {'token':token,'files':[x['path'] for x in records],'bytes':sum(x['bytes'] for x in records),'kept':kept,'summary':p['title']+' · 선택한 범위의 데이터 영구 삭제'}

def delete(a,b):
    with a.lock:
        p,q,remove,records,token,kept,owned,prompts=inventory(a,b)
        if token!=b.get('token'):raise ValueError('삭제 범위가 바뀌었습니다. 다시 확인해 주세요.')
        for server in {x['server'] for x in prompts}:
            ids=[x['id'] for x in prompts if x['server']==server]
            req=urllib.request.Request(server+'/history',data=json.dumps({'delete':ids}).encode(),headers={'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=5) as r:r.read()
        for x in remove:x.unlink(missing_ok=True)
        if b['scope']!='work':a.save(q)
        for folder in owned:
            if folder.exists():
                for d in sorted((x for x in folder.rglob('*') if x.is_dir()),key=lambda x:len(x.parts),reverse=True):
                    if not any(d.iterdir()):d.rmdir()
                if not any(folder.iterdir()):folder.rmdir()
        return {'ok':True,'kept':kept}
