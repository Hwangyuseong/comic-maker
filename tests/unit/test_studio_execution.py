"""Native assistant execution and deletion contracts, using isolated fixtures."""
import copy,json,time,threading
from pathlib import Path
from types import SimpleNamespace
import pytest,yaml
from PIL import Image
from nk_assistant import Assistant,atomic,read_json
from nk_studio_assistant import approved
from nk_studio_tasks import task_states
from nk_studio_delete import preview,delete
from test_assistant import CHAR,plan

@pytest.fixture
def native(tmp_path,monkeypatch):
 class App:
  def __init__(self):
   self.kit=str(tmp_path);self.gpu=threading.Lock();self.jobs=[];self.nk=SimpleNamespace(load_presets=lambda:{})
  def base(self,r):return self.kit
  def ep_dir(self,ep,r):return str(tmp_path/'episodes'/ep)
  def episodes(self,r):return []
  def episode(self,ep,r):
   f=tmp_path/'episodes'/ep;d=yaml.safe_load((f/'conti.yaml').read_text(encoding='utf-8')) if (f/'conti.yaml').exists() else {}
   return {'title':d.get('title','새 작품'),'cuts':[dict(c,img=None) for c in d.get('cuts',[])]}
  def add_job(self,args,note,rid):
   name=f'test_{len(self.jobs)}.json';self.jobs.append((args,note,rid));atomic(tmp_path/'_remote'/'inbox'/name,{'args':args});return name
  def runner_status(self):return {'job':None}
 a=Assistant(App());a.preflight=lambda:'http://localhost:8188';a.check_gpu_queue=lambda:None
 n=a.studio.new({});return a,n

def proposal():return {'kind':'create','title':'기차역에서','format':'page','mode':'idea','style':'anime, clean lineart','source':'','characters':[copy.deepcopy(CHAR)],'plan':plan()}
def wait(a):
 for _ in range(500):
  if not a.studio.active:return
  time.sleep(.01)
 raise AssertionError('worker timeout')
def send(a,n,text):a.studio.chat(dict(n,text=text));wait(a);return a.studio.state(n)

def test_empty_work_is_native_and_separate(native):
 a,n=native;other=a.studio.new({});assert n['ep']!=other['ep']
 assert (a.kit/'episodes'/n['ep']/'plan.yaml').exists()
 assert not a.studio.state(other)['messages'] and not a.app.jobs

def test_proceed_missing_answer_registers_and_queues_only_first(native,monkeypatch):
 a,n=native;answers=iter([{'reply':'첫 장면을 알려주세요.','questions':['어디에서 무엇을 하나요?'],'proposal':None},{'reply':'정리했습니다.','questions':[],'proposal':proposal()}])
 monkeypatch.setattr(a,'_ollama',lambda *x,**kw:next(answers))
 first=send(a,n,'진행하자');assert first['awaiting'] and first['authorized'] and not a.app.jobs
 state=send(a,n,'기차역에서 기다려');assert len(a.app.jobs)==1
 # New works start with character reference candidates, not cut 1.
 t=state['tasks'][0];assert t['kind']=='charsheet' and t['cuts']==[] and t['chars'] and '인물 기준 그림' in t['label']
 assert t['status']=='queued' and not state['proposal'] and state['characters'] and not state['characters'][0]['ref']
 conti=yaml.safe_load((a.kit/'episodes'/n['ep']/'conti.yaml').read_text(encoding='utf-8'));assert sum(len(pg['cuts']) for pg in conti['pages'])==2
 send(a,n,'진행하자');assert len(a.app.jobs)==1

def test_ready_proposal_proceed_executes_without_another_model_call(native,monkeypatch):
 a,n=native;monkeypatch.setattr(a,'_ollama',lambda *x,**kw:{'reply':'설정','proposal':proposal()})
 state=send(a,n,'구성해줘');assert state['proposal'] and not a.app.jobs
 monkeypatch.setattr(a,'_ollama',lambda *x,**kw:pytest.fail('approval must execute stored proposal'))
 state=send(a,n,'진행하자');assert len(a.app.jobs)==1

def test_no_reference_fallback_when_node_missing(native,monkeypatch):
 import nk_studio_reference
 a,n=native;monkeypatch.setattr(a,'_ollama',lambda *x,**kw:{'reply':'설정','proposal':proposal()})
 from io import BytesIO
 buff=BytesIO();Image.new('RGB',(16,16)).save(buff,format='PNG');image=a.images.put(buff.getvalue(),'reference.png')
 a.studio.chat(dict(n,text='구성해줘',attachments=[image]));wait(a)
 monkeypatch.setattr(nk_studio_reference,'preflight',lambda cfg:(_ for _ in ()).throw(ValueError('노드 없음')))
 with pytest.raises(ValueError):a.studio.chat(dict(n,text='진행하자'))
 assert not a.app.jobs and not (a.kit/'episodes'/n['ep']/'conti.yaml').exists()

def test_completion_requires_actual_record_and_survives_reload(native,monkeypatch):
 a,n=native;monkeypatch.setattr(a,'_ollama',lambda *x,**kw:{'reply':'생성했습니다.','proposal':proposal()})
 state=send(a,n,'진행하자');t=state['tasks'][0];assert state['tasks'][0]['status']=='queued'
 assert all('생성했습니다' not in m['text'] for m in state['messages'])
 (a.kit/'_remote'/'inbox'/t['job']).unlink();atomic(a.kit/'episodes'/n['ep']/'.assistant'/'tasks'/t['id']/'state.json',{'status':'done','elapsed_s':17})
 assert a.studio.state(n)['tasks'][0]['status']=='done'

@pytest.mark.parametrize('phrase',['진행하지 마','진행하자고 하면 어떻게 돼?','"진행하자"라는 대사','보류'])
def test_negation_and_quoted_approval_never_execute(phrase):assert not approved(phrase)

def test_delete_chat_keeps_settings_shared_image_and_no_history_copy(native):
 a,n=native;_,_,fp=a.studio.target(n);d=a.studio.read(fp)
 from io import BytesIO
 buff=BytesIO();Image.new('RGB',(16,16)).save(buff,format='PNG');im=a.images.put(buff.getvalue(),'ref')
 d['messages']=[{'role':'user','text':'secret phrase','attachments':[im]}];atomic(fp,d)
 other=a.studio.new({});_,_,of=a.studio.target(other);od=a.studio.read(of);od['messages']=d['messages'];atomic(of,od)
 b=dict(n,scope='chat');pv=preview(a.studio,b);delete(a.studio,dict(b,token=pv['token']))
 assert 'secret phrase' not in fp.read_text(encoding='utf-8');assert (a.home/'images'/(im['id']+'.png')).exists()
 assert (a.kit/'episodes'/n['ep']/'plan.yaml').exists()

def test_delete_preview_rejects_stale_and_protects_modified_results(native):
 a,n=native;_,_,fp=a.studio.target(n);d=a.studio.read(fp);folder=a.kit/'episodes'/n['ep']
 out=folder/'result.txt';out.write_text('original');from nk_studio_tasks import sha
 d['owned']=[{'path':str(out),'before':None,'after':sha(out),'conversation':d['conversation']}];atomic(fp,d)
 b=dict(n,scope='chat_assets');pv=preview(a.studio,b);out.write_text('edited')
 with pytest.raises(ValueError,match='변경'):delete(a.studio,dict(b,token=pv['token']))
 pv=preview(a.studio,b);assert str(out) in pv['kept'];delete(a.studio,dict(b,token=pv['token']));assert out.read_text()=='edited'

def test_delete_work_is_scoped_and_removes_linked_logs(native):
 a,n=native;other=a.studio.new({});folder=a.kit/'episodes'/n['ep'];atomic(a.kit/'_remote'/'done'/'one.job.json',{'args':['ep','letter',n['ep']]})
 log=a.kit/'_remote'/'logs'/'one.log';log.parent.mkdir();log.write_text('secret prompt');(folder/'cuts').mkdir();Image.new('RGB',(16,16)).save(folder/'cuts'/'cut01.png')
 b=dict(n,scope='work');pv=preview(a.studio,b);delete(a.studio,dict(b,token=pv['token']))
 assert not folder.exists() and not log.exists();assert (a.kit/'episodes'/other['ep']/'plan.yaml').exists()

def test_reference_graph_routes_sampler_through_actual_image_node():
 from nk_animatest import graph
 from nk_studio_reference import attach,MODEL
 g=graph({'unet':'anima-base-v1.0.safetensors','steps':30,'cfg':4.5,'sampler':'er_sde','scheduler':'simple'},'scene','bad',512,512,1,'test')
 attach(g,'nk_studio/test/reference.png')
 assert g['8']['inputs']['guider']==['studio_8_guider',0]
 assert g['studio_8_guider']['inputs']['model']==['studio_ref_adapter',0]
 assert g['studio_ref_adapter']['inputs']['lora_name']==MODEL
 assert g['studio_ref_image']['inputs']['image']=='nk_studio/test/reference.png'

def test_pending_attachment_is_purged_with_chat(native):
 import base64
 from io import BytesIO
 a,n=native;buff=BytesIO();Image.new('RGB',(16,16),'blue').save(buff,format='PNG')
 im=a.studio.upload(dict(n,name='not sent',data=base64.b64encode(buff.getvalue()).decode()))
 b=dict(n,scope='chat');v=preview(a.studio,b);delete(a.studio,dict(b,token=v['token']))
 assert not (a.images.home/(im['id']+'.png')).exists()

def test_whole_work_removes_only_its_review_notes(native):
 a,n=native;labels=a.kit/'_labels';labels.mkdir();atomic(labels/'labels.json',{'ours':{'ep':n['ep'],'note':'secret'},'other':{'ep':'another','note':'keep'}})
 (labels/'labels_log.jsonl').write_text(json.dumps({'ep':n['ep'],'note':'secret'})+'\n'+json.dumps({'ep':'another','note':'keep'})+'\n')
 b=dict(n,scope='work');v=preview(a.studio,b);delete(a.studio,dict(b,token=v['token']))
 assert 'secret' not in (labels/'labels.json').read_text() and 'keep' in (labels/'labels_log.jsonl').read_text()

from test_assistant import studio as staged,complete,act

def test_old_project_history_then_whole_delete(staged,monkeypatch):
 import nk_assistant_delete as D
 monkeypatch.setattr(D,"linked_history",lambda *args:[])
 a,p,e=staged;act(a,p,e,'approve');r=complete(a,p,e)
 folder=a.kit/'episodes'/r['ep'];assert folder.exists()
 b={'project':p['id'],'scope':'history'};v=D.preview(a,b);D.delete(a,dict(b,token=v['token']))
 assert folder.exists() and not a.load(p['id'])['episodes'][0]['runs']
 b['scope']='work';v=D.preview(a,b);D.delete(a,dict(b,token=v['token']))
 assert not a.path(p['id']).exists() and not folder.exists()

def test_approved_prefixes_but_not_negation():
 assert approved('그럼 이제 진행하자!')
 assert not approved('그럼 이제 진행하지 마')

@pytest.mark.parametrize('route',['upload','studio/upload'])
@pytest.mark.parametrize('at_limit',[False,True])
def test_http_image_upload_uses_image_limit_on_both_routes(native,route,at_limit):
 import base64,io,random,urllib.request
 from http.server import ThreadingHTTPServer
 import nk_web
 a,n=native;a.app.assistant=a
 raw=io.BytesIO();Image.frombytes('RGB',(600,400),random.Random(7).randbytes(600*400*3)).save(raw,format='PNG')
 data=raw.getvalue()
 if at_limit:data+=b'\0'*(8*1024*1024-len(data))
 body=json.dumps(dict(n,name='upload.png',data=base64.b64encode(data).decode())).encode()
 assert len(body)>400000
 server=ThreadingHTTPServer(('127.0.0.1',0),nk_web.make_handler(a.app));threading.Thread(target=server.serve_forever,daemon=True).start()
 try:
  req=urllib.request.Request(f'http://127.0.0.1:{server.server_port}/api/assistant/'+route,data=body,headers={'X-NK':'1','X-NK-K':nk_web.PAGE_KEY,'Content-Type':'application/json'})
  with urllib.request.urlopen(req,timeout=10) as r:
   uploaded=json.load(r);assert r.status==200 and uploaded['size']==[600,400]
  assert a.images.read(uploaded['id'])
  if route=='studio/upload':
   _,_,fp=a.studio.target(n);assert uploaded['id'] in read_json(fp)['uploads']
 finally:server.shutdown();server.server_close()

def test_http_oversized_image_returns_readable_error(native):
 import base64,urllib.request,urllib.error
 from http.server import ThreadingHTTPServer
 import nk_web
 a,n=native;a.app.assistant=a
 body=json.dumps(dict(n,name='too-large.png',data=base64.b64encode(b'x'*(8*1024*1024+1)).decode())).encode()
 server=ThreadingHTTPServer(('127.0.0.1',0),nk_web.make_handler(a.app));threading.Thread(target=server.serve_forever,daemon=True).start()
 try:
  req=urllib.request.Request(f'http://127.0.0.1:{server.server_port}/api/assistant/studio/upload',data=body,headers={'X-NK':'1','X-NK-K':nk_web.PAGE_KEY,'Content-Type':'application/json'})
  with pytest.raises(urllib.error.HTTPError) as ex:urllib.request.urlopen(req,timeout=10)
  assert ex.value.code==400
  assert '8MB' in json.load(ex.value)['error']
 finally:server.shutdown();server.server_close()

def _cut_files(a,n):
 f=a.kit/'episodes'/n['ep'];(f/'conti.yaml').write_text('title: t\nformat: strip\ncuts:\n- {id: 1, scene: a}\n- {id: 2, scene: b}\n',encoding='utf-8')
 files=['cuts/cut01.png','cuts/cut02.png','cuts_soft/cut01.png','cuts_old/cut01_1110_2332.png','cuts_old/cut02_1110_2332.png','cands/cut01/r01.png','cands/cut01/r01_inspect.json','cands/cut02/r01.png','poses/cut01_depth3d.png','poses/cut02_depth3d.png','out/page_01.png']
 for x in files:(f/x).parent.mkdir(parents=True,exist_ok=True);(f/x).write_bytes(x.encode())
 return f

def test_cut_delete_image_only_keeps_candidates_and_other_cuts(native):
 from nk_studio_delete import cut_preview,cut_delete
 a,n=native;f=_cut_files(a,n);b=dict(n,cut=1,scope='image')
 pv=cut_preview(a.studio,b)
 assert sorted(Path(x).relative_to(f).as_posix() for x in pv['files'])==['cuts/cut01.png','cuts_soft/cut01.png']
 assert '말풍선 다시' in pv['summary'] and '이어서 만들기' in pv['summary']
 with pytest.raises(ValueError,match='변경'):cut_delete(a.studio,dict(b,token='x'))
 assert (f/'cuts/cut01.png').exists()
 cut_delete(a.studio,dict(b,token=pv['token']))
 assert not (f/'cuts/cut01.png').exists() and not (f/'cuts_soft/cut01.png').exists()
 assert all((f/x).exists() for x in ('cuts/cut02.png','cands/cut01/r01.png','cuts_old/cut01_1110_2332.png','out/page_01.png'))

def test_cut_delete_all_is_limited_to_that_cut(native):
 from nk_studio_delete import cut_preview,cut_delete
 a,n=native;f=_cut_files(a,n);b=dict(n,cut=1,scope='all')
 cut_delete(a.studio,dict(b,token=cut_preview(a.studio,b)['token']))
 assert not (f/'cands/cut01').exists() and not (f/'cuts_old/cut01_1110_2332.png').exists() and not (f/'poses/cut01_depth3d.png').exists()
 assert all((f/x).exists() for x in ('cuts/cut02.png','cands/cut02/r01.png','cuts_old/cut02_1110_2332.png','poses/cut02_depth3d.png','conti.yaml'))

def test_cut_delete_rejects_unknown_cut_and_queued_work(native):
 from nk_studio_delete import cut_preview
 a,n=native;_cut_files(a,n)
 with pytest.raises(ValueError,match='없는 컷'):cut_preview(a.studio,dict(n,cut=9,scope='image'))
 with pytest.raises(ValueError,match='범위'):cut_preview(a.studio,dict(n,cut=1,scope='everything'))
 a.app.add_job(['ep','fix',n['ep'],'1'],'수정','0')
 with pytest.raises(ValueError,match='대기 작업'):cut_preview(a.studio,dict(n,cut=1,scope='image'))

def test_delete_work_without_assistant_conversation(native):
 """Works made outside the assistant (no session file) used to get a new random token on every preview."""
 a,n=native;ep='plainwork';f=a.kit/'episodes'/ep;(f/'cuts').mkdir(parents=True)
 (f/'conti.yaml').write_text('title: t\ncuts:\n- {id: 1, scene: a}\n',encoding='utf-8');(f/'cuts'/'cut01.png').write_bytes(b'x')
 b={'root':'0','ep':ep,'scope':'work'};_,_,fp=a.studio.target(b);assert not fp.exists()
 first=preview(a.studio,b);assert first['token']==preview(a.studio,b)['token']
 delete(a.studio,dict(b,token=first['token']))
 assert not f.exists() and not fp.exists()

def test_delete_work_removes_image_server_copies_only_for_that_work(native,tmp_path,monkeypatch):
 import nk_studio_delete as D
 a,n=native;comfy=tmp_path/'comfy';out=tmp_path/'out';monkeypatch.setattr(D,'COMFY',comfy);monkeypatch.setattr(D,'OUTPUTS',out)
 for ep in ('st_c','st_c_man'):
  f=a.kit/'episodes'/ep;f.mkdir(parents=True);(f/'conti.yaml').write_text('title: t\ncuts:\n- {id: 1, scene: a}\n',encoding='utf-8')
 mine=[out/'nk'/'st_c_animamake'/'a.png',out/'nk'/'st_c_headcheck'/'h.png',comfy/'input'/'nk_pose'/'pose3d_st_c_cut01.png',comfy/'input'/'nk_pose'/'pose3d_st_c_cut01_line.png',comfy/'input'/'nk_pose'/'st_c_sam_h000_cut01.png',comfy/'input'/'nk_studio'/'st_c'/'reference.png']
 other=[out/'nk'/'st_c_man_animamake'/'a.png',comfy/'input'/'nk_pose'/'pose3d_st_c_man_cut01.png',comfy/'input'/'nk_pose'/'unrelated.png']
 for p in mine+other:p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'x')
 b={'root':'0','ep':'st_c','scope':'work'};pv=preview(a.studio,b)
 assert {str(p.resolve()) for p in mine}<=set(pv['files']) and not {str(p.resolve()) for p in other}&set(pv['files'])
 delete(a.studio,dict(b,token=pv['token']))
 assert not any(p.exists() for p in mine) and all(p.exists() for p in other)

def test_delete_work_drops_its_hidden_test_list_line(native):
 a,n=native;f=a.kit/'episodes'/'st_x';f.mkdir(parents=True);(f/'conti.yaml').write_text('title: t\ncuts:\n- {id: 1, scene: a}\n',encoding='utf-8')
 t=a.kit/'episodes'/'_tests.txt';t.write_text('st_x  # 시험\nother  # 유지\n',encoding='utf-8')
 b={'root':'0','ep':'st_x','scope':'work'};delete(a.studio,dict(b,token=preview(a.studio,b)['token']))
 assert t.read_text(encoding='utf-8')=='other  # 유지\n' and not f.exists()

def test_delete_work_leaves_no_empty_named_folders(native,tmp_path,monkeypatch):
 import nk_studio_delete as D
 a,n=native;comfy=tmp_path/'comfy';out=tmp_path/'out';monkeypatch.setattr(D,'COMFY',comfy);monkeypatch.setattr(D,'OUTPUTS',out)
 f=a.kit/'episodes'/'st_y';f.mkdir(parents=True);(f/'conti.yaml').write_text('title: t\ncuts:\n- {id: 1, scene: a}\n',encoding='utf-8')
 keep=out/'nk'/'other_animamake'/'k.png'
 for p in [out/'nk'/'st_y_animamake'/'a.png',comfy/'input'/'nk_studio'/'st_y'/'reference.png',a.kit/'runs'/'st_y'/'log.txt',keep]:p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'x')
 b={'root':'0','ep':'st_y','scope':'work'};delete(a.studio,dict(b,token=preview(a.studio,b)['token']))
 assert not (out/'nk'/'st_y_animamake').exists() and not (comfy/'input'/'nk_studio'/'st_y').exists() and not (a.kit/'runs'/'st_y').exists()
 assert keep.exists() and (out/'nk').is_dir() and (comfy/'input'/'nk_studio').is_dir()
