"""Assistant: explained refusals, any number of cuts per episode, saved series settings, next episodes."""
import copy,json,re,threading,time
from types import SimpleNamespace
import pytest,yaml
from nk_assistant import Assistant,atomic,flat
import nk_studio_series as series
import nk_studio_contract as contract
from test_assistant import CHAR,plan

@pytest.fixture
def native(tmp_path):
 class App:
  def __init__(self):
   self.kit=str(tmp_path);self.gpu=threading.Lock();self.jobs=[];self.nk=SimpleNamespace(load_presets=lambda:{})
  def base(self,r):return self.kit
  def ep_dir(self,ep,r):return str(tmp_path/'episodes'/ep)
  def episodes(self,r):return []
  def episode(self,ep,r):
   f=tmp_path/'episodes'/ep;d=yaml.safe_load((f/'conti.yaml').read_text(encoding='utf-8')) if (f/'conti.yaml').exists() else {}
   cuts=d.get('cuts') or [c for pg in d.get('pages') or [] for c in pg['cuts']]
   return {'title':d.get('title','새 작품'),'cuts':[dict(c,img='x' if (f/'cuts'/f"cut{int(c['id']):02d}.png").exists() else None) for c in cuts]}
  def add_job(self,args,note,rid):
   name=f'test_{len(self.jobs)}.json';self.jobs.append((args,note,rid));atomic(tmp_path/'_remote'/'inbox'/name,{'args':args});return name
  def runner_status(self):return {'job':None}
 a=Assistant(App());a.preflight=lambda:'http://localhost:8188';a.check_gpu_queue=lambda:None
 return a,a.studio.new({})

def create():return {'kind':'create','title':'기차역에서','format':'page','mode':'idea','style':'anime, clean lineart','source':'','characters':[copy.deepcopy(CHAR)],'plan':plan()}
def cut(i):return {'who':['hero'],'shot':['waist','full','face'][i%3],'angle':'eye','loc':'station','action':'walking','scene':f'She takes step {i} along the platform.','description':f'{i}번째 걸음','lines':[{'kind':'narration','text':f'{i}걸음'}]}
def wait(a):
 for _ in range(1000):
  if not a.studio.active:return
  time.sleep(.01)
 raise AssertionError('worker timeout')
def send(a,n,text,**kw):a.studio.chat(dict(n,text=text,**kw));wait(a);return a.studio.state(n)
def model(a,monkeypatch,first,batches=None):
 """first: answer to the chat turn. Batch requests get exactly the number of cuts they ask for."""
 calls=[]
 def fake(messages,schema=None):
  calls.append(schema)
  if schema is series.BATCH_SCHEMA:
   ask=json.loads(messages[1]['content']);n=int(re.search(r'\((\d+)개\)',ask['write']).group(1))
   if batches is not None:batches.append(ask)
   return {'reply':'','locations':{},'cuts':[cut(len(ask['story_so_far'])+i+1) for i in range(n)]}
  return first() if callable(first) else first
 monkeypatch.setattr(a,'_ollama',fake);return calls
def made(a,n,monkeypatch):
 model(a,monkeypatch,{'reply':'설정','proposal':create()})
 state=send(a,n,'구성해줘');a.studio.apply(dict(n,proposal=state['proposal']['id']));return a.kit/'episodes'/n['ep']
def conti_cuts(folder):
 d=yaml.safe_load((folder/'conti.yaml').read_text(encoding='utf-8'));return d.get('cuts') or [c for pg in d['pages'] for c in pg['cuts']]

def test_named_cut_needs_no_list_selection(native,monkeypatch):
 a,n=native;made(a,n,monkeypatch)
 model(a,monkeypatch,{'reply':'다시 그릴게요','proposal':{'kind':'fix','cut':2,'reason':'표정','sentence':''}})
 state=send(a,n,'2번째 그림 표정이 어색해');assert state['proposal'] and state['proposal']['cut']==2

def test_refusal_states_the_reason_and_what_to_do(native,monkeypatch):
 a,n=native;made(a,n,monkeypatch)
 model(a,monkeypatch,{'reply':'고칠게요','proposal':{'kind':'fix','cut':9,'reason':'','sentence':''}})
 state=send(a,n,'마지막 컷 고쳐줘');text=state['messages'][-1]['text']
 assert not state['proposal'] and not state['awaiting'] and text.startswith('고칠게요') and '9번 컷은 이 작품에 없습니다' in text and '할 수 있는 것: 있는 컷 번호' in text

def test_free_request_is_never_held_to_a_source_text(native,monkeypatch):
 # The model called a made-up story an adaptation; invented dialogue must not be refused for 'not in the source'.
 a,n=native;q=create();q.update(mode='adapt',source='한결과 서연의 이야기')
 model(a,monkeypatch,{'reply':'설정','proposal':q})
 p=send(a,n,'그냥 아무렇게나 좋으니 1화 만들어봐. 40컷')['proposal'];assert p and p['mode']=='idea' and p['source']=='' and p['count']==40
 # A pasted source keeps adaptation, and lines it does not contain are dropped from later batches instead of sinking them.
 src='하루는 승강장에 서 있었다. "출발하자." 그녀가 말했다. '+'기차가 천천히 들어왔다. '*20
 q2=create();q2.update(mode='adapt',source=src);b=a.studio.new({})
 def fake(messages,schema=None):
  if schema is series.BATCH_SCHEMA:return {'reply':'','locations':{},'cuts':[dict(cut(3),lines=[{'who':'hero','kind':'speech','text':'원문에 없는 말'},{'who':'hero','kind':'speech','text':'출발하자.'}])]}
  return {'reply':'설정','proposal':q2}
 monkeypatch.setattr(a,'_ollama',fake)
 p=send(a,b,'이 글을 만화로 옮겨줘. 3컷. '+src)['proposal'];assert p['mode']=='adapt' and p['count']==3
 a.studio.apply(dict(b,proposal=p['id']));last=flat(yaml.safe_load((a.kit/'episodes'/b['ep']/'plan.yaml').read_text(encoding='utf-8')))[-1]
 assert [l['text'] for l in last['lines']]==['출발하자.']

def test_wrong_kind_and_empty_plan_are_repaired_not_bounced(native,monkeypatch):
 a,n=native;asked=[]
 empty=create();empty['plan']=dict(empty['plan'],pages=[])
 answers=iter([{'reply':'이어 씁니다','proposal':{'kind':'extend','reason':'','total_cuts':40,'locations':{},'cuts':[cut(1)]}},{'reply':'새로','proposal':empty},{'reply':'새로','proposal':create()}])
 def fake(messages,schema=None):
  if schema is series.BATCH_SCHEMA:
   ask=json.loads(messages[1]['content']);k=int(re.search(r'\((\d+)개\)',ask['write']).group(1));return {'reply':'','locations':{},'cuts':[cut(i) for i in range(k)]}
  if schema is series.SYNOPSIS_SCHEMA:return {'reply':'줄거리'}
  asked.append(messages[-1]['content']);return next(answers)
 monkeypatch.setattr(a,'_ollama',fake)
 state=send(a,n,'1화 40컷으로 만들어줘');p=state['proposal']
 assert p and p['kind']=='create' and p['count']==40 and "kind를 'create'로" in asked[1] and 'plan.pages가 비어 있습니다' in asked[2]

def test_page_grouping_is_the_servers_job(native,monkeypatch):
 a,n=native;q=create();one=q['plan']['pages'][0]['cuts'][0]
 q['plan']['pages']=[{'note':'','cuts':[copy.deepcopy(one)]} for _ in range(64)]          # 64 one-cut pages used to be refused
 model(a,monkeypatch,{'reply':'설정','proposal':q});p=send(a,n,'64컷으로')['proposal'];assert p and p['count']==64
 a.studio.apply(dict(n,proposal=p['id']));plan=yaml.safe_load((a.kit/'episodes'/n['ep']/'plan.yaml').read_text(encoding='utf-8'))
 assert len(flat(plan))==64 and len(plan['pages'])==13

def test_create_fills_the_requested_number_of_cuts(native,monkeypatch):
 a,n=native;batches=[];model(a,monkeypatch,{'reply':'설정','proposal':create()},batches)
 state=send(a,n,'30컷 분량으로 만들어줘');p=state['proposal']
 assert p['count']==30 and len(p['outline'])==30 and len(batches)==4 and batches[-1]['is_last'] and not batches[0]['is_last']
 assert '30컷' in p['reason'] and state['progress']==''
 a.studio.apply(dict(n,proposal=p['id']));folder=a.kit/'episodes'/n['ep']
 assert [c['id'] for c in conti_cuts(folder)]==list(range(1,31))
 assert len(flat(yaml.safe_load((folder/'plan.yaml').read_text(encoding='utf-8'))))==30

def test_number_of_a_cut_is_not_a_length(native,monkeypatch):
 assert series.wanted('3번 컷 다시',0,2)==2 and series.wanted('100컷으로',0,8)==100 and series.wanted('1000컷',0,8)==series.MAX_CUTS
 assert series.wanted('20컷 더 이어줘',0,2,have=10)==30 and series.wanted('이어줘',40,8,have=10)==40

def test_extend_appends_and_keeps_existing_cuts(native,monkeypatch):
 a,n=native;folder=made(a,n,monkeypatch);before=conti_cuts(folder);jobs=len(a.app.jobs)
 (folder/'.assistant'/'tasks').exists() and [atomic(t/'state.json',{'status':'done'}) for t in (folder/'.assistant'/'tasks').iterdir()]
 model(a,monkeypatch,{'reply':'이어 씁니다','proposal':{'kind':'extend','reason':'','total_cuts':0,'locations':{},'cuts':[cut(3),cut(4)]}})
 state=send(a,n,'10컷 더 이어줘');p=state['proposal'];assert p['kind']=='extend' and p['have']==2 and p['count']==10 and p['total_cuts']==12
 a.studio.apply(dict(n,proposal=p['id']));after=conti_cuts(folder)
 assert after[:2]==before and [c['id'] for c in after]==list(range(1,13)) and len(a.app.jobs)==jobs
 state=a.studio.state(n);assert '3~12번 컷' in state['messages'][-1]['text'] and len(state['context_cuts'])==12

def test_extend_needs_an_existing_plan(native,monkeypatch):
 a,n=native;model(a,monkeypatch,{'reply':'이어 씁니다','proposal':{'kind':'extend','reason':'','total_cuts':5,'locations':{},'cuts':[cut(1)]}})
 state=send(a,n,'5컷 더');assert not state['proposal'] and '아직 콘티가 없습니다' in state['messages'][-1]['text']

def test_bible_is_saved_and_read_back(native,monkeypatch):
 a,n=native;body='## 세계관\n소리가 힘이 되는 무림. 신들의 흔적이 남은 검이 깨어난다.\n## 큰 줄거리\n한소율의 성장.'
 model(a,monkeypatch,{'reply':'정리했습니다','proposal':{'kind':'bible','title':'단혼세가','text':body}})
 state=send(a,n,'설정집으로 저장해줘');a.studio.apply(dict(n,proposal=state['proposal']['id']));assert not a.app.jobs
 state=a.studio.state(n);assert state['series']=={'title':'단혼세가','episode_no':1,'episodes':1,'bible':True} and state['title']=='새 작품'
 sid,no=series.link(a.studio,'0',n['ep']);assert (a.kit/'series'/sid/'bible.md').read_text(encoding='utf-8').strip()==body
 seen=[]
 def fake(messages,schema=None):seen.append(messages[1]['content']);return {'reply':'설정','proposal':create()}
 monkeypatch.setattr(a,'_ollama',fake);state=send(a,n,'1화 구성해줘');assert '소리가 힘이 되는 무림' in seen[0]
 a.studio.apply(dict(n,proposal=state['proposal']['id']))
 assert series.link(a.studio,'0',n['ep'])==(sid,1)          # creating the plan keeps the series link

def test_next_episode_keeps_characters_and_series(native,monkeypatch):
 a,n=native;folder=made(a,n,monkeypatch);name=n['ep']+'_hero';path=a.kit/'characters'/(name+'.yaml')
 ch=yaml.safe_load(path.read_text(encoding='utf-8'));ch['assistant_ref']='none';path.write_text(yaml.safe_dump(ch,allow_unicode=True),encoding='utf-8')
 for t in (folder/'.assistant'/'tasks').iterdir():atomic(t/'state.json',{'status':'done'})
 rival=dict(copy.deepcopy(CHAR),key='rival',name='세나',anima='A tall woman with long red hair and a black coat.',tags='1girl, long red hair, black coat')
 p2=plan();p2['title']='돌아오는 길';p2['pages'][0]['cuts'][1]['who']=['rival']
 jobs=len(a.app.jobs);model(a,monkeypatch,{'reply':'2화','proposal':{'kind':'episode','title':'돌아오는 길','summary':'하루가 기차를 탔다.','total_cuts':0,'characters':[rival],'plan':p2}})
 state=send(a,n,'2화 만들어줘');p=state['proposal'];assert p['kind']=='episode' and p['episode_no']==2 and p['new_keys']==['rival']
 r=a.studio.apply(dict(n,proposal=p['id']));ep2=r['ep'];assert ep2!=n['ep'] and len(a.app.jobs)==jobs+1
 plan2=yaml.safe_load((a.kit/'episodes'/ep2/'plan.yaml').read_text(encoding='utf-8'))
 assert plan2['cast']=={'hero':name,'rival':ep2+'_rival'} and plan2['title']=='돌아오는 길'
 assert yaml.safe_load(path.read_text(encoding='utf-8'))['assistant_ref']=='none'      # the shared character file is untouched
 sid,no=series.link(a.studio,'0',ep2);assert no==2 and series.link(a.studio,'0',n['ep'])==(sid,1)
 doc=yaml.safe_load((a.kit/'series'/sid/'series.yaml').read_text(encoding='utf-8'))
 assert [e['ep'] for e in doc['episodes']]==[n['ep'],ep2] and doc['episodes'][0]['summary']=='하루가 기차를 탔다.'
 new=a.studio.state({'ep':ep2});assert new['series']['episode_no']==2 and new['tasks'][0]['kind']=='charsheet' and new['tasks'][0]['chars']==['rival']
 assert series.context(a.studio,'0',ep2)['previous']==[{'no':1,'title':'기차역에서','summary':'하루가 기차를 탔다.'}]
 assert '2화' in a.studio.state(n)['messages'][-1]['text']
 # Deleting episode 1 must not take the shared character away from episode 2.
 from nk_studio_delete import preview
 for f in (a.kit/'_remote'/'inbox').glob('*.json'):f.unlink()
 assert str(path.resolve()) not in preview(a.studio,dict(n,scope='work'))['files']

def test_long_work_brief_stays_small(native,monkeypatch):
 a,n=native;model(a,monkeypatch,{'reply':'설정','proposal':create()})
 state=send(a,n,'120컷으로 만들어줘');assert state['proposal']['count']==120
 a.studio.apply(dict(n,proposal=state['proposal']['id']))
 seen=[]
 def fake(messages,schema=None):seen.append(messages[1]['content']);return {'reply':'네','proposal':None}
 monkeypatch.setattr(a,'_ollama',fake);state=send(a,n,'전체 흐름 어때?')
 assert state['status']=='idle' and len(seen[0])<24000 and '"outline"' in seen[0] and '120. ' in seen[0]

def test_project_groups_episodes_and_holds_the_settings(native,monkeypatch):
 a,_=native;s=a.studio
 n=series.project_new(s,{'title':'단혼세가'});ep1=n['ep'];one={'ep':ep1}
 assert series.link(s,'0',ep1)==(n['id'],1) and yaml.safe_load((a.kit/'episodes'/ep1/'plan.yaml').read_text(encoding='utf-8'))['title']=='단혼세가 1화'
 with pytest.raises(ValueError,match='제목'):series.project_new(s,{'title':' '})
 series.project_bible(s,{'id':n['id'],'text':'## 세계관\n소리가 힘이 되는 무림.'})
 p=series.project_state(s,{'id':n['id']});assert p['bible'].startswith('## 세계관') and [(e['no'],e['ep'],e['cuts']) for e in p['episodes']]==[(1,ep1,0)]
 # The first episode is written inside the project, and the next one joins the same project.
 model(a,monkeypatch,{'reply':'설정','proposal':create()});state=send(a,one,'1화 구성해줘');a.studio.apply(dict(one,proposal=state['proposal']['id']))
 path=a.kit/'characters'/(ep1+'_hero.yaml');ch=yaml.safe_load(path.read_text(encoding='utf-8'));ch['assistant_ref']='none';path.write_text(yaml.safe_dump(ch,allow_unicode=True),encoding='utf-8')
 for t in (a.kit/'episodes'/ep1/'.assistant'/'tasks').iterdir():atomic(t/'state.json',{'status':'done'})
 model(a,monkeypatch,{'reply':'2화','proposal':{'kind':'episode','title':'돌아오는 길','summary':'요약','total_cuts':0,'characters':[],'plan':plan()}})
 state=send(a,one,'2화 만들어줘');ep2=a.studio.apply(dict(one,proposal=state['proposal']['id']))['ep']
 listed=series.projects(s,{})['projects'];assert len(listed)==1 and listed[0]['bible'] is True
 assert [(e['no'],e['ep'],e['cuts'],e['summary']) for e in listed[0]['episodes']]==[(1,ep1,2,True),(2,ep2,2,False)]
 assert series.projects(s,{'root':'3'})=={'projects':[]}

def test_project_rename_and_delete_scopes(native,monkeypatch):
 from pathlib import Path
 a,_=native;s=a.studio;n=series.project_new(s,{'title':'단혼세가'});ep1=n['ep'];one={'ep':ep1};sid=n['id']
 series.project_bible(s,{'id':sid,'text':'## 세계관\n무림'});series.project_rename(s,{'id':sid,'title':'단혼세가 개정판'})
 assert series.project_state(s,{'id':sid})['title']=='단혼세가 개정판'
 model(a,monkeypatch,{'reply':'설정','proposal':create()});state=send(a,one,'1화 구성해줘');a.studio.apply(dict(one,proposal=state['proposal']['id']))
 char=a.kit/'characters'/(ep1+'_hero.yaml');ch=yaml.safe_load(char.read_text(encoding='utf-8'));ch['assistant_ref']='none';char.write_text(yaml.safe_dump(ch,allow_unicode=True),encoding='utf-8')
 for t in (a.kit/'episodes'/ep1/'.assistant'/'tasks').iterdir():atomic(t/'state.json',{'status':'done'})
 model(a,monkeypatch,{'reply':'2화','proposal':{'kind':'episode','title':'돌아오는 길','summary':'요약','total_cuts':0,'characters':[],'plan':plan()}})
 state=send(a,one,'2화 만들어줘');ep2=a.studio.apply(dict(one,proposal=state['proposal']['id']))['ep']
 for t in (a.kit/'episodes'/ep2/'.assistant'/'tasks').iterdir():atomic(t/'state.json',{'status':'done'})
 for f in (a.kit/'_remote'/'inbox').glob('*.json'):f.unlink()
 other=series.project_new(s,{'title':'다른 연재'})
 pv=series.project_delete_preview(s,{'id':sid,'scope':'all'})
 assert char.resolve() in [Path(x).resolve() for x in pv['files']] and '2개 화' in pv['summary']
 with pytest.raises(ValueError,match='변경'):series.project_delete(s,{'id':sid,'scope':'all','token':'x'})
 series.project_delete(s,{'id':sid,'scope':'all','token':pv['token']})
 assert not (a.kit/'series'/sid).exists() and not (a.kit/'episodes'/ep1).exists() and not (a.kit/'episodes'/ep2).exists() and not char.exists()
 # 'project' scope keeps the episodes as stand-alone works; the other project is untouched either way.
 pv=series.project_delete_preview(s,{'id':other['id'],'scope':'project'});series.project_delete(s,{'id':other['id'],'scope':'project','token':pv['token']})
 assert (a.kit/'episodes'/other['ep']/'plan.yaml').exists() and series.link(s,'0',other['ep'])==(None,None) and series.projects(s,{})=={'projects':[]}

def test_story_shows_synopsis_and_script(native,monkeypatch):
 a,n=native;seen=[]
 def fake(messages,schema=None):
  if schema is series.SYNOPSIS_SCHEMA:seen.append(messages[1]['content']);return {'reply':'하루가 승강장에서 기차를 기다리고, 기차가 들어온다.'}
  return {'reply':'설정','proposal':create()}
 monkeypatch.setattr(a,'_ollama',fake)
 state=send(a,n,'구성해줘');assert state['proposal']['synopsis'].startswith('하루가') and '출발하자' in seen[0] and '하루' in seen[0]
 assert series.story(a.studio,n)['count']==0                      # nothing is saved before approval
 a.studio.apply(dict(n,proposal=state['proposal']['id']))
 st=series.story(a.studio,n);cut=st['pages'][0]['cuts'][0]
 assert st['synopsis'].startswith('하루가') and st['written'] and not st['stale'] and st['count']==2
 assert cut['who']==['하루'] and cut['text']=='승강장에서 기다리는 하루' and cut['lines']==[{'who':'하루','kind':'speech','text':'출발하자.'}]
 # Changing the plan marks the synopsis as out of date until it is rewritten.
 folder=a.kit/'episodes'/n['ep'];p=yaml.safe_load((folder/'plan.yaml').read_text(encoding='utf-8'));p['pages'][0]['cuts'][0]['description']='달라진 장면'
 (folder/'plan.yaml').write_text(yaml.safe_dump(p,allow_unicode=True),encoding='utf-8')
 assert series.story(a.studio,n)['stale']
 assert series.story_refresh(a.studio,n)['synopsis'] and not series.story(a.studio,n)['stale']

def test_story_of_an_original_plan_falls_back_to_page_notes(native):
 a,n=native;folder=a.kit/'episodes'/n['ep']
 (folder/'plan.yaml').write_text(yaml.safe_dump({'title':'옛 방식','cast':{'kael':'kael'},'pages':[{'note':'기 — 둥지에 들어선다','cuts':[{'who':['kael'],'scene':'The knight stands at the gate.','lines':[{'who':'kael','text':'여기가 마지막이다.'}]}]}]},allow_unicode=True),encoding='utf-8')
 st=series.story(a.studio,n);assert st['synopsis']=='기 — 둥지에 들어선다' and not st['written'] and st['pages'][0]['cuts'][0]['lines'][0]['text']=='여기가 마지막이다.'

def test_character_can_be_changed_for_the_whole_work(native,monkeypatch):
 import nk_studio_contract as C
 a,n=native;folder=made(a,n,monkeypatch);path=a.kit/'characters'/(n['ep']+'_hero.yaml')
 ch=yaml.safe_load(path.read_text(encoding='utf-8'));ch['assistant_ref']='abc';path.write_text(yaml.safe_dump(ch,allow_unicode=True),encoding='utf-8')
 for t in (folder/'.assistant'/'tasks').iterdir():atomic(t/'state.json',{'status':'done'})
 new={'key':'hero','name':'하루','appearance':'작은 흰 토끼, 노란 리본','personality':'','anima':'A small white rabbit with long ears and a yellow ribbon.','tags':'rabbit, quadruped, white fur, yellow ribbon','subject_type':'creature','compose_name':'small white rabbit'}
 model(a,monkeypatch,{'reply':'고칩니다','proposal':{'kind':'character','reason':'토끼로','characters':[new]}})
 p=send(a,n,'하루는 사람이 아니라 작은 토끼야')['proposal'];assert p['kind']=='character' and '모든 컷' in p['reason']
 jobs=len(a.app.jobs);a.studio.apply(dict(n,proposal=p['id']));saved=yaml.safe_load(path.read_text(encoding='utf-8'))
 assert saved['subject_type']=='creature' and 'rabbit' in saved['anima'] and 'assistant_ref' not in saved and len(a.app.jobs)==jobs+1
 assert a.studio.state(n)['tasks'][-1]['kind']=='charsheet'
 # A human-shaped animal person may be clothes-less; each cut can decide the clothes.
 bare=dict(new,subject_type='anthro',tags='1other, anthro, rabbit, white fur',anima='A rabbit person with white fur and long ears.')
 assert C.characters(a,[bare])[0]['subject_type']=='anthro'
 assert C.characters(a,[dict(bare,anima='A rabbit person with white fur wearing a blue coat.')])

def test_creature_is_spelled_out_as_an_animal(native):
 import nk_studio_contract as C
 a,_=native
 c=C.characters(a,[{'key':'popo','name':'포포','appearance':'작은 흰 토끼','personality':'','anima':'white fur, long ears, yellow ribbon','tags':'creature','subject_type':'creature','compose_name':'round white rabbit'}])[0]
 assert c['tags'].startswith('round white rabbit') and 'animal' in c['tags'] and 'creature' not in c['tags'].split(', ')
 assert c['anima'].startswith('A round white rabbit, an animal and not a person') and 'yellow ribbon' in c['anima']
 d=C.characters(a,[dict(c,appearance='x',personality='')])[0];assert d['anima']==c['anima'] and d['tags']==c['tags']

def test_draw_range_follows_the_users_words():
 cuts=[{'id':i,'img':'x' if i==1 else None} for i in range(1,81)]
 f=series.draw_until
 assert f('2번부터 8번 컷까지 이어서 그려줘',cuts)==8 and f('10컷까지 그려줘',cuts)==10 and f('2~5번 그려줘',cuts)==5
 assert f('5컷 더 그려줘',cuts)==6 and f('나머지 전부 그려줘',cuts)==0 and f('다음 컷 그려줘',cuts) is None

def test_fixing_one_cut_draws_only_that_cut(tmp_path,monkeypatch):
 # Upstream 'fix' reruns the whole episode afterwards; in a partly drawn long episode that drew every missing cut.
 import nk_studio_tasks as T,nk_auto,nk_webtoon as W
 monkeypatch.setenv('NK_HOME',str(tmp_path));tf=tmp_path/'episodes'/'work_a'/'.assistant'/'tasks'/'task_a';tf.mkdir(parents=True)
 atomic(tf/'task.json',{'kind':'fix','args':['ep','fix','work_a','3'],'cuts':[3]});drawn=[]
 monkeypatch.setattr(W,'load_conti',lambda *a,**k:{'cuts':[{'id':i} for i in range(1,81)]})
 monkeypatch.setattr(nk_auto,'step_make_anima',lambda nk,kit,w,ns,conti,rec:drawn.extend(c['id'] for c in conti['cuts']) or 0)
 whole=nk_auto.run
 class Comfy:pass
 nk=SimpleNamespace(Comfy=Comfy,main=lambda:nk_auto.run(None,None,None))
 T.run(nk,str(tmp_path),SimpleNamespace(ep='work_a',task='task_a'))
 assert drawn==[3] and nk_auto.run is whole and json.loads((tf/'state.json').read_text(encoding='utf-8'))['status']=='done'

def test_size_difference_is_written_into_shared_cuts():
 chars=[{'key':'kid','anima':'A boy with black hair','compose_name':'black-haired boy'},{'key':'wolf','anima':'A giant wolf with grey fur','compose_name':'giant grey wolf'},{'key':'bun','anima':'A small white rabbit','compose_name':'small white rabbit'}]
 cuts=[{'who':['kid','wolf'],'scene':'they face each other.'},{'who':['kid'],'scene':'alone'},{'who':['bun','kid'],'scene':'the rabbit sits on his shoulder'},{'who':['kid','wolf'],'scene':'the wolf towers over the boy'}]
 series.size_notes(chars,cuts)
 assert cuts[0]['scene']=='they face each other, the giant grey wolf is far larger than the black-haired boy and towers over it'
 assert cuts[1]['scene']=='alone' and cuts[2]['scene'].endswith('the black-haired boy is far larger than the small white rabbit') and cuts[3]['scene']=='the wolf towers over the boy'

def test_poor_batches_are_named_for_a_retry():
 ok=[dict(cut(i),scene='She walks along the platform past wooden benches toward the train.') for i in range(1,5)]
 assert series.weak(ok)==''
 assert 'scene' in series.weak([dict(c,scene='the leap') for c in ok]) and '대사' in series.weak([dict(c,lines=[]) for c in ok])
 assert '연달아' in series.weak([dict(c,shot='face') for c in ok])

def test_new_episode_is_planned_from_its_first_cut(native,monkeypatch):
 a,n=native;batches=[]
 def fake(messages,schema=None):
  if schema is series.OUTLINE_SCHEMA:
   ask=json.loads(messages[1]['content']);assert ask['segments'][0].startswith('1~8') and 'draft_opening' not in ask
   return {'reply':'','setting':'quiet seaside town in early morning','beats':['사건 %d'%i for i in range(len(ask['segments']))]}
  if schema is series.BATCH_SCHEMA:
   ask=json.loads(messages[1]['content']);batches.append(ask);k=int(re.search(r'\((\d+)개\)',ask['write']).group(1))
   return {'reply':'','locations':{},'cuts':[dict(cut(len(ask['story_so_far'])+i+1),scene='She walks along the platform past wooden benches toward the train.') for i in range(k)]}
  return {'reply':'설정','proposal':create()}
 monkeypatch.setattr(a,'_ollama',fake)
 p=send(a,n,'20컷 분량으로 만들어줘')['proposal']
 assert p['count']==20 and len(batches)==3 and batches[0]['write'].startswith('1~8') and batches[0]['now'].endswith('사건 0') and 'draft' not in batches[0]
 assert p['outline'][0]=='1번째 걸음' and all('quiet seaside town' in v for v in p['plan']['locations'].values())

def test_creature_name_must_be_its_own_species(native):
 a,_=native;wolf={'key':'wolf','name':'늑대','appearance':'큰 흰 늑대','personality':'','anima':'A giant white wolf with a blue crystal horn','tags':'giant wolf, white fur','subject_type':'creature','compose_name':'giant silver deer'}
 with pytest.raises(ValueError,match='compose_name'):contract.characters(a,[wolf])
 assert contract.characters(a,[dict(wolf,compose_name='giant white wolf')])[0]['compose_name']=='giant white wolf'

def test_plot_steps_the_user_wrote_become_the_plan():
 r='판타지 만화 30컷. 주인공: 카일. 줄거리: 늑대를 추적해 마주친다 → 첫 공격이 튕긴다 → 벽에 몰린다 → 약점을 알아챈다 → 뛰어올라 쓰러뜨린다 → 더 큰 울음소리가 들린다. 그림체는 애니메이션풍.'
 b=series.stages(r,4)
 assert len(b)==4 and b[0].startswith('늑대를 추적해 마주친다') and b[-1].endswith('더 큰 울음소리가 들린다') and '그림체' not in b[-1]
 assert len(series.stages(r,8))==8 and series.stages('그냥 재미있게 만들어줘',4)==[]

def test_standing_duo_cuts_and_repeated_lines_are_named():
 base=dict(cut(1),scene='The wolf slams its paw down on the raised sword of the boy in the snow.')
 duo=lambda scene:dict(base,who=['a','b'],scene=scene)
 assert series.weak([duo('Kyle stands small before the wolf in the ruined courtyard.'),duo('The boy looks up at the wolf standing over him.'),base])==''
 assert '한 명으로' in series.weak([dict(duo('The wolf pins the boy against the wall with one paw.'),shot='waist'),base,base])
 assert series.weak([dict(duo('The wolf pins the boy against the wall with one paw.'),shot='wide'),base])==''
 assert '1, 2, 3번째' in series.weak([dict(duo('The boy blocks the fangs with his sword.'),shot='wide',angle=a) for a in ('eye','low','high')])
 assert '다시 썼습니다' in series.weak([dict(base,lines=[{'kind':'shout','text':'지금이다!'}])],{'지금이다!'})

def test_size_note_uses_the_stated_ratio():
 chars=[{'key':'k','anima':'A boy','compose_name':'black-haired boy'},{'key':'w','anima':'A giant white wolf three times taller than a man','compose_name':'giant white wolf'}]
 cuts=[{'who':['k','w'],'shot':'wide','scene':'they clash.'},{'who':['k','w'],'shot':'waist','scene':'they clash.'}];series.size_notes(chars,cuts)
 assert cuts[0]['scene']=='they clash, the giant white wolf is three times taller than the black-haired boy, who only reaches its foreleg'
 assert cuts[1]['scene'].endswith('three times taller than the black-haired boy and towers over it')

def test_creature_name_may_join_or_drop_the_species_word(native):
 a,_=native;wolf={'key':'wolf','name':'늑대','appearance':'큰 흰 늑대','personality':'','anima':'A giant white wolf with a blue crystal horn','tags':'giant wolf, white fur','subject_type':'creature','compose_name':'Frostwolf'}
 assert contract.characters(a,[wolf])[0]['compose_name']=='Frostwolf'
 with pytest.raises(ValueError,match='compose_name'):contract.characters(a,[dict(wolf,compose_name='silver deer spirit')])

def test_a_fight_needs_one_cut_with_both():
 one=lambda who,shot:dict(cut(1),who=[who],shot=shot,scene='The boy walks slowly through the deep snow of the ruined castle.')
 batch=[one('a','wide'),one('b','full'),one('a','face'),one('b','knee'),one('a','waist'),one('b','eyes')]
 assert '함께' in series.weak(batch) and series.weak(batch[:5]+[dict(batch[5],who=['a','b'],shot='wide')])==''

def test_helping_hands_are_not_taken_for_a_fight():
 base=dict(cut(1),scene='He stands behind his friend and presses one hand on the back of the friend who is a bit nervous.')
 assert series.weak([dict(base,who=['a','b'],shot=a) for a in ('waist','knee','waist','knee')])==''

def test_characters_are_called_by_their_look_in_pictures():
 chars=[{'key':'boy_a','compose_name':'black-haired boy'},{'key':'a','compose_name':'tall man'}]
 cuts=[{'scene':'Boy A places his hands on a bench near boy_a.','action':'BOY-A squats'}];series.by_look(chars,cuts)
 assert cuts[0]=={'scene':'the black-haired boy places his hands on a bench near the black-haired boy.','action':'the black-haired boy squats'}

def test_pose_comes_from_the_text_unless_the_cut_only_stands_or_looks():
 import nk_studio_pose as P
 cut=lambda act:{'scene':'solo','anima_act':act}
 for act in ('the boy performs a deep squat with a barbell across his shoulders','the knight leaps from the broken tower and swings his sword down','she kneads the dough on the wooden counter','he lies flat on the bench gripping the bar','the girl sits at the piano and plays'):
  assert P.wants_draft(cut(act)),act
 for act in ('The delivery boy stands on a high cliff, looking at the huge moon.','They walk along the canyon floor.','She watches him with a warm smile.'):
  assert not P.wants_draft(cut(act)),act
 class Kit:
  @staticmethod
  def plan_pose(c):return ('stand_single','a',None,False)
 P.install(Kit);P.install(Kit)
 assert Kit.plan_pose(dict(cut('he lies flat on the bench gripping the bar'),_free_pose=True))[0]=='dw'
 assert Kit.plan_pose(cut('he lies flat on the bench gripping the bar'))[0]=='stand_single'
 assert Kit.plan_pose(dict(cut('They walk along the canyon floor.'),_free_pose=True))[0]=='stand_single'
def test_people_at_work_keep_their_eyes_on_the_work_and_their_own_action():
 import nk_studio_pose as P
 A,B='the black hair boy','the brown hair boy'
 cut={'_free_pose':True,'scene':'duo, 2boys, squat form correction','anima_act':f'{B} squats low with a barbell across his shoulders. {A} stands close behind him and grips both sides of his waist.'}
 assert P.gaze_sentence(cut,2)==P.GAZE and P.gaze_sentence(cut,1)==P.GAZE_SOLO
 assert P.gaze_sentence(dict(cut,anima_act='the black hair boy squats and looks at the mirror.'),1)==''
 assert P.gaze_sentence(dict(cut,_free_pose=False),2)=='' and P.gaze_sentence({'_free_pose':True,'anima_act':'They walk along the canyon floor.'},2)==''
 a={'compose_name':'black hair boy'};b={'compose_name':'brown hair boy'}
 assert P.own_action(cut,b)=='the brown hair boy squats low with a barbell across his shoulders.'
 assert P.own_action(cut,a)=='the black hair boy stands close behind him and grips both sides of his waist.'
 assert P.own_action(dict(cut,_free_pose=False),a)==''

def finish(folder):
 for t in (folder/'.assistant'/'tasks').iterdir():atomic(t/'state.json',{'status':'done'})

def test_asking_for_a_new_plan_replaces_it_and_keeps_the_old_one(native,monkeypatch):
 a,n=native;folder=made(a,n,monkeypatch);finish(folder);path=a.kit/'characters'/(n['ep']+'_hero.yaml')
 ch=yaml.safe_load(path.read_text(encoding='utf-8'));ch['assistant_ref']='none';path.write_text(yaml.safe_dump(ch,allow_unicode=True),encoding='utf-8')
 (folder/'cuts').mkdir();(folder/'cuts'/'cut01.png').write_bytes(b'old picture');(folder/'poses').mkdir();(folder/'poses'/'cut01_draft.png').write_bytes(b'p')
 old=(folder/'conti.yaml').read_text(encoding='utf-8')
 fresh=create();fresh['plan']['pages'][0]['cuts'][0]['description']='완전히 새로운 첫 장면';fresh['characters'][0]['anima']='A different person entirely with red hair.'
 # The model answers with 'create'; on a work that has a plan and a request for a new story that is a rewrite.
 model(a,monkeypatch,{'reply':'콘티를 새로 썼습니다.','proposal':fresh})
 jobs=len(a.app.jobs);state=send(a,n,'콘티가 마음에 안 들어. 처음부터 다시 써줘');p=state['proposal']
 assert p['kind']=='rewrite' and p['have']==2 and p['drawn']==1 and p['new_keys']==[] and '아직 적용 전' in state['messages'][-1]['text']
 assert (folder/'conti.yaml').read_text(encoding='utf-8')==old and (folder/'cuts'/'cut01.png').exists()      # nothing changes before approval
 a.studio.apply(dict(n,proposal=p['id']));state=a.studio.state(n)
 assert state['proposal'] is None and len(a.app.jobs)==jobs and '새로 썼습니다' in state['messages'][-1]['text']
 assert '완전히 새로운 첫 장면' in (folder/'plan.yaml').read_text(encoding='utf-8') and not (folder/'cuts').exists() and not (folder/'poses').exists()
 kept=[d for d in (folder/'.assistant').iterdir() if d.name.startswith('rewrite_')]
 assert len(kept)==1 and (kept[0]/'cuts'/'cut01.png').read_bytes()==b'old picture' and (kept[0]/'conti.yaml').read_text(encoding='utf-8')==old
 saved=yaml.safe_load(path.read_text(encoding='utf-8'));assert saved['assistant_ref']=='none' and 'green jacket' in saved['anima']      # the character is untouched
 assert [c['img'] for c in state['context_cuts']]==[None,None]
 # The same answer without a request for a new story is still refused: a plan is never overwritten by accident.
 model(a,monkeypatch,{'reply':'새 작품','proposal':create()})
 state=send(a,n,'이 장면 분위기 어때 보여');assert state['proposal'] is None and '막혀' in state['messages'][-1]['text']

def test_reference_pictures_can_be_made_again_without_changing_the_character(native,monkeypatch):
 a,n=native;folder=made(a,n,monkeypatch);finish(folder);path=a.kit/'characters'/(n['ep']+'_hero.yaml')
 ch=yaml.safe_load(path.read_text(encoding='utf-8'));ch['assistant_ref']='abc';path.write_text(yaml.safe_dump(ch,allow_unicode=True),encoding='utf-8')
 model(a,monkeypatch,{'reply':'다시 만들겠습니다','proposal':{'kind':'recast','reason':'','keys':['하루']}})
 jobs=len(a.app.jobs);state=send(a,n,'설정은 그대로 두고 기준 그림만 다시 만들어줘')
 saved=yaml.safe_load(path.read_text(encoding='utf-8'))
 assert state['proposal'] is None and len(a.app.jobs)==jobs+1 and state['tasks'][-1]['kind']=='charsheet' and state['tasks'][-1]['chars']==['hero']
 assert 'assistant_ref' not in saved and saved['anima']==ch['anima'] and '접수했습니다' in state['messages'][-1]['text']
 finish(folder);model(a,monkeypatch,{'reply':'','proposal':{'kind':'recast','reason':'','keys':['없는사람']}})
 state=send(a,n,'없는사람 그림만 다시 뽑아줘');assert state['proposal'] is None and '없는 인물' in state['messages'][-1]['text']

def test_a_request_answered_with_words_only_says_nothing_changed(native,monkeypatch):
 a,n=native;folder=made(a,n,monkeypatch);finish(folder);seen=[]
 def talk(messages,schema=None):
  seen.append(messages[-1]['content']);return {'reply':'주인공의 머리를 짧게 바꿨습니다.','proposal':None}
 monkeypatch.setattr(a,'_ollama',talk)
 state=send(a,n,'주인공 머리를 짧게 바꿔줘');text_=state['messages'][-1]['text']
 assert state['proposal'] is None and '실제로 바뀐 것은 없습니다' in text_ and len(seen)==2 and 'proposal이 없어서' in seen[1]      # asked once more, then told the truth
 seen.clear();state=send(a,n,'주인공 머리가 좀 길어 보이네');assert len(seen)==1 and '실제로 바뀐 것은 없습니다' not in state['messages'][-1]['text']
 # Planning talk on a work with no plan and no saved settings is not held to this.
 m=a.studio.new({});seen.clear();state=send(a,m,'주인공을 소년으로 바꿔줘');assert len(seen)==1 and '실제로 바뀐 것은 없습니다' not in state['messages'][-1]['text']

def test_this_cut_means_the_cut_open_in_the_editor(native,monkeypatch):
 a,n=native;folder=made(a,n,monkeypatch);finish(folder)
 path=a.kit/'characters'/(n['ep']+'_hero.yaml');ch=yaml.safe_load(path.read_text(encoding='utf-8'));ch['assistant_ref']='none';path.write_text(yaml.safe_dump(ch,allow_unicode=True),encoding='utf-8')
 monkeypatch.setattr(a.app,'make_job',lambda b:(['ep','fix',b['ep'],str(b['cut'])],'수정','0'),raising=False)
 model(a,monkeypatch,{'reply':'','proposal':{'kind':'fix','cut':2,'reason':'','sentence':''}})
 state=send(a,n,'이 컷 다시 그려줘',focus=2);user=[m for m in state['messages'] if m['role']=='user'][-1]
 assert user['cuts']==[2] and state['tasks'][-1]['cuts']==[2]
 finish(folder);state=send(a,n,'전체적으로 어때 보여',focus=2);assert [m for m in state['messages'] if m['role']=='user'][-1]['cuts']==[]

def test_drawing_a_cut_of_an_existing_plan_is_a_drawing_job(native,monkeypatch):
 a,n=native;folder=made(a,n,monkeypatch);finish(folder)
 path=a.kit/'characters'/(n['ep']+'_hero.yaml');ch=yaml.safe_load(path.read_text(encoding='utf-8'));ch['assistant_ref']='none';path.write_text(yaml.safe_dump(ch,allow_unicode=True),encoding='utf-8')
 # The model answered 'create' to '1번 컷 그려줘' on a work whose plan was just rewritten.
 model(a,monkeypatch,{'reply':'첫 컷을 시작합니다','proposal':create()})
 jobs=len(a.app.jobs);state=send(a,n,'1번 컷 그려줘')
 assert state['proposal'] is None and len(a.app.jobs)==jobs+1 and state['tasks'][-1]['cuts']==[1] and (folder/'plan.yaml').exists()
 finish(folder);state=send(a,n,'10컷 더 이어서 그려줘');assert not state['tasks'][-1]['cuts']==[2]      # asking for more cuts is still about the plan

def test_a_short_go_ahead_runs_the_waiting_job_without_asking_the_model_again(native,monkeypatch):
 a,n=native;calls=model(a,monkeypatch,{'reply':'설정','proposal':create()})
 state=send(a,n,'구성해줘');assert state['proposal'] and not a.app.jobs
 before=len(calls);state=send(a,n,'진행');assert len(calls)==before and state['proposal'] is None and len(a.app.jobs)==1
 from nk_studio_assistant import yes
 assert all(yes(t) for t in ('응','좋아 해줘','ok','작업하자','그래')) and not any(yes(t) for t in ('2','아니 잠깐','좋아 근데 주인공 머리는 길게','네 맞아요'))

def test_hands_off_mode_runs_what_the_assistant_prepared(native,monkeypatch):
 a,n=native;model(a,monkeypatch,{'reply':'설정','proposal':create()})
 state=send(a,n,'학교 일상물로 구성해줘',auto=True)
 assert state['proposal'] is None and len(a.app.jobs)==1 and state['tasks'][-1]['kind']=='charsheet' and '아직 적용 전' not in ' '.join(m['text'] for m in state['messages'])

def test_asking_for_a_new_look_redesigns_the_character_instead_of_redrawing_the_same_one(native,monkeypatch):
 a,n=native;folder=made(a,n,monkeypatch);finish(folder);path=a.kit/'characters'/(n['ep']+'_hero.yaml');seen=[]
 new=dict(CHAR,appearance='은색 단발, 흰 셔츠와 남색 바지',anima='A cute teenage girl with a silver bob cut and blue eyes, wearing a white shirt, navy trousers and white sneakers.',tags='1girl, silver hair, bob cut, white shirt',subject_type='human',compose_name='silver hair girl')
 near=dict(CHAR,subject_type='human',compose_name='black-haired woman',anima='A young woman with short black hair, green eyes and a green jacket.',tags='1girl, short black hair, green jacket')
 answers=[{'reply':'다시 뽑습니다','proposal':{'kind':'recast','reason':'','keys':[]}},      # the same settings again: nearly the same picture
          {'reply':'거의 같음','proposal':{'kind':'character','reason':'','characters':[near]}},      # one word changed: the same person
          {'reply':'새 디자인','proposal':{'kind':'character','reason':'','characters':[new]}}]
 def fake(messages,schema=None):
  seen.append(messages[-1]['content']);return answers[min(len(seen)-1,2)]
 monkeypatch.setattr(a,'_ollama',fake)
 jobs=len(a.app.jobs);state=send(a,n,'주인공을 귀여운 미소녀로 새로 그려줘');saved=yaml.safe_load(path.read_text(encoding='utf-8'))
 assert "'character'로 바꿔" in seen[1] and '뚜렷하게 다르게' in seen[1] and '거의 같습니다' in seen[2]
 assert 'silver bob' in saved['anima'] and len(a.app.jobs)==jobs+1 and state['tasks'][-1]['kind']=='charsheet'
 # Writing the same look again is not a redesign.
 finish(folder);monkeypatch.setattr(a,'_ollama',lambda messages,schema=None:{'reply':'','proposal':{'kind':'character','reason':'','characters':[new]}})
 state=send(a,n,'주인공 외형을 완전히 다르게 바꿔줘');assert '같습니다' in state['messages'][-1]['text'] and len(a.app.jobs)==jobs+1
 assert contract.characters(a,[{'key':'ha','name':'하준','appearance':'차분한 얼굴의 소년','personality':'','anima':'A slim teenage boy with a calm face, slightly long black hair.','tags':'1boy, teenage','subject_type':'human','compose_name':'black-haired boy'}])

def test_a_new_look_must_differ_in_more_than_a_word(native,monkeypatch):
 a,n=native;folder=made(a,n,monkeypatch);finish(folder);path=a.kit/'characters'/(n['ep']+'_hero.yaml');seen=[]
 base=dict(CHAR,subject_type='human',compose_name='black hair woman')
 answers=[{'reply':'','proposal':{'kind':'character','reason':'','characters':[dict(base,anima='A cute young woman with short black hair and a green jacket.')]}},
          {'reply':'','proposal':{'kind':'character','reason':'','characters':[dict(base,appearance='긴 금발, 흰 원피스',anima='A cute girl with long wavy blonde hair, large blue eyes and a round face, wearing a white dress and red shoes.',tags='1girl, long blonde hair, white dress',compose_name='blonde girl')]}}]
 def fake(messages,schema=None):
  seen.append(messages[-1]['content']);return answers[min(len(seen)-1,1)]
 monkeypatch.setattr(a,'_ollama',fake)
 state=send(a,n,'주인공을 귀여운 미소녀로 진행해줘',auto=True)
 assert '거의 같습니다' in seen[1] and 'blonde' in yaml.safe_load(path.read_text(encoding='utf-8'))['anima'] and state['tasks'][-1]['kind']=='charsheet'
 # Naming one feature is a small edit, and a small change is right.
 finish(folder);small=dict(base,anima='A cute girl with short wavy blonde hair, large blue eyes and a round face, wearing a white dress and red shoes.',tags='1girl, short blonde hair, white dress',compose_name='blonde girl')
 monkeypatch.setattr(a,'_ollama',lambda messages,schema=None:{'reply':'','proposal':{'kind':'character','reason':'','characters':[small]}})
 send(a,n,'주인공 머리를 짧게 바꿔줘');assert 'short wavy' in yaml.safe_load(path.read_text(encoding='utf-8'))['anima']


def test_generation_resolves_display_names_across_the_cut(native, monkeypatch):
 a,n=native
 q=create()
 other=dict(CHAR,key='kai',name='카이')
 q['characters'].append(other)
 first=flat(q['plan'])[0]
 first.update(who=['하루',' HERO / 카이 '],lines=[{'who':'카이','text':'먼저 가자.'}],
              wear={'카이':'blue coat'},wear_neg={'하루':'hat'})
 model(a,monkeypatch,{'reply':'','proposal':q})
 state=send(a,n,'생성')
 assert len(a.app.jobs)==1 and state['tasks'][0]['kind']=='charsheet'
 saved=flat(yaml.safe_load((a.kit/'episodes'/n['ep']/'plan.yaml').read_text(encoding='utf-8')))[0]
 assert saved['who']==['hero','kai'] and saved['lines'][0]['who']=='kai'
 assert saved['wear']=={'kai':'blue coat'} and saved['wear_neg']=={'hero':'hat'}


def test_unknown_name_repairs_only_the_rejected_shot(native, monkeypatch):
 a,n=native
 q=create()
 first=flat(q['plan'])[0]
 first.update(who=['haru'],lines=[{'who':'haru','text':'같이 가자.'}])
 q['plan']['pages'][0]['cuts'] += [dict(cut(i),who=['haru']) for i in range(3,8)]
 corrections=[]
 def answer(messages,schema):
  if 'names' in schema['properties']:
   context=json.loads(messages[-1]['content'])
   assert context['registered']=={'hero':'하루'} and len(context['cuts'])==6
   corrections.append(1)
   return {'reply':'','names':{'haru':'hero'}}
  return {'reply':'','proposal':q}
 monkeypatch.setattr(a,'_ollama',answer)
 p=send(a,n,'작품 기획')['proposal']
 assert p['plan']['pages'][0]['cuts'][0]['who']==['hero']
 assert flat(p['plan'])[0]['lines']==[{'who':'hero','kind':'speech','text':'같이 가자.'}]
 assert flat(p['plan'])[1]['description']==flat(q['plan'])[1]['description']
 assert all(c['who']==['hero'] for c in flat(p['plan'])[2:])
 assert corrections==[1] and first['who']==['haru'] and not a.app.jobs


def test_small_attached_look_refinement_survives_a_short_followup(native, monkeypatch):
 a,n=native
 folder=made(a,n,monkeypatch);finish(folder)
 from test_assistant import image_bytes
 ref=a.images.put(image_bytes(),'눈매 참고.png')
 model(a,monkeypatch,{'reply':'눈매를 기준으로 하겠습니다.','proposal':None})
 send(a,n,'이 그림의 인물 인상을 참고해',attachments=[ref])
 row=dict(CHAR,anima=CHAR['anima'].replace('woman','woman with downturned eyes'),tags=CHAR['tags']+', downturned eyes')
 model(a,monkeypatch,{'reply':'','proposal':{'kind':'character','characters':[row]}})
 state=send(a,n,'다시 작업해줘')
 saved=yaml.safe_load((a.kit/'characters'/(n['ep']+'_hero.yaml')).read_text(encoding='utf-8'))
 assert 'downturned eyes' in saved['anima'] and state['tasks'][-1]['chars']==['hero']


def test_three_visible_characters_keep_their_lines_in_successive_shots(native, monkeypatch):
 a,n=native
 q=create()
 q['characters'] += [dict(CHAR,key='kai',name='카이'),dict(CHAR,key='min',name='민')]
 group=flat(q['plan'])[0]
 group['who']=['hero','kai','min']
 group['lines']=[{'kind':'speech','who':k,'text':k+'!'} for k in group['who']]
 def answer(messages,schema):
  if 'shots' in schema['properties']:
   frames={'1':dict(group,scene='Two friends wait on the platform.'),
           '2':dict(group,scene='Min waves from the train.')}
   return {'reply':'','shots':frames}
  return {'reply':'','proposal':q}
 monkeypatch.setattr(a,'_ollama',answer)
 cuts=flat(send(a,n,'세 사람이 만나는 이야기')['proposal']['plan'])
 assert [c['who'] for c in cuts]==[['hero','kai'],['min'],[]]
 assert [line for c in cuts for line in c['lines']]==group['lines']
 one=a.studio.new({})
 state=send(a,one,'세 명을 같은 화면에 그려줘',auto=True)
 assert state['awaiting'] and not state['proposal'] and not a.app.jobs and '나눠도 될까요' in state['messages'][-1]['text']


def test_plain_draw_recovers_when_model_returns_only_prose(native, monkeypatch):
 a,n=native
 folder=made(a,n,monkeypatch);finish(folder)
 path=a.kit/'characters'/(n['ep']+'_hero.yaml')
 ch=yaml.safe_load(path.read_text(encoding='utf-8'));ch['assistant_ref']='none'
 path.write_text(yaml.safe_dump(ch,allow_unicode=True),encoding='utf-8')
 model(a,monkeypatch,{'reply':'그려 드릴게요.','proposal':None})
 state=send(a,n,'2번 컷 그려줘')
 assert state['tasks'][-1]['cuts']==[2] and state['tasks'][-1]['kind']=='next'
