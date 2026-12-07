"""Validated native authoring data; never guess a creature is a human."""
import copy,re
from pathlib import Path
import yaml
from nk_assistant import flat
from nk_assistant_schema import obj,text,enum,array,CHAR,CUT,PLAN

def english_field(length,description='',empty=False):
    return dict(text(length),pattern=r"^[A-Za-z0-9 ,.;:!?()@/_'-]*$" if empty else r"^[A-Za-z0-9 ,.;:!?()@/_'-]+$",description=description)

NATIVE_CHAR=obj(dict(CHAR['properties'],subject_type=enum('human','anthro','creature'),
    anima=english_field(600,'Permanent physical appearance in English, species or body type, colors. Clothes are optional: leave them out when the user wants to choose clothes per cut. No pose, action or expression.'),
    tags=english_field(400,'English appearance tags; human: 1boy/1girl/1other; non-humanoid creature: species and anatomy, no human count.'),
    compose_name=english_field(120,'Short English visual identity of this character itself: its size or color and its own species or look. Use the words of its anima.')))
NATIVE_CHAR['properties']['name']=dict(text(80),minLength=1)
NATIVE_CHAR['properties']['appearance']=dict(text(600),minLength=1)
NATIVE_CUT=copy.deepcopy(CUT)
NATIVE_CUT['properties']['who']=dict(array(text(24),12),description="Registered keys of the visible cast. Normally one or two per shot. If a group moment requires more, list everyone so the studio can stage consecutive shots or ask about a required single frame.")
for key in ('action','scene'):NATIVE_CUT['properties'][key]=english_field(500,'Visible action/scene in English.')
# Clothes of this cut. Without it the fixed look's usual clothes (a hoodie) were drawn in a bath.
NATIVE_CUT['properties']['wear']=english_field(300,"What the people in this cut wear when it differs from the fixed look, as comma-separated Danbooru-style tags, e.g. 'towel around waist, topless male', 'male swimwear, swim trunks', 'pajamas'. When the fixed look has no clothes, this is where the cut's clothes go. Write it in every cut at such a place. Empty when the fixed look's own clothes are worn.",empty=True)
NATIVE_CUT['properties']['wear_neg']=english_field(200,"Tags for the wrong way the renderer may draw that clothing, e.g. 'naked towel' for a towel that must stay at the waist, 'one-piece swimsuit' for boys' swim trunks. Empty when not needed.",empty=True)
NATIVE_CUT['required']=list(NATIVE_CUT['properties'])
NATIVE_PLAN=copy.deepcopy(PLAN)
NATIVE_PLAN['properties']['locations']['additionalProperties']=english_field(500,"One physical space, starting with 'indoors,' or 'outdoors,'. Comma-separated concrete English words for what is seen there: floor or ground, walls or sky, the main objects, light, time of day, e.g. 'outdoors, wide grassy plain, bright blue sky, distant mountains, wildflowers, daytime'.")
NATIVE_PLAN['properties']['pages']['items']['properties']['cuts']['items']=NATIVE_CUT
REFERENCE=enum('character','style','none')
REPAIR=obj({'kind':{'const':'repair'},'cut':{'type':'integer','minimum':1},'reason':text(1000),
            'characters':array(NATIVE_CHAR,12),'scene':NATIVE_CUT,'reference_mode':enum('keep','character','style','none'),
            'style':english_field(1000,'English linework, palette, shading and color technique. Empty only to keep valid existing style.',empty=True)})
RULES="""
제작 데이터 규칙 (원본 캐릭터/콘티 형식):
- characters.anima는 영어로 된 고정 외형 문장이다. 종/체형, 머리·털·눈 색 등 식별 특징을 쓴다. 옷은 사용자가 정했을 때만 넣고, 넣지 않았으면 컷마다 따로 정한다. 동작·표정·배경은 여기에 넣지 않는다.
- subject_type: human=사람, anthro=사람처럼 두 발로 서는 수인, creature=사슴·용·새·토끼·마스코트·영물 등 비인간 체형(작은 동물 동료는 creature). 영물이라는 이유로 사람 또는 수인으로 만들지 않는다.
- 사람/수인의 tags에는 1boy/1girl/1other 중 하나를 명시한다. creature에는 이 인원 태그와 anthro를 넣지 말고 종과 실제 체형을 영어로 명시한다.
- 사람과 몸 크기가 크게 다른 존재는 anima와 compose_name에 크기를 영어로 적는다: 작으면 small/tiny(a small cat-sized white rabbit), 크면 giant/huge/towering(a giant wolf three times taller than a man). 서버가 이 단어를 보고 둘이 함께 나오는 컷에 상대 크기를 덧붙인다.
- 사람의 anima는 나이대로 시작한다. 사용자가 소년·소녀·학생이라고 했으면 "A 16-year-old teenage boy with a youthful face, ..."처럼 나이와 앳된 얼굴을 적고 tags에도 teenage를 넣는다. 근육질인 소년도 muscular teenage boy로 쓰고 어른(adult, mature, man)으로 쓰지 않는다. 어른이면 나이대(a man in his thirties)를 적는다.
- compose_name은 그 인물 자신의 색·크기와 종(사람이면 머리색과 boy/girl/man/woman)을 합친 서로 구별되는 짧은 영어 이름이다. anima에 쓴 단어로 짓고, 설명에 나온 예시 단어를 베끼지 않는다. 한국어 이름은 name, 한국어 외형은 appearance에만 쓴다.
- plan의 action, scene, locations와 style은 구체적인 영어. description과 대사만 한국어 가능. 외형과 장면 행동을 구분한다.
- locations는 실제로 따로 보이는 공간마다 키를 하나씩 둔다. 건물 바깥 입구, 안쪽 방, 그 안의 특별한 공간(예: 탈의실과 탕, 교실과 복도, 가게 앞과 가게 안)은 서로 다른 장소다. 설명은 'indoors,' 또는 'outdoors,'로 시작하고, 그 공간에서 실제로 보이는 바닥·벽(또는 하늘)·핵심 사물·빛·시간대를 쉼표로 나열한 구체적인 영어 단어로 쓴다. 그 장소를 처음 보는 사람이 알아볼 핵심 사물(그 공간에만 있는 것)을 반드시 넣는다.
- locations에는 사람이 앉거나 기대는 가구(stool, chair, bench, sofa, bed)를 넣지 않는다. 장소 낱말은 그 장소의 모든 컷에 붙어서, 앉는 컷마다 그 가구에 앉힌다(탕 안에 앉아야 할 사람이 목욕 의자에 앉음). 그 가구는 쓰는 컷의 action에만 적는다.
- 컷 wear: 그 컷에서 평소 옷과 다른 옷을 입으면 영어 Danbooru 태그로 적는다. 사용자가 컷의 옷을 따로 말했으면 그 컷만 wear로 정하고 캐릭터 고정 외형은 바꾸지 않는다. 목욕·수영·잠·운동·교복처럼 장소·상황 때문에 다른 옷이면 매 컷 적는다. 고정 외형에 옷이 없으면 컷마다 wear로 옷을 정한다. 고정 외형에 옷이 있으면 그 옷이 평소 옷이고, 같은 옷이면 빈 문자열. 같은 상황이 이어지는 컷은 앞 컷 옷을 이어 입는다. 사람마다 다르면 {사람: 옷}으로 적는다. 그림이 잘못 그리기 쉬운 모양은 wear_neg에 태그로 적는다(허리 수건 → naked towel, 남자 수영복 → one-piece swimsuit).
- 컷에 옷을 벗는 장면: 그 컷에서 인물이 옷을 벗으면 scene/action에 그 상태를 뜻하는 영어 태그(completely nude, naked, male nudity 등)를 쓰고 wear는 비운다(wear는 옷일 때만). 서버가 그 컷만 캐릭터 고정 외형의 평소 옷 문장과 옷 태그를 빼고 전신 기준 그림은 얼굴·머리만 쓰게 한다. 미성년 인물의 옷을 막는 설정이 켜진 작품도 이 태그를 쓰면 그대로 통과한다.
- 장면은 그 장소에서 실제로 하는 행동으로 쓴다. 장소의 규칙과 맞지 않는 행동(예: 목욕탕 탕에 뛰어들기, 도서관에서 뛰기)은 쓰지 않는다. 이야기가 한 장소에서 다른 장소로 옮겨 가면 이동하는 컷을 넣는다.
- reference_mode: '그림체/화풍만' 요청이면 style. 실제 제공 이미지를 보고 선·색·명암·채색 방식을 구체적인 영어 style로 추출한다. 'inspired by the image' 같은 대체 문구 금지. style은 이미지 분석 문장 적용이며 이미지 자체를 생성 참조에 보내지 않는다고 reply에 설명한다.
- style은 쉼표로 구분한 짧은 영어 그림체 표현으로 쓴다. 선(thin/thick lineart, colored lineart, lineless), 명암(cel shading, soft shading, painterly), 채색 재료(watercolor, colored pencil, flat color), 색감(pastel colors, muted color, warm colors, high contrast)처럼 보이는 특징을 고른다. 이미지를 가리키는 말(attached, reference, similar to)은 쓰지 않는다. 기본값 anime coloring, flat color, lineart는 수채·페인터리·선 없음 표현이 있으면 자동으로 빠진다.
- character는 첨부 인물의 외형까지 유지하라는 요청일 때만. 용도를 알 수 없다면 묻는다. none은 참조 미사용. 웹툰/세로 웹툰 요청은 format:strip, 페이지 만화 요청은 page.
- 현재 자료의 viewed_cuts만 실제 현재 결과를 본 컷이다. 원본 첨부를 생성 결과로 혼동하지 않는다. viewed_cuts가 비었으면 결과를 봤다고 말하거나 실패 원인을 단정하지 않는다.
- 현재 설정 오류에는 '의도된 결과'라고 합리화하지 말고 오류를 설명한다. 영물 소실/동일 인물 복제 등 구조 오류는 단순 fix 문장 변경으로 해결했다고 하지 않는다.
- 기존 설정 교정은 kind:repair. 선택한 한 컷의 scene(원본 CUT 전체 형식), 변경할 characters만, reason, reference_mode(유지하면 keep), style(유지하면 빈 문자열)을 제시한다. 다른 컷도 쓰는 인물 변경은 범위를 먼저 묻는다. 현재 자료에 없는 설정을 지어내지 않는다.
"""

def english(value,label):
    if not isinstance(value,str) or not re.search('[A-Za-z]',value) or re.search('[가-힣ㄱ-ㅎㅏ-ㅣ一-龥ぁ-ヿ]',value):
        raise ValueError(label+'은 한국어 동작이 아닌 구체적인 영어 설명이어야 합니다.')
    if re.search(r'(attached|reference) image|inspired by (this|the) image',value,re.I):
        raise ValueError(label+'에 이미지 지칭 대신 실제 외형/선/색/명암을 구체적으로 적어 주세요.')
    return value

def creature_words(ch):
    """The renderer draws a girl unless the species is spelled out: 'white fur, long ears' alone became a bare human body.
    Put the species first in the tags and in the appearance sentence, and mark it as an animal."""
    species=re.sub(r'^(the|a|an)\s+','',ch['compose_name'].strip(),flags=re.I);noun=species.split()[-1].lower()
    tags=[t.strip() for t in ch['tags'].split(',') if t.strip() and t.strip().lower() not in ('creature','animal','no humans')]
    if not any(noun in t.lower() for t in tags):tags.insert(0,species)
    ch['tags']=', '.join(tags+['animal'])
    if noun not in ch['anima'].lower():ch['anima']='A '+species+', an animal and not a person, with '+ch['anima'].strip().rstrip('.')+'.'

def characters(assistant,raw):
    clean=assistant.validate_characters(raw)
    for ch,src in zip(clean,raw):
        kind=src.get('subject_type')
        tags={x.strip().lower() for x in ch['tags'].split(',')}
        # Old, valid human proposals remain readable. Ambiguous old data fails closed.
        if kind is None and tags & {'1boy','1girl','1other'}:kind='anthro' if 'anthro' in tags else 'human'
        if kind not in ('human','anthro','creature'):raise ValueError(ch['name']+': 사람/수인/비인간 체형(subject_type)을 구분해 주세요.')
        english(ch['anima'],ch['name']+'의 고정 외형');english(ch['tags'],ch['name']+'의 외형 태그')
        if re.search(r'\b(looking|looks|smiling|smiles|surprised|standing|sitting|running|jumping|crying|laughing)\b|opens? (his|her|their) eyes',ch['anima'],re.I):
            raise ValueError(ch['name']+': 동작/표정은 외형(anima)이 아니라 컷 scene/action에 적어 주세요.')
        people=tags & {'1boy','1girl','1other'}
        if kind=='creature' and (people or 'anthro' in tags):raise ValueError(ch['name']+': 동물형 존재에 사람/수인 태그를 넣을 수 없습니다.')
        if kind!='creature' and len(people)!=1:raise ValueError(ch['name']+': 1boy/1girl/1other 중 정확히 하나가 필요합니다.')
        if kind=='creature' and not src.get('compose_name'):raise ValueError(ch['name']+': 종/체형을 나타내는 영어 compose_name이 필요합니다.')
        # The model copied an example species: a wolf named 'giant silver deer' is drawn as a deer.
        # Only another species is refused: 'Frostwolf' or 'Frost Wolf' for a wolf is fine.
        species=r'(wolf|deer|rabbit|dragon|bird|\bcat|\bdog|fox|\bbear|tiger|\blion|horse|snake|\bboar|\bowl|eagle|whale|turtle)s?\b';body=(ch['anima']+' '+ch['tags']).lower()
        if kind=='creature' and re.search(species,body) and any(w.lower() not in body for w in re.findall(species,src['compose_name'],re.I)):
            raise ValueError(ch['name']+": compose_name('"+src['compose_name']+"')의 종이 anima·tags에 없습니다. 이 인물의 실제 종으로 compose_name을 다시 지어 주세요.")
        ch['subject_type']=kind;ch['compose_name']=english(src.get('compose_name') or ch['anima'],ch['name']+'의 구분 이름').replace('_',' ')
        if kind=='creature':creature_words(ch)
    return clean

def validate_plan(plan,style):
    english(style,'화풍')
    for v in plan.get('locations',{}).values():english(v,'장소')
    for i,c in enumerate(flat(plan),1):
        english(c.get('action'),str(i)+'번 컷 행동');english(c.get('scene'),str(i)+'번 컷 장면')
        for key,label in (('wear','옷'),('wear_neg','옷 부정어')):
            w=c.get(key)
            for v in (w.values() if isinstance(w,dict) else [w] if w else []):english(v,str(i)+'번 컷 '+label)

def _norm(t):
    """Text for comparing: '수영하기 전에 몸부터 녹여야지.' and '수영하기 전에 몸부터 녹여야지!' are the same line."""
    return re.sub(r'[\W_]+','',str(t or '')).lower()

def repeated_cuts(cuts,earlier=()):
    """Positions (0-based, in cuts) of cuts whose screen description repeats an earlier cut word for word.
    Cut 9 copied cut 6 ('팔을 벌린 채 뜨거운 물속으로 퐁당 뛰어든다') and the story stood still."""
    seen={_norm(c.get('description')) for c in earlier}
    out=[]
    for i,c in enumerate(cuts):
        d=_norm(c.get('description'))
        if len(d)>=8 and d in seen:out.append(i)
        seen.add(d)
    return out

def char_file(ch,name):
    return {'name':name,'name_ko':ch['name'],'trigger':'','tags_short':ch['tags'],'tags_full':ch['tags'],
            'anima':ch['anima'],'personality':ch['personality'],'qa_desc':ch['appearance'],
            'subject_type':ch['subject_type'],'compose_name':ch['compose_name'],'anima_face_pass':False}

def load_authoring(studio,rid,ep):
    folder=Path(studio.app.ep_dir(ep,rid));plan_path=folder/'plan.yaml'
    plan=yaml.safe_load(plan_path.read_text(encoding='utf-8')) if plan_path.exists() else {}
    chars=[]
    for key,name in (plan.get('cast') or {}).items():
        if not re.fullmatch(r'[A-Za-z0-9_-]+',str(name)):continue
        path=studio.a.kit/'characters'/(name+'.yaml')
        if not path.exists():continue
        ch=yaml.safe_load(path.read_text(encoding='utf-8'))
        chars.append(dict(key=key,name=ch.get('name_ko',key),appearance=ch.get('qa_desc',''),personality=ch.get('personality',''),
                          anima=ch.get('anima',''),tags=ch.get('tags_full',''),subject_type=ch.get('subject_type'),compose_name=ch.get('compose_name','')))
    settings_path=folder/'assistant-settings.yaml'
    settings=yaml.safe_load(settings_path.read_text(encoding='utf-8')) if settings_path.exists() else {}
    return plan,chars,settings or {}

def context(studio,rid,ep):
    if not ep:return {}
    plan,chars,settings=load_authoring(studio,rid,ep)
    errors=[]
    if chars:
        try:characters(studio.a,chars);validate_plan(plan,settings.get('style') or plan.get('anima_tags',''))
        except ValueError as ex:errors.append(str(ex))
    return {'characters':chars,'plan':plan,'settings':settings,'configuration_errors':errors}

def resolve_cuts(ids,cuts,text):
    known={c['id'] for c in cuts}
    if not isinstance(ids,list) or any(type(i)!=int or i not in known for i in ids):raise ValueError('선택 컷을 확인해 주세요.')
    if ids:return ids
    # Only '3번 컷' / '3번째 컷' names a cut. '8컷 분량' is a count, and unknown numbers are left to the model.
    named=[int(x) for x in re.findall(r'(\d+)\s*번(?:째)?\s*컷',text) if int(x) in known]
    if named:return list(dict.fromkeys(named))
    return list(known) if len(known)==1 else []

def validate_repair(studio,rid,ep,q,ids):
    # The proposal names its cut and the user confirms the card, so a list selection is optional.
    if len(ids)>1:raise ValueError('설정 교정은 한 번에 한 컷씩만 할 수 있는데 컷이 '+str(len(ids))+'개 선택돼 있습니다. 고칠 컷 하나만 고르거나 "N번 컷"이라고 말해 주세요.')
    if ids and q.get('cut') not in ids:raise ValueError(f"선택한 컷은 {ids[0]}번인데 제안은 {q.get('cut')}번 컷을 고치려 했습니다. 어느 컷을 고칠지 알려 주세요.")
    folder=Path(studio.app.ep_dir(ep,rid))
    if not (folder/'.assistant-work').exists():raise ValueError('이 작품은 원래 설정 편집 기능에서 수정해 주세요.')
    plan,oldchars,settings=load_authoring(studio,rid,ep);cid=q['cut'];cuts=flat(plan)
    if type(cid)!=int or not 1<=cid<=len(cuts):raise ValueError(f'{cid}번 컷은 이 작품에 없습니다(현재 {len(cuts)}컷). 고칠 컷 번호를 알려 주세요.')
    changed=characters(studio.a,q['characters']) if q.get('characters') else []
    old={c['key']:c for c in oldchars}
    applied=[];kept=[]
    for ch in changed:
        if ch['key'] not in old:raise ValueError('수정 제안은 등록된 인물만 교정할 수 있습니다.')
        prior=old[ch['key']]
        if all(str(ch.get(f) or '')==str(prior.get(f) or '') for f in ('name','appearance','anima','tags','subject_type','compose_name')):continue
        if any(ch['key'] in c['who'] for i,c in enumerate(cuts,1) if i!=cid):
            # Shared by other cuts. A sound character stays as it is and only this cut's scene changes
            # (an expression or pose belongs to the scene anyway); a broken one needs the user's decision.
            try:characters(studio.a,[prior])
            except ValueError:raise ValueError(f"{prior.get('name',ch['key'])}의 외형 설정에 오류가 있는데 다른 컷에도 나오는 인물입니다. 모든 컷에 함께 적용해도 되는지 먼저 확인해 주세요.")
            kept.append(str(prior.get('name') or ch['key']));continue
        old[ch['key']]=ch;applied.append(ch)
    changed=applied
    scene=q['scene'];p=copy.deepcopy(plan);flat(p)[cid-1].update(scene)
    check=studio.a.validate_plan({'characters':list(old.values()),'mode':settings.get('mode','idea')},
                               {'title':p.get('title',''),'source':settings.get('source','')},p)
    selected=flat(check)[cid-1]
    characters(studio.a,[old[k] for k in selected['who']]) if selected['who'] else None
    style=q.get('style') or settings.get('style') or p.get('anima_tags','')
    validate_plan({'pages':[{'cuts':[selected]}],'locations':check['locations']},style)
    mode=q.get('reference_mode','keep')
    if mode not in ('keep','character','style','none'):raise ValueError('참조 용도를 확인해 주세요.')
    if len(cuts)>1 and ((q.get('style') and q['style']!=settings.get('style')) or (mode!='keep' and mode!=settings.get('reference_mode',plan.get('assistant_reference_mode','character')))):raise ValueError('작품 전체 화풍/참조 변경은 범위를 먼저 확인해 주세요.')
    note=' (인물 '+', '.join(kept)+'의 외형은 다른 컷에도 쓰여 그대로 두고, 이 컷의 장면만 고칩니다)' if kept else ''
    return {'kind':'repair','cut':cid,'reason':(str(q.get('reason','설정 교정'))[:1000]+note).replace(note+note,note),'characters':changed,'scene':selected,
            'reference_mode':mode,'style':q.get('style','')}


LOCATION_WORDS=6
def check_locations(plan):
    """New works only: a vague place ('open landscape') leaves two-person cuts on a blank white background."""
    for name,desc in (plan.get('locations') or {}).items():
        if len(re.findall(r"[A-Za-z]+",str(desc)))<LOCATION_WORDS:
            raise ValueError(f"장소 '{name}' 설명이 너무 짧습니다. 바닥·하늘(또는 벽)·주변 사물·시간대를 넣어 영어 {LOCATION_WORDS}단어 이상으로 구체적으로 적어 주세요.")

def rest_cuts(cuts,until=0):
    """Cuts still without a picture, up to 'until' (0 = to the end). The first cut must exist and be reviewed first."""
    if not any(c.get('img') for c in cuts):raise ValueError('첫 컷을 먼저 만들고 확인한 뒤 나머지를 진행해 주세요.')
    if type(until)!=int or until<0:raise ValueError('진행할 마지막 컷 번호를 확인해 주세요.')
    todo=[c['id'] for c in cuts if not c.get('img') and (not until or c['id']<=until)]
    if not todo:raise ValueError('그림이 없는 남은 컷이 없습니다.')
    return todo

def fresh_refs(records):
    """Images the user attached to the newest message, without the auto-attached current cut."""
    last=records[-1] if records else {}
    if last.get('role')!='user':return []
    return [{'id':x['id'],'name':x.get('name','')} for x in last.get('attachments') or [] if '(현재 그림)' not in x.get('name','')][:3]

def reference_intent(records):
    """Explicit reference purpose wins over the model's default, across short replies."""
    result=None
    for m in records:
        if m.get('role')!='user':continue
        t=m.get('text','')
        if re.search(r'(그림체|화풍|스타일)',t) and (m.get('attachments') or re.search(r'참[고조]|이미지|그림|첨부',t)):
            result='character' if not re.search(r'(그림체|화풍|스타일)만',t) and re.search(r'(캐릭터|인물|외형).{0,10}(도|까지|함께|같이|유지|그대로|와|과)',t) else 'style'
        elif re.search(r'(첨부|이미지|그림).{0,20}(캐릭터|인물|외형).{0,10}(유지|그대로|기준|참[고조])',t):result='character'
    return result


def normalize_characters(studio,q,rid,ep):
    """Repair only rendering fields, preserving authored identities and other proposal data."""
    if q.get('kind') not in ('create','repair','episode','character','rewrite'):return q
    q=copy.deepcopy(q)
    if q['kind']=='repair':
        _,old,_=load_authoring(studio,rid,ep);by_key={c['key']:c for c in old}
        existing={ch['key'] for ch in q.setdefault('characters',[])}
        for key in q.get('scene',{}).get('who',[]):
            if key in by_key and key not in existing:
                try:characters(studio.a,[by_key[key]])
                except ValueError:q['characters'].append(copy.deepcopy(by_key[key]))
        for ch in q['characters']:
            prior=by_key.get(ch.get('key'),{})
            for field in ('name','appearance','personality'):
                if not ch.get(field) and prior.get(field):ch[field]=prior[field]
    if not q.get('characters'):return q
    try:
        q['characters']=characters(studio.a,q['characters']);return q
    except ValueError:pass
    fields=('key','anima','tags','subject_type','compose_name')
    item=obj({key:NATIVE_CHAR['properties'][key] for key in fields})
    schema=obj({'reply':text(100),'characters':array(item,12)})
    source=[{k:ch.get(k,'') for k in ('key','name','appearance')} for ch in q['characters']]
    import json
    result=studio.a._ollama([
        {'role':'system','content':'Convert character appearance into permanent English visual descriptions for an image renderer. Preserve the supplied identity, species and any supplied clothing; never add clothes that were not supplied. Do not add actions, facial expressions, pose, scene or personality. A deer is a non-humanoid quadrupedal creature, not a girl. Human or anthro tags must contain exactly one of 1boy/1girl/1other. Creature tags must never contain human count or anthro. Return each supplied key exactly once. subject_type must be human, anthro or creature. anima is a full English appearance sentence; tags are comma-separated English appearance tags; compose_name is a short English visual name. Output exactly this structure with the supplied identities: {"reply":"","characters":[{"key":"example","subject_type":"creature","anima":"A large white deer with silver antlers.","tags":"deer, quadruped, white fur, silver antlers","compose_name":"white deer"}]}. JSON only.'},
        {'role':'user','content':json.dumps(source,ensure_ascii=False)}],schema=schema)
    rows=result.get('characters',[]);keys=[c.get('key') for c in rows];expected=[c['key'] for c in q['characters']]
    if len(keys)!=len(set(keys)) or set(keys)!=set(expected):raise ValueError('외형 변환에서 인물 구성이 바뀌어 적용하지 않았습니다.')
    converted={c['key']:c for c in rows}
    for ch in q['characters']:
        for field in fields[1:]:
            if field in converted[ch['key']]:ch[field]=converted[ch['key']][field]
    q['characters']=characters(studio.a,q['characters'])
    return q

# ------------------------------------------------------------ style text -> Anima style tags
# The image model never sees the attached picture. Phrases pointing at it are noise, and the
# fixed defaults (anime coloring, flat color, lineart) must not contradict the requested technique.
DEFAULT_STYLE=('anime coloring','flat color','lineart')
_POINTER=re.compile(r"\b(?:inspired by|similar to|just like|like|matching|based on|resembling|in the style of|as in|following)\s+(?:the |this |that |a |an )?(?:attached|reference|referenced|provided|uploaded|given|sample|example|original|user'?s?)\s*(?:image|picture|photo|art(?:work)?|illustration|drawing|style)?s?\b|\b(?:the |this )?(?:attached|reference|provided|uploaded) (?:image|picture|photo|artwork|illustration|drawing)s?\b",re.I)
_DROP={
    'flat color':r'watercolou?r|painterly|gouache|oil[- ]?paint|impasto|airbrush|soft[- ]?(?:shading|gradient|blend)|gradient shading|smooth shading|blended|textured|semi[- ]?realistic|realistic shading',
    'anime coloring':r'watercolou?r|painterly|gouache|oil[- ]?paint|impasto|airbrush|semi[- ]?realistic|realistic shading|crayon|colou?red pencil',
    'lineart':r'lineless|no (?:line ?art|lines|outlines)|without (?:line ?art|lines|outlines)',
}
# Danbooru-style art tags the Anima base was trained with. Keyword -> tag.
_ADD=[(r'watercolou?r','watercolor (medium)'),(r'gouache','gouache (medium)'),(r'colou?red pencil','colored pencil (medium)'),
      (r'gouache|colou?red pencil|crayon|pencil (?:drawing|sketch|shading)|ink wash|traditional media','traditional media'),(r'painterly|brush ?strokes?','painterly'),
      (r'cel[- ]?shad','cel shading'),(r'lineless|no (?:line ?art|lines|outlines)|without (?:line ?art|lines|outlines)','lineless'),
      (r'colou?red (?:line ?art|lines|outlines)|(?:brown|sepia|warm)[- ](?:line ?art|lines|outlines)','colored lineart'),
      (r'(?:thick|bold|heavy) (?:line ?art|lines|outlines)','thick lineart'),(r'sketch','sketch'),(r'pastel','pastel colors'),
      (r'muted|desaturated|subdued','muted color'),(r'limited palette|(?:two|three)[- ]colou?r','limited palette'),
      (r'high[- ]contrast','high contrast'),(r'monochrome','monochrome'),(r'gr[ae]yscale|black and white','greyscale'),(r'retro|90s|1990s|80s|1980s','retro artstyle')]

def clean_style(style):
    s=_POINTER.sub('',str(style or ''))
    s=re.sub(r'\s+',' ',s);s=re.sub(r'\s*([,;.])\s*(?=[,;.]|$)','',s);s=re.sub(r'\s*,\s*',', ',s)
    return re.sub(r'^(?:\s*(?:,|;|\.|and|with)\s*)+|(?:\s*(?:,|;|and|with)\s*)+$','',s.strip(),flags=re.I).strip()

def style_tags(style):
    """anima_tags for a work: compatible defaults + matching art tags + the cleaned style text."""
    s=clean_style(style);low=s.lower()
    words={x.strip() for x in re.split(r'[,;]',low)}
    tags=[t for t in DEFAULT_STYLE if not (s and re.search(_DROP[t],low)) and t not in words]
    for pat,tag in _ADD:
        # Skip a tag the style text already states as its own phrase.
        if re.search(pat,low) and tag not in tags and tag not in words:tags.append(tag)
    return ', '.join(tags+([s] if s else []))
