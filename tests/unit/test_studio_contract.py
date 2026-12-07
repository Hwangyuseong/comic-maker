"""Regression cases from the native assistant's duplicated boy / missing deer incident."""
import copy,json,base64
from io import BytesIO
from types import SimpleNamespace
import pytest,yaml
from PIL import Image
from test_studio_execution import native,proposal,send,wait
from nk_assistant import atomic,read_json
import nk_studio_contract as C

BOY={'key':'hero','name':'소년','appearance':'검은 머리 소년','personality':'호기심','anima':'A human boy with black hair and a dusty grey robe.','tags':'1boy, black hair, grey robe','subject_type':'human','compose_name':'black-haired boy'}
DEER={'key':'spirit','name':'영물','appearance':'은하수 털을 가진 사슴 영물','personality':'온화함','anima':'A giant quadrupedal deer with luminous silver fur and branching antlers.','tags':'deer, quadruped, silver fur, antlers','subject_type':'creature','compose_name':'giant celestial deer'}

def duo():
 q=proposal();q['characters']=[copy.deepcopy(BOY),copy.deepcopy(DEER)];q['reference_mode']='style';q['format']='strip'
 q['plan']['pages'][0]['cuts']=q['plan']['pages'][0]['cuts'][:1]
 cut=q['plan']['pages'][0]['cuts'][0];cut.update(who=['hero','spirit'],action='looking up at the deer',scene='The boy looks up at the giant deer in the forest.',description='소년이 거대한 사슴을 올려다봄',lines=[])
 return q

def attachment(a):
 raw=BytesIO();Image.new('RGB',(12,12),'green').save(raw,format='PNG');return a.images.put(raw.getvalue(),'reference.png')

@pytest.mark.parametrize('field,value',[('anima','눈을 번쩍 뜨며 놀라는 표정'),('tags','black hair, dusty clothes'),('subject_type','unknown')])
def test_invalid_character_blocks_registration(native,monkeypatch,field,value):
 a,n=native;q=duo();q['characters'][0][field]=value
 monkeypatch.setattr(a,'_ollama',lambda *args,**kw:{'reply':'준비','proposal':q})
 state=send(a,n,'진행하자')
 # The blocked proposal is reported inside the reply instead of erasing it.
 assert state['status']=='idle' and not state['proposal'] and not a.app.jobs
 assert state['messages'][-1]['text'].startswith('준비') and '⚠' in state['messages'][-1]['text']
 assert not (a.kit/'episodes'/n['ep']/'conti.yaml').exists()
 assert not (a.kit/'characters').exists()

def test_creature_cannot_be_typed_as_girl(native):
 a,_=native;ch=dict(DEER,tags='1girl, deer, silver fur')
 with pytest.raises(ValueError,match='사람/수인'):C.characters(a,[ch])

@pytest.mark.parametrize('field',['action','scene'])
def test_korean_action_never_reaches_english_generation(native,field):
 a,n=native;q=duo();q['plan']['pages'][0]['cuts'][0][field]='소년이 영물을 바라본다'
 with pytest.raises(ValueError,match='영어'):a.studio.validate(q,{'cuts':[]},[],'v')

def test_style_intent_overrides_model_and_does_not_upload_reference(native,monkeypatch):
 import nk_studio_reference as R
 a,n=native;q=duo();q['reference_mode']='character'
 monkeypatch.setattr(a,'_ollama',lambda *args,**kw:{'reply':'준비','proposal':q})
 monkeypatch.setattr(R,'preflight',lambda *args:pytest.fail('style analysis must not load adapter'))
 a.studio.chat(dict(n,text='이 그림체의 화풍을 가진 웹툰을 만들고 싶어',attachments=[attachment(a)]));wait(a)
 state=send(a,n,'진행하자');assert len(a.app.jobs)==1
 folder=a.kit/'episodes'/n['ep'];conti=yaml.safe_load((folder/'conti.yaml').read_text(encoding='utf-8'))
 assert conti['format']=='strip' and conti['assistant_reference_mode']=='style' and 'assistant_refs' not in conti
 assert R.reference_input(None,a.kit,dict(conti,assistant_refs=['stale']),n['ep'],None) is None
 assert any('이미지 자체' in m['text'] for m in state['messages'])
 boy=yaml.safe_load((a.kit/'characters'/(n['ep']+'_hero.yaml')).read_text(encoding='utf-8'))
 deer=yaml.safe_load((a.kit/'characters'/(n['ep']+'_spirit.yaml')).read_text(encoding='utf-8'))
 assert boy['compose_name']=='black-haired boy' and deer['subject_type']=='creature'

def test_single_cut_attaches_current_result_and_reaches_model(native,monkeypatch):
 a,n=native;im=attachment(a);raw=a.images.read(im['id']);seen=[]
 monkeypatch.setattr(a.app,'episode',lambda *args:{'title':'결과','cuts':[{'id':1,'scene':'boy and deer','img':'cut01.png'}]})
 a.app.image=lambda *args:(raw,'image/png')
 def model(messages,**kw):seen.extend(messages);return {'reply':'사슴 대신 같은 사람이 보입니다.','proposal':None}
 monkeypatch.setattr(a,'_ollama',model)
 a.studio.chat(dict(n,text='같은 사람이 왜 두 명이야?',cuts=[],view_cuts=True));wait(a)
 state=a.studio.state(n);user=state['messages'][0]
 assert user['cuts']==user['viewed_cuts']==[1]
 assert seen[-1]['images']==[base64.b64encode(raw).decode()]
 assert '현재 그림' in seen[-1]['content'] and not state['error']

def test_multiple_cuts_are_not_arbitrarily_selected():
 cuts=[{'id':1},{'id':2}]
 assert C.resolve_cuts([],cuts,'이상해')==[]
 assert C.resolve_cuts([],cuts,'2번 컷 확인해줘')==[2]
 assert C.resolve_cuts([1],cuts,'확인해줘')==[1]
 # A missing cut number no longer blocks the message; the assistant answers about it.
 assert C.resolve_cuts([],cuts,'3번 컷 확인해줘')==[]
 assert C.resolve_cuts([],cuts,'8컷 분량으로 8컷까지 진행해줘')==[] and C.resolve_cuts([],[],'8컷까지')==[]
 assert C.resolve_cuts([],cuts,'2번째 컷 봐줘')==[2]

def test_creature_skips_human_controls_in_actual_graph(native,monkeypatch):
 import argparse,nk,nk_animacut as A,nk_animatest,nk_pose,nk_pose3d_auto as P3,nk_webtoon as W
 a,n=native;folder=a.kit/'episodes'/n['ep']
 boy=C.char_file(BOY,'boy');deer=C.char_file(DEER,'deer')
 cut={'id':1,'shot':'waist','scene':'duo, forest','_roles':[({'pos':''},boy),({'pos':''},deer)]}
 monkeypatch.setattr(W,'load_conti',lambda *args:{'cuts':[cut],'pose3d':'capsule'})
 monkeypatch.setattr(W,'ep_dir',lambda *args:str(folder));monkeypatch.setattr(W,'tag_report',lambda *args:None)
 monkeypatch.setattr(W,'_final_file',lambda *args:str(folder/'cuts'/'cut01.png'))
 monkeypatch.setattr(nk_pose,'_cut_prompt',lambda *args:({'size':'832x1216'},BOY['anima']+' '+DEER['anima'],None))
 monkeypatch.setattr(P3,'plan_pose',lambda *args:pytest.fail('human pose requested for deer'))
 got=[];original=nk_animatest.graph
 def graph(settings,text,*args):got.append((settings,text));return original(settings,text,*args)
 monkeypatch.setattr(nk_animatest,'graph',graph)
 A.run(nk,str(a.kit),argparse.Namespace(ep=n['ep'],cuts=[],unet='u',steps='30',cfg='4.5',sampler='er_sde',shift=None,artist=None,seed='500',force=False,dry=True,neg_extra=None,nolora=False))
 settings,text=got[0]
 assert 'lllite' not in settings and '_regions' not in settings and '1girl' not in text and 'collarbones' not in text
 assert 'quadrupedal deer' in text
 assert A.humanoid_pose_allowed(W,{'_roles':[({},boy),({},boy)]})

def test_legacy_invalid_settings_require_repair_and_repair_is_scoped(native,monkeypatch):
 from nk_studio_tasks import register_work,repair_work
 a,n=native;_,_,fp=a.studio.target(n);d=a.studio.read(fp);q=duo();register_work(a.studio,n['root'],n['ep'],q,[],d)
 folder=a.kit/'episodes'/n['ep'];path=a.kit/'characters'/(n['ep']+'_spirit.yaml')
 bad=yaml.safe_load(path.read_text(encoding='utf-8'));bad['anima']='부드럽게 빛나며 소년을 내려다봄';path.write_text(yaml.safe_dump(bad,allow_unicode=True),encoding='utf-8')
 with pytest.raises(ValueError,match='repair'):a.studio.validate_for_work({'kind':'fix','cut':1,'reason':'retry','sentence':''},{'cuts':[{'id':1}]},[1],'v',n['root'],n['ep'])
 repair={'kind':'repair','cut':1,'reason':'영물 외형 교정','characters':[DEER],'scene':q['plan']['pages'][0]['cuts'][0],'reference_mode':'keep','style':''}
 clean=a.studio.validate_for_work(repair,{'cuts':[{'id':1}]},[1],a.studio.signature(n['root'],n['ep']),n['root'],n['ep'])
 assert not a.app.jobs and yaml.safe_load(path.read_text(encoding='utf-8'))['anima']==bad['anima']
 d['proposal']=clean;atomic(fp,d);a.app.make_job=lambda b:(["ep","fix",b['ep'],str(b['cut'])],'수정',b['root'])
 a.studio.apply(dict(n,proposal=clean['id']))
 assert len(a.app.jobs)==1 and yaml.safe_load(path.read_text(encoding='utf-8'))['anima']==DEER['anima']
 assert not C.context(a.studio,n['root'],n['ep'])['configuration_errors']
 assert a.studio.state(n)['tasks'][0]['cuts']==[1]

def test_character_edit_invalidates_proposal_signature(native):
 from nk_studio_tasks import register_work
 a,n=native;_,_,fp=a.studio.target(n);d=a.studio.read(fp);register_work(a.studio,n['root'],n['ep'],duo(),[],d)
 old=a.studio.signature(n['root'],n['ep']);path=a.kit/'characters'/(n['ep']+'_hero.yaml');path.write_text(path.read_text(encoding='utf-8')+'\n# modified\n',encoding='utf-8')
 assert old!=a.studio.signature(n['root'],n['ep'])


def test_english_action_in_appearance_is_rejected(native):
 a,_=native
 with pytest.raises(ValueError,match='scene/action'):C.characters(a,[dict(BOY,anima='The boy opens his eyes and looks at the deer.')])

def test_reference_intent_distinguishes_style_and_identity():
 assert C.reference_intent([{'role':'user','text':'첨부 캐릭터와 화풍으로 새 장면을 만들자'}])=='character'
 assert C.reference_intent([{'role':'user','text':'첨부 그림체만 참고하고 캐릭터는 새로 만들자'}])=='style'
 assert C.reference_intent([{'role':'user','text':'이 그림의 화풍을 참고해줘'},{'role':'user','text':'1번'}])=='style'


def test_appearance_conversion_preserves_identity_and_scene(native,monkeypatch):
 a,n=native;q=duo();q['characters'][0]['anima']='소년이 눈을 뜬다'
 expected={key:BOY[key] for key in ('key','anima','tags','subject_type','compose_name')}
 deer={key:DEER[key] for key in expected}
 seen=[]
 def model(messages,schema):seen.extend(messages);return {'reply':'','characters':[expected,deer]}
 monkeypatch.setattr(a,'_ollama',model)
 result=C.normalize_characters(a.studio,q,n['root'],n['ep'])
 assert result['plan']==q['plan'] and result['characters'][0]['appearance']==q['characters'][0]['appearance']
 assert result['characters'][0]['anima']==BOY['anima']
 assert '소년이 눈을 뜬다' not in seen[-1]['content']

def test_conversion_cannot_replace_identity(native,monkeypatch):
 a,n=native;q=duo();q['characters'][0]['anima']='잘못된 설정'
 monkeypatch.setattr(a,'_ollama',lambda *args,**kw:{'reply':'','characters':[dict(BOY,key='replacement')]})
 with pytest.raises(ValueError,match='인물 구성'):C.normalize_characters(a.studio,q,n['root'],n['ep'])

def test_repair_cannot_mutate_character_used_outside_selection(native):
 from nk_studio_tasks import register_work
 a,n=native;q=duo();q['plan']['pages'][0]['cuts'].append(copy.deepcopy(q['plan']['pages'][0]['cuts'][0]))
 _,_,fp=a.studio.target(n);register_work(a.studio,n['root'],n['ep'],q,[],a.studio.read(fp))
 changed=dict(DEER,anima='A giant golden deer with glowing antlers.')
 repair={'kind':'repair','cut':1,'reason':'교정','characters':[changed],'scene':q['plan']['pages'][0]['cuts'][0],'reference_mode':'keep','style':''}
 # A sound character shared with other cuts is left as it is; only this cut's scene is corrected, and the card says so.
 out=C.validate_repair(a.studio,n['root'],n['ep'],repair,[1]);assert out['characters']==[] and '다른 컷' in out['reason']
 # No list selection is needed when the proposal names its cut; a conflicting selection is still refused.
 assert C.validate_repair(a.studio,n['root'],n['ep'],repair,[])['cut']==1
 with pytest.raises(ValueError,match='선택한 컷'):C.validate_repair(a.studio,n['root'],n['ep'],repair,[2])


def test_repair_includes_invalid_subject_omitted_by_model(native,monkeypatch):
 from nk_studio_tasks import register_work
 a,n=native;q=duo();_,_,fp=a.studio.target(n);register_work(a.studio,n['root'],n['ep'],q,[],a.studio.read(fp))
 path=a.kit/'characters'/(n['ep']+'_hero.yaml');bad=yaml.safe_load(path.read_text(encoding='utf-8'));bad['anima']='소년이 눈을 뜬다';path.write_text(yaml.safe_dump(bad,allow_unicode=True),encoding='utf-8')
 repair={'kind':'repair','cut':1,'reason':'교정','characters':[DEER],'scene':q['plan']['pages'][0]['cuts'][0],'reference_mode':'keep','style':''}
 rows=[{k:c[k] for k in ('key','anima','tags','subject_type','compose_name')} for c in (BOY,DEER)]
 monkeypatch.setattr(a,'_ollama',lambda *args,**kw:{'reply':'','characters':rows})
 fixed=C.normalize_characters(a.studio,repair,n['root'],n['ep'])
 assert {c['key'] for c in fixed['characters']}=={'hero','spirit'}
 assert C.validate_repair(a.studio,n['root'],n['ep'],fixed,[1])
 assert yaml.safe_load(path.read_text(encoding='utf-8'))['anima']==bad['anima']

@pytest.mark.parametrize('style,dropped,added',[
 ('Soft watercolor-like webtoon style with delicate lines and warm coloring',{'flat color','anime coloring'},{'watercolor (medium)'}),
 ('Lineless painterly rendering with soft gradient shading',{'flat color','anime coloring','lineart'},{'painterly','lineless'}),
 ('Thin brown lineart, cel shading, muted pastel palette',set(),{'cel shading','colored lineart','pastel colors','muted color'}),
])
def test_style_tags_drop_conflicting_defaults(style,dropped,added):
 tags={x.strip() for x in C.style_tags(style).split(',')}
 assert not tags & dropped and added <= tags and style.split(',')[0].strip() in C.style_tags(style)

def test_style_tags_remove_image_pointers_and_keep_defaults_when_empty():
 out=C.style_tags('Soft line art with warm coloring, inspired by the attached image')
 assert 'attached' not in out and 'inspired' not in out and out.endswith('Soft line art with warm coloring')
 assert 'similar' not in C.style_tags('Anime style, similar to the reference image, clean lines')
 assert C.style_tags('')=='anime coloring, flat color, lineart'

def test_registered_work_uses_cleaned_style_tags(native,monkeypatch):
 a,n=native;q=duo();q['style']='Soft watercolor, pastel colors'
 monkeypatch.setattr(a,'_ollama',lambda *args,**kw:{'reply':'준비','proposal':q})
 state=send(a,n,'구성해줘');assert 'watercolor (medium)' in state['proposal']['style_applied']
 send(a,n,'진행하자')
 conti=yaml.safe_load((a.kit/'episodes'/n['ep']/'conti.yaml').read_text(encoding='utf-8'))
 assert 'flat color' not in conti['anima_tags'] and 'watercolor (medium)' in conti['anima_tags']

def test_style_tags_do_not_repeat_phrases_already_in_style():
 out=C.style_tags('thick lineart, high contrast, bold shadows, textured digital coloring')
 assert out.count('thick lineart')==1 and out.count('high contrast')==1 and 'flat color' not in out

def test_reference_strength_override_defaults_and_bounds():
 import nk_studio_reference as R
 def g():return {'3':{'inputs':{}},'7':{'inputs':{'width':8,'height':8}},'8':{'inputs':{'model':['1',0],'positive':['p',0],'negative':['n',0],'cfg':4.5,'seed':1,'sampler_name':'er_sde','scheduler':'simple','steps':30,'denoise':1.0,'latent_image':['7',0]}}}
 out=R.attach(g(),'ref.png')
 assert out['studio_ref_adapter']['inputs']['strength']==1.0 and out['studio_8_guider']['inputs']['ref_guidance']==4.5
 out=R.attach(g(),'ref.png',{'assistant_ref_strength':0.6,'assistant_ref_guidance':2.0})
 assert out['studio_ref_adapter']['inputs']['strength']==0.6 and out['studio_8_guider']['inputs']['ref_guidance']==2.0
 with pytest.raises(ValueError,match='참조 강도'):R.attach(g(),'ref.png',{'assistant_ref_strength':9})

def test_style_with_weak_reference_option_uses_adapter_at_c_setting(native,monkeypatch):
 import nk_studio_reference as R
 a,n=native;q=duo();q['reference_mode']='style';loaded=[]
 monkeypatch.setattr(a,'_ollama',lambda *args,**kw:{'reply':'준비','proposal':q})
 monkeypatch.setattr(R,'preflight',lambda *args:loaded.append(1) or True)
 a.studio.chat(dict(n,text='이 그림체의 화풍을 가진 웹툰을 만들고 싶어',style_ref=True,attachments=[attachment(a)]));wait(a)
 state=send(a,n,'진행하자');assert len(a.app.jobs)==1 and loaded
 folder=a.kit/'episodes'/n['ep'];conti=yaml.safe_load((folder/'conti.yaml').read_text(encoding='utf-8'))
 assert conti['assistant_reference_mode']=='style' and conti['assistant_style_ref'] is True and len(conti['assistant_refs'])==1
 assert (conti['assistant_ref_strength'],conti['assistant_ref_guidance'])==(0.6,2.0) and conti['duo_split']=='off'
 assert yaml.safe_load((folder/'assistant-settings.yaml').read_text(encoding='utf-8'))['style_ref'] is True
 assert R.reference_input(None,a.kit,conti,n['ep'],None,dry=True)=='studio_reference.png'
 assert any('약한 이미지 참조' in m['text'] for m in state['messages'])

def test_repair_switches_weak_reference_on_and_off(native,monkeypatch):
 from nk_studio_tasks import register_work,repair_work
 import nk_studio_reference as R
 a,n=native;_,_,fp=a.studio.target(n);d=a.studio.read(fp);q=duo();q['reference_mode']='style'
 monkeypatch.setattr(R,'preflight',lambda *args:True)
 register_work(a.studio,n['root'],n['ep'],q,[{'id':'a'*32,'name':'ref.png'}],d)
 folder=a.kit/'episodes'/n['ep'];read=lambda:yaml.safe_load((folder/'conti.yaml').read_text(encoding='utf-8'))
 assert 'assistant_refs' not in read()
 base={'kind':'repair','cut':1,'reason':'참조','characters':[],'scene':q['plan']['pages'][0]['cuts'][0],'style':''}
 repair_work(a.studio,n['root'],n['ep'],dict(base,reference_mode='style',style_ref=True),d)
 assert read()['assistant_style_ref'] and read()['assistant_ref_strength']==0.6
 repair_work(a.studio,n['root'],n['ep'],dict(base,reference_mode='character'),d)
 c=read();assert c['assistant_refs'] and 'assistant_ref_strength' not in c and 'assistant_style_ref' not in c
 repair_work(a.studio,n['root'],n['ep'],dict(base,reference_mode='style'),d)
 assert 'assistant_refs' not in read()

def test_repair_for_one_cut_clothes_updates_the_world_that_drawing_reads(native):
 from nk_studio_tasks import register_work,repair_work
 a,n=native;_,_,fp=a.studio.target(n);d=a.studio.read(fp);q=duo();q['reference_mode']='none'
 # 옷 없는 고정 외형: 옷은 컷 wear로만 정한다
 q['characters'][0].update(appearance='검은 머리 소년',anima='A human boy with black hair and amber eyes.',tags='1boy, black hair, amber eyes',subject_type='human',compose_name='black-haired boy')
 register_work(a.studio,n['root'],n['ep'],q,[],d)
 folder=a.kit/'episodes'/n['ep'];read=lambda:yaml.safe_load((folder/'conti.yaml').read_text(encoding='utf-8'))
 scene=dict(q['plan']['pages'][0]['cuts'][0],wear='red hoodie, blue jeans')
 repair_work(a.studio,n['root'],n['ep'],{'kind':'repair','cut':1,'reason':'옷','characters':[],'scene':scene,'reference_mode':'keep','style':''},d)
 assert {'tags':'red hoodie, blue jeans','desc':'red hoodie, blue jeans','cuts':'1','replace':True} in read()['world']['wear']


def _repair(q,**kw):
 return dict({'kind':'repair','cut':1,'reason':'첨부 그림체로 다시','characters':[],'scene':q['plan']['pages'][0]['cuts'][0],'reference_mode':'style','style':'thick lineart, cel shading, high contrast'},**kw)

def test_repair_with_new_attachment_saves_reference_when_work_had_none(native,monkeypatch):
 """Reported case: work made without images, then '첨부 그림체 참조해서 다시' -> 저장된 참조 이미지가 없습니다."""
 from nk_studio_tasks import register_work
 import nk_studio_reference as R
 a,n=native;_,_,fp=a.studio.target(n);d=a.studio.read(fp);q=duo();q['reference_mode']='none';register_work(a.studio,n['root'],n['ep'],q,[],d)
 monkeypatch.setattr(R,'preflight',lambda *args:True);a.app.make_job=lambda b:(["ep","fix",b['ep'],str(b['cut'])],'수정',b['root'])
 monkeypatch.setattr(a,'_ollama',lambda *args,**kw:{'reply':'다시 그립니다','proposal':_repair(q)})
 img=attachment(a)
 a.studio.chat(dict(n,text='첫컷을 현재 첨부한 그림체 참조해서 다시 진행해줘',cuts=[1],style_ref=True,attachments=[img]));wait(a)
 state=a.studio.state(n);assert state['proposal'] and state['proposal']['refs'][0]['id']==img['id'],state['error']
 a.studio.apply(dict(n,proposal=state['proposal']['id'],style_ref=True))
 folder=a.kit/'episodes'/n['ep'];conti=yaml.safe_load((folder/'conti.yaml').read_text(encoding='utf-8'))
 settings=yaml.safe_load((folder/'assistant-settings.yaml').read_text(encoding='utf-8'))
 assert conti['assistant_refs']==[img['id']] and conti['assistant_style_ref'] and settings['references'][0]['id']==img['id']
 assert 'thick lineart' in conti['anima_tags'] and len(a.app.jobs)==1

def test_repair_with_new_style_image_must_describe_style(native,monkeypatch):
 from nk_studio_tasks import register_work
 a,n=native;_,_,fp=a.studio.target(n);d=a.studio.read(fp);q=duo();q['reference_mode']='none';register_work(a.studio,n['root'],n['ep'],q,[],d)
 monkeypatch.setattr(a,'_ollama',lambda *args,**kw:{'reply':'다시 그립니다','proposal':_repair(q,style='')})
 a.studio.chat(dict(n,text='첨부한 그림체 참조해서 다시 그려줘',cuts=[1],attachments=[attachment(a)]));wait(a)
 state=a.studio.state(n);assert not state['proposal'] and '그림체' in state['messages'][-1]['text'] and '⚠' in state['messages'][-1]['text']

def test_style_ref_without_any_image_falls_back_to_text(native,monkeypatch):
 from nk_studio_tasks import register_work,repair_work
 a,n=native;_,_,fp=a.studio.target(n);d=a.studio.read(fp);q=duo();q['reference_mode']='none';register_work(a.studio,n['root'],n['ep'],q,[],d)
 repair_work(a.studio,n['root'],n['ep'],_repair(q,style_ref=True),d)
 conti=yaml.safe_load((a.kit/'episodes'/n['ep']/'conti.yaml').read_text(encoding='utf-8'))
 assert conti['assistant_reference_mode']=='style' and 'assistant_refs' not in conti

def test_style_tags_skip_defaults_already_in_style():
 assert C.style_tags('anime coloring, cel shading, clean lineart').count('anime coloring')==1


def _three_cut_work(a,n,drawn=(1,)):
 f=a.kit/'episodes'/n['ep'];(f/'conti.yaml').write_text(''.join(l+'\n' for l in ['title: t','format: strip','cuts:','- {id: 1, scene: a}','- {id: 2, scene: b}','- {id: 3, scene: c}']),encoding='utf-8')
 base=getattr(a.app,'_base_episode',None) or a.app.episode;a.app._base_episode=base
 a.app.episode=lambda ep,r:dict(base(ep,r),cuts=[dict(c,img=('cuts/cut%02d.png'%c['id']) if c['id'] in drawn else None) for c in base(ep,r)['cuts']])

def test_count_words_reach_the_assistant_on_an_empty_work(native,monkeypatch):
 """Reported: '8컷분량으로 추천대로 8컷까지 한번 진행해볼래?' -> 요청한 컷이 작품에 없습니다 (model never called)."""
 a,n=native;seen=[]
 monkeypatch.setattr(a,'_ollama',lambda messages,**kw:seen.append(messages) or {'reply':'8컷으로 구성할게요','questions':[],'proposal':None})
 state=send(a,n,'8컷분량으로 추천대로 8컷까지 한번 진행해볼래?')
 assert seen and state['status']=='idle' and not state['error'] and state['messages'][-1]['text']=='8컷으로 구성할게요'

def test_rest_proposal_generates_all_remaining_cuts_in_one_job(native,monkeypatch):
 a,n=native;_three_cut_work(a,n)
 monkeypatch.setattr(a,'_ollama',lambda *x,**kw:{'reply':'나머지를 그립니다','proposal':{'kind':'rest','cut':0,'reason':'나머지','sentence':''}})
 state=send(a,n,'나머지 전부 진행해줘');q=state['proposal'];assert q['kind']=='rest' and q['cuts']==[2,3]
 a.studio.apply(dict(n,proposal=q['id']))
 t=a.studio.state(n)['tasks'][-1];assert t['cuts']==[2,3] and a.app.jobs[-1][0][:2]==['ep','studio-job'] and '2~3번' in t['label']

def test_rest_until_and_first_cut_gate(native,monkeypatch):
 a,n=native;_three_cut_work(a,n,drawn=())
 assert pytest.raises(ValueError,C.rest_cuts,a.app.episode(n['ep'],'0')['cuts'],0).match('첫 컷')
 _three_cut_work(a,n,drawn=(1,));cuts=a.app.episode(n['ep'],'0')['cuts']
 assert C.rest_cuts(cuts,2)==[2] and C.rest_cuts(cuts,0)==[2,3]
 _three_cut_work(a,n,drawn=(1,2,3));assert pytest.raises(ValueError,C.rest_cuts,a.app.episode(n['ep'],'0')['cuts'],0).match('남은 컷')

def test_rest_words_upgrade_single_next_proposal(native,monkeypatch):
 a,n=native;_three_cut_work(a,n)
 monkeypatch.setattr(a,'_ollama',lambda *x,**kw:{'reply':'나머지 2컷을 진행합니다','proposal':{'kind':'next','cut':2,'reason':'다음','sentence':''}})
 q=send(a,n,'좋아. 나머지 컷도 진행해줘')['proposal'];assert q['kind']=='rest' and q['cuts']==[2,3]
 q=send(a,n,'2컷까지만 해줘')['proposal'];assert q['kind']=='rest' and q['cuts']==[2]
 q=send(a,n,'다음 컷 하나만')['proposal'];assert q['kind']=='next' and q['cut']==2

def test_reference_can_end_early_and_hand_background_to_text():
 import nk_studio_reference as R
 def g():return {'3':{'inputs':{}},'7':{'inputs':{'width':8,'height':8}},'8':{'inputs':{'model':['1',0],'positive':['p',0],'negative':['n',0],'cfg':4.5,'seed':1,'sampler_name':'er_sde','scheduler':'simple','steps':30,'denoise':1.0,'latent_image':['7',0]}}}
 assert 'ref_end' not in R.attach(g(),'ref.png')['studio_8_guider']['inputs']
 i=R.attach(g(),'ref.png',{'assistant_ref_end':0.5})['studio_8_guider']['inputs']
 assert (i['ref_start'],i['ref_end'],i['outside'])==(0.0,0.5,'no reference')
 with pytest.raises(ValueError):R.attach(g(),'ref.png',{'assistant_ref_end':0.05})

def test_new_work_needs_concrete_locations(native):
 a,n=native;q=duo();q['plan']['locations']={k:'open landscape' for k in q['plan']['locations']}
 with pytest.raises(ValueError,match='너무 짧습니다'):a.studio.validate(q,{'cuts':[]},[],'v')
 q['plan']['locations']={k:'a wide grassy plain under a bright blue sky, distant mountains' for k in q['plan']['locations']}
 assert a.studio.validate(q,{'cuts':[]},[],'v')['kind']=='create'
