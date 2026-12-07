"""Assistant series support: saved long-form settings, any number of cuts per episode, next episodes.

Storage is the 연재 도우미's (series/<id>/series.yaml + bible.md), so both tools show the same series.
A work is linked by assistant-settings.yaml: series, episode_no.
The local model writes at most BATCH cuts per answer; fill() asks for the rest until total_cuts is reached.
"""
import copy,json,re,shutil
from pathlib import Path
import yaml
import nk_series
from nk_assistant import CastReferenceError,CrowdedCut,flat,clone
from nk_assistant_schema import obj,text,array
import nk_studio_contract as contract
import nk_studio_recovery as recovery

MAX_CUTS=150;BATCH=8;PAGE=5
TOTAL={'type':'integer','minimum':0,'maximum':MAX_CUTS}
LOCS=contract.NATIVE_PLAN['properties']['locations']
BIBLE=obj({'kind':{'const':'bible'},'title':text(120),'text':text(9000)})
EXTEND=obj({'kind':{'const':'extend'},'reason':text(600),'total_cuts':TOTAL,'locations':LOCS,'cuts':array(contract.NATIVE_CUT,BATCH)})
EPISODE=obj({'kind':{'const':'episode'},'title':text(120),'summary':text(1500),'total_cuts':TOTAL,'characters':array(contract.NATIVE_CHAR,6),'plan':contract.NATIVE_PLAN})
BATCH_SCHEMA=obj({'reply':text(200),'locations':LOCS,'cuts':array(contract.NATIVE_CUT,BATCH)})
BATCH_SYSTEM="""너는 만화 콘티 작가다. 이미 쓴 앞 컷에 바로 이어지는 다음 컷들만 JSON으로 쓴다.
규칙: who는 characters의 key만 쓴다(컷당 최대 2명, 인물이 없으면 []). shot은 wide/full/knee/waist/face/eyes/hands/detail, angle은 eye/low/high/side/back/over/top/dutch.
scene과 action은 영어, description과 대사(lines의 text)는 한국어. loc는 locations의 키. 새 장소가 필요하면 locations에 새 키와 영어 배경 설명(바닥, 하늘이나 벽, 주변 사물, 시간대 — 6단어 이상)을 넣는다. 이미 있는 장소는 locations에 다시 쓰지 않는다.
같은 구도와 같은 장면을 되풀이하지 말고 이야기를 앞으로 진행한다. 전체 컷 수(total) 안에서 지금 위치에 맞는 전개를 쓴다. is_last가 true면 이번 화를 마무리한다(연재면 다음 화가 궁금해지는 끝).
write에 적힌 번호의 컷만, 정확히 그 개수를 쓴다. reply는 빈 문자열."""
RULES="""
연재·분량 규칙:
- 한 번의 응답에는 컷을 최대 8개만 쓴다. 사용자가 원하는 한 화의 전체 컷 수는 total_cuts에 숫자로 적는다(예: 30컷이면 30). 나머지 컷은 서버가 이어서 요청해 채우므로 컷 수를 줄여 달라고 하지 않는다. 한 화는 최대 150컷.
- 장편·연재 기획(세계관, 인물 구상, 큰 줄거리, 화별 계획)을 정리했거나 저장해 달라고 하면 kind:bible, title:연재 제목, text:한국어 마크다운 설정집 전체(## 장르·분위기 / ## 세계관 / ## 주요 장소 / ## 인물 / ## 큰 줄거리 / ## 화별 계획 / ## 지킬 규칙). 저장한 설정집은 현재 자료의 series.bible로 매번 다시 받는다. 고칠 때는 고친 전체를 다시 쓴다. 콘티와 대사는 series.bible, series.previous와 어긋나지 않게 쓴다.
- 이미 콘티가 있는 작품의 분량을 늘리거나 컷을 더 붙이면 kind:extend, reason, cuts:바로 이어지는 새 컷(최대 8), locations:새로 필요한 장소만, total_cuts:늘린 뒤의 전체 컷 수.
- 다음 화(2화, 3화…)를 만들면 kind:episode, title:새 화 제목, summary:지금 화의 줄거리·인물 변화·남은 떡밥 요약(한국어), characters:새로 등장하는 인물만(없으면 []), plan:새 화 콘티(첫 8컷 이내), total_cuts. 기존 인물의 key·외형·기준 그림과 그림체는 서버가 그대로 이어 쓴다.
- 설정집을 같이 만들자고 하면 한꺼번에 묻지 말고 단계마다 questions로 한두 가지만 묻는다: ① 장르·분위기·독자 ② 세계관과 그 세계의 규칙 ③ 주인공과 주요 인물(이름·역할·목표·약점·관계) ④ 핵심 갈등과 큰 줄거리(1부 목표, 결말 방향) ⑤ 화별 계획(1~5화 한 줄씩)과 한 화 분량. 단계마다 reply에 지금까지 정한 것을 짧게 정리하고, 사용자가 비워 둔 곳은 고를 수 있는 구체적인 안을 두세 가지 내놓는다. '알아서'라고 하면 직접 정한다. 다섯 단계가 끝났거나 사용자가 저장하라고 하면 kind:bible로 전체 설정집을 제안한다. series.bible이 이미 있으면 처음부터 다시 묻지 말고 비어 있거나 약한 항목부터 묻는다.
- mode는 사용자가 소설·대본 같은 원문 글을 대화에 직접 붙여 넣고 그대로 만화로 옮겨 달라고 했을 때만 adapt(그 글을 source에 넣음). 그 밖에는 항상 mode:idea, source:"" 이고 대사를 자유롭게 창작한다.
- create와 episode의 plan에는 설명이 아니라 실제 컷을 쓴다: plan.pages[0].cuts에 첫 8컷. pages를 비워 두지 않는다.
- 인물 외형을 바꾸려면 kind:character. 첨부에 맞추거나 한 특징을 강조할 때는 그 차이를 구체적인 외형과 태그로 쓴다. 전면 재설계를 요청하면 직접 새 디자인을 정한다. 옷은 사용자가 말했을 때만 바꾼다. 설정을 유지하고 그림 후보만 다시 뽑으려면 recast를 쓴다.
- 옷은 고정 외형에 넣지 않아도 된다. 사용자가 인물의 옷을 정해 주지 않았으면 anima에 옷을 쓰지 않는다. 컷마다 옷을 따로 요청하면 그 컷의 wear로 정하고 캐릭터의 고정 외형은 바꾸지 않는다. 고정 외형에 옷을 적었으면 그 옷이 기본 옷이고, 다른 옷을 입는 컷은 wear로 바꾼다.
- 이미 등록된 인물의 생김새·종류를 바꾸려면 kind:character, reason, characters:바꿀 인물만(기존 key 그대로, name·appearance·anima·tags·subject_type·compose_name을 고친 전체 값). 그 인물이 나오는 모든 컷에 적용되고, 기준 그림은 풀려서 후보를 다시 만든다. 한 컷의 표정·동작만 바꾸는 것은 repair다.
- create는 빈 작품에서만. 콘티가 이미 있는 작품에서 다음 화는 episode, 분량 추가는 extend를 쓴다.
- 요청을 수행할 수 없으면 '안 됩니다'로 끝내지 말고 reply에 왜 안 되는지와 대신 할 수 있는 방법을 설명한다.
"""
DIRECTING="""
연출 규칙:
- 대사: 컷의 절반 이상에 lines를 넣는다. 대화는 speech, 혼자 있는 컷은 thought나 narration, 타격·충돌·폭발 컷은 sfx(콰앙!, 쉬익 등)나 짧은 shout. 대사는 인물의 성격과 지금 상황이 드러나게 짧고 구체적으로 쓴다. lines가 빈 컷이 세 번 연달아 나오지 않게 한다.
- 전투·액션: 한 컷에 한 동작만 쓴다. 자세를 잡음 → 공격 → 맞거나 막음 → 반응 순서로 끊는다. shot과 angle을 컷마다 바꾼다: wide로 둘의 위치와 크기 차이 → knee/waist로 동작 → face/eyes로 표정 → hands/detail로 무기·상처. 돌진·공격은 low나 dutch, 위압감은 low, 밀리는 쪽은 high. action은 몸의 움직임이 보이는 영어로 쓴다(lunging forward with a sword thrust, leaping backward, blocking overhead with both arms).
- 크기: 몸 크기가 크게 다른 둘이 함께 나오는 컷은 scene에 상대 크기를 영어로 매번 적는다(the wolf's head alone is as tall as the boy / the small rabbit sits on his shoulder). 큰 상대의 전신은 wide나 full에서만 보이고, 가까운 컷에서는 일부(발톱, 눈, 턱)만 보이게 쓴다.
"""
BATCH_SYSTEM+=DIRECTING+"""outline은 이 화의 구간별 줄거리, now는 지금 쓰는 구간에서 일어나야 할 사건이다. now의 사건이 이 컷들 안에서 실제로 일어나게 쓰고, 다음 구간의 사건을 미리 쓰지 않는다. request는 사용자가 원한 내용이다."""
RULES+=DIRECTING+"""- create와 episode의 첫 8컷은 전체 total_cuts 중 도입부다. 8컷 안에 이야기를 끝내지 말고 사건이 시작되는 데까지만 쓴다. 나머지는 서버가 줄거리를 먼저 짠 뒤 이어 쓴다.
"""
OUTLINE_SCHEMA=obj({'reply':text(200),'setting':contract.english_field(160,'World, weather and time of day shared by every place of this episode, e.g. snowy ruined medieval castle at dusk, orange sky.',empty=True),'beats':array(text(300),20)})
BATCH_SYSTEM+="""
- scene은 그 컷에서 눈에 보이는 것을 영어 한 문장(8단어 이상)으로 쓴다: 누가 어디에 어떤 자세로 있고, 상대나 주변 사물이 어디에 보이는지. 'recoil', 'the leap', 'victory'처럼 제목 같은 한두 단어로 쓰지 않는다.
- loc 키는 장소를 뜻하는 영어 단어(gate, courtyard, tower_top)로 짓는다. 숫자나 컷 번호로 짓지 않는다. 새 장소 설명에도 이 작품의 시대·날씨·시간대를 넣는다.
- 같은 인물을 같은 shot으로 세 컷 연달아 쓰지 않는다.
- 앞 컷(story_so_far)과 같은 장면·같은 대사를 다시 쓰지 않는다. 문장부호만 바꾼 대사도 같은 대사다.
- 장소는 실제로 따로 보이는 공간마다 키를 하나씩 둔다(건물 바깥 입구와 안쪽 방, 그 안의 특별한 공간은 서로 다른 장소). 새 장소 설명은 'indoors,' 또는 'outdoors,'로 시작하고 그 공간에서 보이는 바닥·벽(또는 하늘)·핵심 사물·빛을 쉼표로 나열한 영어 단어로 쓴다.
- 새 장소 설명에는 앉거나 기대는 가구(stool, chair, bench, sofa, bed)를 넣지 않는다(그 장소 모든 컷의 사람을 거기 앉힘). 쓰는 컷의 action에만 적는다.
- wear: 그 컷에서 평소 옷과 다른 옷을 입으면 영어 Danbooru 태그로 적는다. 사용자가 컷의 옷을 따로 말했으면 그 컷만 적는다. 목욕·수영·잠·운동·교복처럼 장소·상황 때문에 다른 옷이면 매 컷 적는다. 고정 외형에 옷이 없으면 컷마다 wear로 옷을 정한다. 고정 외형에 옷이 있으면 그 옷이 평소 옷이고, 같은 옷이면 빈 문자열. last_cuts의 wear를 보고 같은 상황이면 이어서 적는다. 잘못 그리기 쉬운 모양은 wear_neg에(naked towel 등).
- 옷을 벗는 컷: 그 컷에서 인물이 옷을 벗으면 scene/action에 그 상태를 뜻하는 영어 태그(completely nude, naked 등)를 쓰고 wear는 비운다. 서버가 그 컷만 고정 외형의 평소 옷 문장과 옷 태그를 빼고 전신 기준 그림은 얼굴·머리만 쓰게 한다. 미성년 인물의 옷을 막는 설정이 켜진 작품도 이 태그를 쓰면 통과한다.
- 행동은 그 장소에서 실제로 하는 행동으로 쓴다. 장소의 규칙과 어긋나는 행동은 쓰지 않는다."""
BATCH_SYSTEM+="""
- 둘이 함께 나오는 컷(who에 둘)은 둘의 위치와 크기 차이를 보여 주는 wide/full 컷에만 쓴다. 둘이 맞서는 묶음에는 이런 컷을 꼭 하나(많아도 둘) 넣는다: 마주 선 순간이나 공격 직전의 대치. scene에는 둘의 위치(앞/뒤, 위/아래, 왼쪽/오른쪽)를 쓴다.
- 타격·막기·물기·찌르기처럼 몸이 닿는 순간은 둘을 한 컷에 넣지 않는다(그림이 둘을 나란히 세워 버린다). who에는 화면의 주인공 한 명만 쓰고, 상대는 scene에 몸의 일부만 화면 가장자리에서 들어오게 쓴다. 예: who가 소년이면 "He braces his sword overhead with both hands as a giant white paw with black claws slams down on the blade from the top of the frame", who가 마물이면 "Close on its snarling jaws snapping shut on a steel sword blade that enters from the lower left". 이어서 맞은 쪽의 반응 컷, 무기·상처의 hands/detail 컷으로 끊는다.
- 싸움이 아니라 가르치기·돕기·부축처럼 한 사람이 다른 사람의 몸에 손을 대는 장면은 둘이 함께 나오는 컷(who에 둘)으로 쓴다. scene에 누구의 손이 상대의 어디(등, 어깨, 팔꿈치, 무릎)에 닿는지, 둘이 각각 어떤 자세인지, 누가 앞이고 뒤인지 쓴다(He stands behind his friend and presses one hand flat on the friend's lower back while the friend squats with a barbell on his shoulders). 이런 이야기에서는 묶음의 절반 가까이를 둘 컷으로 쓴다.
- now에 → 로 이어진 단계가 여러 개면 이 묶음 안에서 순서대로 모두 일어나게 쓴다. ending이 있으면 이 묶음의 마지막 한두 컷은 반드시 그 장면이다.
- 앞에서 쓴 대사(said)를 다시 쓰지 않는다. 같은 외침을 되풀이하지 말고 그 순간의 생각이나 상황을 말하게 한다."""
BATCH_SYSTEM+="""
- scene과 action에서는 인물을 이름이나 key(Minsu, Boy A)로 부르지 않고 characters의 call(예: the black-haired boy)로 부른다. 그림을 그리는 쪽은 이름을 모른다.
- 운동·작업·요리처럼 기구나 도구를 쓰는 장면은 scene에 그 기구와 몸이 어떻게 닿는지 쓴다(lying on his back on a flat bench gripping a barbell above his chest / squatting low with a barbell across his shoulders / holding a dumbbell in each hand). 기구 없이 서 있기만 하는 컷을 잇달아 쓰지 않는다."""
def by_look(chars,cuts):
    """The picture side knows no names: 'Boy A places his hands on Boy B' told it nothing about who is who. Call each character by its look."""
    for ch in chars:
        key=str(ch.get('key') or '');look=re.sub(r'^(the|a|an)\s+','',str(ch.get('compose_name') or '').strip(),flags=re.I)
        if len(key)<3 or not look:continue
        pat=re.compile(r'\b'+r'[_\s-]?'.join(map(re.escape,re.split(r'[_\s-]+',key)))+r'\b',re.I)
        for c in cuts:
            for f in ('scene','action'):
                if isinstance(c.get(f),str) and len(c[f])<480:c[f]=pat.sub('the '+look,c[f])
MOVE=r'\b(strik|slam|block|bites?\b|biting|lung|charg|pins?\b|pinn|slash|thrust|clash|dodg|knock|crash|parr|stab|pounce|swipe)'
def weak(cuts,said=(),earlier=()):
    """What makes a batch poor picture material, as one instruction for the retry. Empty when it is fine."""
    out=[]
    dup=contract.repeated_cuts(cuts,earlier)
    if dup:out.append('앞 컷과 똑같은 장면을 다시 썼습니다(이번 묶음의 %s번째). 이야기가 앞으로 가도록 다음에 일어나는 다른 행동으로 바꾸세요.'%', '.join(str(i+1) for i in dup))
    duo=[c for c in cuts if len(c.get('who') or [])==2]
    # Two bodies in contact are drawn standing side by side, whatever the scene says: a hit reads only as one body plus a part of the other.
    hit=[i for i,c in enumerate(cuts,1) if c in duo and re.search(MOVE,str(c.get('scene'))+' '+str(c.get('action')),re.I)]
    if len(hit)>2 or any(cuts[i-1].get('shot') not in ('wide','full') for i in hit):
        out.append('몸이 닿는 순간을 둘이 함께 나오는 컷으로 썼습니다(이번 묶음의 %s번째). 그 컷은 who를 한 명으로 줄이고, 상대는 몸의 일부(앞발, 턱, 검날)만 화면 가장자리에서 들어오게 scene을 다시 쓰세요. who에 둘을 쓰는 컷은 위치와 크기 차이를 보여 주는 wide/full 한두 컷만 남기세요.'%', '.join(map(str,hit)))
    alone={c['who'][0] for c in cuts if len(c.get('who') or [])==1}
    if len(cuts)>5 and not duo and len(alone)>1:out.append('둘이 한 번도 함께 나오지 않습니다. 둘이 마주 선 순간이나 공격 직전의 대치를 wide 컷 하나로 쓰고 who에 둘을 넣으세요(둘의 위치와 크기 차이가 보이게).')
    seen={contract._norm(x) for x in said}
    again=sorted({str(l.get('text')) for c in cuts for l in c.get('lines') or [] if l.get('kind')!='sfx' and len(str(l.get('text')))>2 and contract._norm(l.get('text')) in seen})
    if again:out.append('앞에서 이미 쓴 대사를 다시 썼습니다(%s). 다른 말로 바꾸세요.'%', '.join(again[:4]))
    if len(cuts)>2 and sum(1 for c in cuts if c.get('lines'))*2<len(cuts):out.append('대사가 너무 적습니다. 컷의 절반 이상에 lines(대사·생각·효과음)를 넣으세요.')
    short=[i for i,c in enumerate(cuts,1) if len(str(c.get('scene') or '').split())<6]
    if len(short)*4>len(cuts):out.append('scene이 너무 짧은 컷이 있습니다(이번 묶음의 %s번째). 그 컷에서 보이는 것(누가 어떤 자세로, 상대와 주변 사물이 어디에)을 영어 한 문장 8단어 이상으로 쓰세요.'%', '.join(map(str,short)))
    same=lambda a,b:a.get('who') and a.get('who')==b.get('who') and a.get('shot')==b.get('shot')
    if any(same(a,b) and same(b,c) for a,b,c in zip(cuts,cuts[1:],cuts[2:])):out.append('같은 인물을 같은 shot으로 세 컷 연달아 썼습니다. 거리(shot)와 각도를 바꾸거나 상대·손·사물 컷을 끼워 넣으세요.')
    return ' '.join(out)
OUTLINE_SYSTEM="""너는 만화 스토리 작가다. 이미 쓴 앞 컷(story_so_far)에 이어, 이 화의 나머지를 구간별 줄거리로 짠다. JSON으로만 답한다.
beats에는 segments와 같은 개수·같은 순서로, 구간마다 한국어 한두 문장을 쓴다: 그 구간에서 누가 무엇을 해서 상황이 어떻게 바뀌는지 구체적인 사건으로.
전체가 기승전결이 되게 한다: 갈등이 드러남 → 위기가 커짐 → 가장 큰 고비(전체의 70~85% 지점) → 마지막 구간은 결말과 여운(연재면 다음 화가 궁금해지는 끝).
구간마다 상황이 달라져야 한다. 같은 사건·같은 대치를 되풀이하지 않는다. 걷기·바라보기만 이어지는 구간을 만들지 않는다.
request(사용자가 원한 내용)의 장르와 핵심 장면을 중심에 둔다. 전투라면 탐색 → 첫 충돌 → 밀림·위기 → 반격의 계기(약점 발견, 결심, 도구) → 결정타 → 여파 순으로 단계가 달라지게 짠다.
request에 줄거리가 순서대로 적혀 있으면 그 단계들을 하나도 빼지 않고 구간에 나눠 담는다. 가장 큰 고비(결정타)를 마지막 구간에 두지 않는다: 마지막 구간에는 결정타 뒤의 결말과 request의 끝 장면(여운, 다음 화 떡밥)이 반드시 들어간다.
segments가 1번 컷부터 시작하면 이 화 전체를 처음부터 끝까지 짠다. 도입(도착·만남·인사)은 첫 구간 안에 끝내고, 첫 구간이 끝나기 전에 request의 핵심 활동이 시작된다. 가운데 구간들은 그 핵심 활동으로 채우되 구간마다 다른 사건을 쓴다: 가르치는 이야기라면 구간마다 다른 종목·기구에서 시범 → 따라 하다 실수 → 몸에 손을 대고 자세를 고쳐 줌 → 웃긴 실패나 작은 성공. 한 문장을 여러 구간에 나눠 늘이지 않는다.
setting은 이 화의 모든 장소에 공통인 시대·날씨·시간대를 짧은 영어로 쓴다.
characters에 없는 새 인물을 만들지 않는다. reply는 빈 문자열."""

SMALL=r'\b(tiny|small|little|miniature|palm-sized|hand-sized|cat-sized|pocket-sized)\b';BIG=r'\b(giant|huge|towering|colossal|enormous|massive|gigantic|hulking)\b'
def size_notes(chars,cuts):
    """Each cut is drawn on its own, so a small animal came out as tall as the boy in some cuts.
    When two characters of different size share a cut, say so in that cut's scene."""
    words=lambda c:str(c.get('anima',''))+' '+str(c.get('compose_name',''))
    rank={c['key']:1 if re.search(BIG,words(c),re.I) else -1 if re.search(SMALL,words(c),re.I) else 0 for c in chars}
    name={c['key']:re.sub(r'^(the|a|an)\s+','',str(c.get('compose_name') or c['key']).strip(),flags=re.I) for c in chars};anima={c['key']:str(c.get('anima','')) for c in chars}
    for c in cuts:
        who=[k for k in c.get('who') or [] if k in rank]
        if len(who)!=2 or rank[who[0]]==rank[who[1]]:continue
        big,small=sorted(who,key=lambda k:-rank[k]);scene=str(c.get('scene') or '')
        if re.search(r'larger than|smaller than|towers? over|towering over|the size of',scene,re.I):continue
        times=re.search(r'\b(two|three|four|five|six|ten|twice|\d+) times (?:taller|larger|bigger|the height|the size)',anima[big],re.I) if rank[big]>0 else None
        add=', the %s is %s the %s'%(name[big],(times.group(1).lower()+' times taller than') if times else 'far larger than',name[small])
        if rank[big]>0:add+=', who only reaches its foreleg' if c.get('shot') in ('wide','full') else ' and towers over it'
        if len(scene)+len(add)<=500:c['scene']=scene.rstrip(' .')+add

def stages(request,n):
    """The plot steps the user wrote with arrows ('A → B → C'), shared out over n segments in order. [] when there are none.
    The local model skipped or stalled on such steps, so the user's own order is used as written."""
    t=str(request or '');t=t[t.rfind('줄거리')+3:] if '줄거리' in t else t
    parts=[x for x in re.split(r'\s*(?:→|->|⇒|=>)\s*',t) if x.strip()]
    if len(parts)<3:return []
    parts[0]=re.split(r'[.:。]\s*',parts[0].strip(' :'))[-1] or parts[0];parts[-1]=re.split(r'(?<=[다요])\.\s',parts[-1]+' ')[0]
    parts=[x.strip(' .:')[:200] for x in parts if x.strip(' .:')];m=len(parts)
    if m<3:return []
    if m>=n:return [' → '.join(parts[i*m//n:(i+1)*m//n]) for i in range(n)]
    out=[]
    for i in range(n):
        k=i*m//n;out.append(parts[k]+(' (앞 구간에서 이어서 전개하고 이 단계를 끝낸다)' if out and i*m//n==(i-1)*m//n else ''))
    return out

def outline(s,title,series,chars,story,start,target,request,draft=None):
    """One model call: what happens in each remaining batch, so the batches build one story instead of drifting."""
    segs=[f'{a+1}~{min(target,a+BATCH)}번 컷' for a in range(start,target,BATCH)]
    lines=[f"{i}. {str(c.get('description') or c.get('scene') or '')[:70]}" for i,c in enumerate(story,1)]
    ask={'title':title,'request':request[:800],'series':series,'characters':[{k:c.get(k,'') for k in ('key','name','personality','appearance')} for c in chars],
         'story_so_far':lines[-40:],'total':target,'segments':segs}
    # The chat answer's opening is not shown: the plan came back as that opening stretched over the whole episode.
    out=s.a._ollama([{'role':'system','content':OUTLINE_SYSTEM},{'role':'user','content':json.dumps(ask,ensure_ascii=False)}],schema=OUTLINE_SCHEMA)
    beats=[str(b).strip() for b in out.get('beats') or [] if str(b).strip()]
    if not start:beats=stages(request,len(segs)) or beats
    if len(beats)<len(segs):raise ValueError('outline too short')
    setting=str(out.get('setting') or '').strip(' ,.')
    return [f'{seg}: {b}' for seg,b in zip(segs,beats)],setting if re.fullmatch(r"[A-Za-z0-9 ,'-]{8,160}",setting) else ''

class Switch(ValueError):
    """The proposal used the wrong kind for the work's state; 'use' is the kind that fits."""
    def __init__(self,message,use):
        super().__init__(message);self.use=use

FEATURE=r'머리|헤어|눈매|눈동자|눈\s*색|눈[을이]|얼굴형|옷|복장|교복|갑옷|상의|하의|바지|치마|신발|안경|모자|색으로|색깔|키[가를]|체형|체격|나이|수염|피부|장신구|귀[를가]|꼬리|뿔|날개'
_FILL={'a','an','the','with','and','of','in','on','his','her','their','its','is','has','wearing','who','that','very','slightly','old','year','years'}
def _alike(a,b):
    """Share of look words two appearance sentences have in common (0..1)."""
    A,B=(set(re.findall(r'[a-z]+',str(t or '').lower()))-_FILL for t in (a,b))
    return len(A&B)/max(1,len(A|B))

class LookRevision(ValueError):
    def __init__(self, rows, message):
        self.keys = [r['key'] for r in rows]
        super().__init__(', '.join(r['name'] for r in rows) + message)

def look_words(row):
    words = set(re.findall(r'[a-z0-9]+', (row['anima'] + ' ' + row['tags']).lower()))
    return words - _FILL - {'cute', 'pretty', 'handsome', 'beautiful', 'adorable', 'more'}

NEW_DESIGN = r'완전히|전혀|확연히|확\s*다르|새\s*디자인|새로\s*(디자인|설계|그려)|전면'
KEEP_LOOK=r'설정.{0,8}(그대로|유지|안\s*바꾸|바꾸지)|같은\s*설정|(그림|후보|이미지)만\s*다시|다시\s*뽑|한\s*번\s*더\s*뽑'
REDO_STORY=r'(새로|다시|처음부터|갈아엎|리셋).{0,14}(콘티|스토리|줄거리|이야기|내용)|(콘티|스토리|줄거리|이야기|내용).{0,14}(새로|다시|처음부터|갈아엎|바꿔|바꾸)'
def settle(s,rid,ep,q,ctx,last):
    """Fit the proposal's kind to the work before it is checked.
    A rewrite of an empty work is a create; a create on a work that has a plan is a rewrite when the user asked for a new story."""
    kind=q.get('kind')
    if kind=='recast' and not re.search(KEEP_LOOK,str(last or '')):
        raise Switch('사용자는 인물을 새로 그려 달라고 했다. 같은 설정으로 다시 뽑으면 거의 같은 그림만 나온다. 그 인물의 외형을 새로 설계해서 characters에 고친 전체 값으로 적는다: 사용자가 말한 방향(예: 귀여운 미소년)을 반영하고, 머리 길이·모양·색, 눈 색, 얼굴 인상, 장신구를 지금 설정과 뚜렷하게 다르게 정한다. 옷은 사용자가 말했을 때만 바꾼다. 이름·성별·역할은 그대로 둔다.','character')
    if kind=='rewrite' and not ctx['cuts']:return dict(q,kind='create')
    if kind=='create' and ctx['cuts'] and re.search(REDO_STORY,str(last or '')):kind='rewrite'
    if kind in ('create','extend') and ctx['cuts'] and re.search(r'그려|그리자|그림\s*(시작|진행)',str(last or '')) and not re.search(r'이어|추가|늘려|더\s*(써|붙)|\d+\s*컷\s*더',str(last or '')):
        # 'Draw cut 1' on a work that has a plan is a drawing job, not a new plan (the model answered with create, then extend).
        named=[int(x) for x in re.findall(r'(\d+)\s*번(?:째)?\s*컷',str(last))];missing=[c['id'] for c in ctx['cuts'] if not c.get('img')]
        cid=named[0] if named else 1 if re.search(r'첫\s*(?:번째\s*)?컷',str(last)) else missing[0] if missing else None
        if cid in missing:return {'kind':'next','cut':cid,'reason':'%d번 컷을 그립니다.'%cid,'sentence':''}
        if cid in [c['id'] for c in ctx['cuts']]:return {'kind':'fix','cut':cid,'reason':'','sentence':''}
    if kind!='rewrite':return q
    # Registered characters keep their files and locked pictures; only new keys are new characters.
    _,chars,_=contract.load_authoring(s,rid,ep);old={c['key'] for c in chars}
    return dict(q,kind='rewrite',characters=[c for c in q.get('characters') or [] if isinstance(c,dict) and c.get('key') not in old])

def tidy(q,user_text):
    """Settle what the model tends to get wrong in a create/episode proposal, instead of refusing it:
    adaptation mode without a pasted source, empty or oddly grouped pages, too many cuts."""
    q=dict(q);norm=lambda t:re.sub(r'\s+','',str(t or ''))
    if q.get('kind')=='create':
        src=norm(q.get('source'))
        # 'adapt' pins every line of dialogue to the source text, so it only fits a source the user pasted.
        if q.get('mode')!='adapt' or len(src)<200 or src[:120] not in norm(user_text):q['mode']='idea';q['source']=''
    if q.get('kind')=='rewrite':q['mode']='idea';q['source']=''
    plan=q.get('plan')
    if not isinstance(plan,dict):raise ValueError('plan이 없습니다. plan.pages[0].cuts에 첫 8컷을 실제로 써 주세요.')
    plan=mend_locations(plan);cuts=[c for pg in plan.get('pages') or [] if isinstance(pg,dict) for c in pg.get('cuts') or [] if isinstance(c,dict)]
    if not cuts:raise ValueError('plan.pages가 비어 있습니다. 설명만 하지 말고 plan.pages[0].cuts에 이 화의 첫 8컷(who, shot, loc, scene, action, description, lines)을 실제로 써 주세요.')
    cuts=cuts[:MAX_CUTS];pages=[pg for pg in plan['pages'] if isinstance(pg,dict) and pg.get('cuts')]
    fmt=q.get('format','page')
    if fmt=='strip' or len(pages)>30 or len(cuts)<2*len(pages) or any(len(pg['cuts'])>8 for pg in pages):plan['pages']=pages_of(cuts,fmt)
    else:plan['pages']=pages
    q['plan']=plan;return q

def is_assistant_work(s,rid,ep):
    return bool(ep) and (Path(s.app.ep_dir(ep,rid))/'.assistant-work').exists()

def link(s,rid,ep):
    """(series id, episode number) of a linked work, else (None, None)."""
    if not ep:return None,None
    _,_,settings=contract.load_authoring(s,rid,ep);sid=str(settings.get('series') or '')
    if nk_series.SID_RE.match(sid) and (Path(s.a.kit)/'series'/sid/'series.yaml').is_file():return sid,int(settings.get('episode_no') or 1)
    return None,None

def _entry(no,ep,fmt):
    return {'no':no,'ep':ep,'format':fmt,'plot':'','plot_ok':False,'check':None,'summary':'','request':{},'assistant':True}

def _write_settings(s,rid,ep,d,settings):
    from nk_studio_tasks import write_owned
    write_owned(s,d,Path(s.app.ep_dir(ep,rid))/'assistant-settings.yaml',yaml.safe_dump(settings,allow_unicode=True,sort_keys=False))

def ensure(s,rid,ep,d,title):
    """Link the work to a series, creating one (with this work as episode 1) when it has none."""
    sid,no=link(s,rid,ep)
    if sid:return sid,no
    plan,_,settings=contract.load_authoring(s,rid,ep)
    sid=nk_series.new(s.a,{'title':str(title or plan.get('title') or '새 연재')[:80]})['id']
    folder,doc=nk_series._load(s.a.kit,sid)
    doc['episodes'].append(_entry(1,ep,settings.get('format','page')));nk_series._save(folder,doc)
    _write_settings(s,rid,ep,d,dict(settings,series=sid,episode_no=1))
    return sid,1

def context(s,rid,ep,limit=5000):
    """What every request needs to stay consistent: saved settings and earlier episodes."""
    sid,no=link(s,rid,ep)
    if not sid:return None
    folder,doc=nk_series._load(s.a.kit,sid);base=Path(s.app.ep_dir(ep,rid)).parent
    prev=[]
    for e in doc['episodes']:
        if int(e['no'])>=no or not (base/str(e['ep'])).is_dir():continue
        plan=base/str(e['ep'])/'plan.yaml'
        title=(yaml.safe_load(plan.read_text(encoding='utf-8')) or {}).get('title','') if plan.is_file() else ''
        prev.append({'no':int(e['no']),'title':title,'summary':str(e.get('summary') or '')[:700]})
    return {'title':doc.get('title'),'episode_no':no,'episodes':len(doc['episodes']),'bible':nk_series._text(folder/'bible.md')[:limit],'previous':prev[-5:]}

def wanted(text_,model_total,count,have=0):
    """Total cuts the episode should reach. The user's own number wins over the model's field."""
    more=re.search(r'(\d+)\s*컷\s*(?:을|를|만|씩|정도|쯤)?\s*(?:더|추가)',text_ or '')
    plain=re.findall(r'(\d+)\s*컷',text_ or '')
    n=have+int(more.group(1)) if more else int(plain[-1]) if plain else int(model_total or 0)
    return max(have+count,min(MAX_CUTS,n))

def pages_of(cuts,fmt):
    size=PAGE if fmt!='strip' else BATCH
    return [{'note':'','cuts':cuts[i:i+size]} for i in range(0,len(cuts),size)]

def check_cuts(a,chars,mode,source,title,known,cuts,locations,prev_loc=''):
    """Validate cuts that continue a plan. Returns (clean cuts, new locations they use)."""
    if not isinstance(cuts,list) or not cuts:raise ValueError('이어 붙일 컷이 비어 있습니다.')
    added={k:v for k,v in (locations or {}).items() if k not in known and isinstance(v,str)}
    locs=dict(known);locs.update(added);cuts=copy.deepcopy(cuts)
    if mode=='adapt':
        for c in cuts:
            if isinstance(c,dict):c['lines']=[l for l in c.get('lines') or [] if isinstance(l,dict) and (l.get('kind') in ('narration','sfx') or str(l.get('text','')) in source)]
    for c in cuts:
        # A place the model forgot to define: the scene most likely continues where it was.
        if c.get('loc') and c['loc'] not in locs:c['loc']=prev_loc if prev_loc in locs else ''
        prev_loc=c.get('loc') or prev_loc
    probe=a.validate_plan({'characters':chars,'mode':mode},{'title':title,'source':source},{'title':title,'locations':locs,'pages':[{'note':'','cuts':cuts}]})
    clean=probe['pages'][0]['cuts'];used={c['loc'] for c in clean}
    # '카일: 오너라!' would put the name inside the speech balloon.
    names='|'.join(re.escape(str(c.get(k))) for c in chars for k in ('name','key') if c.get(k))
    for c in clean:
        for l in c.get('lines') or []:
            if names and isinstance(l.get('text'),str):l['text']=re.sub(r'^\s*(?:'+names+r')\s*[:：]\s*','',l['text'])
    added={k:v for k,v in added.items() if k in used}
    contract.validate_plan({'pages':[{'cuts':clean}],'locations':added},'lineart');contract.check_locations({'locations':added})
    return clean,added

def mend_locations(plan):
    """A cut naming a place the plan never defined should not sink the whole proposal: continue in the previous place."""
    if not isinstance(plan,dict) or not isinstance(plan.get('locations'),dict):return plan
    plan=copy.deepcopy(plan);locs=plan['locations'];prev=next(iter(locs),'')
    for pg in plan.get('pages') or []:
        for c in (pg.get('cuts') or []) if isinstance(pg,dict) else []:
            if isinstance(c,dict):
                if c.get('loc') and c['loc'] not in locs:c['loc']=prev
                prev=c.get('loc') or prev
    return plan

def _locations(plan):
    return {k:(v.get('tags','') if isinstance(v,dict) else str(v)) for k,v in (plan.get('locations') or {}).items()}

def validate(s,rid,ep,q,ctx,last):
    kind=q.get('kind')
    if kind=='bible':
        body=str(q.get('text','')).replace(chr(92)+'n',chr(10)).strip();title=str(q.get('title','')).strip()[:120] or '새 연재'
        if len(body)<40:raise ValueError('설정집 내용이 너무 짧습니다. 세계관·인물·큰 줄거리를 채워 주세요.')
        return {'kind':'bible','title':title,'text':body[:12000],'reason':'연재 설정집 저장 · '+title}
    if not ep or not ctx['cuts']:raise Switch('이 작품에는 아직 콘티가 없습니다. 먼저 새 작품 제안(create)으로 첫 화 콘티를 만들어야 합니다.','create')
    if not is_assistant_work(s,rid,ep):raise ValueError('비서가 만든 작품이 아니어서 비서가 콘티를 이어 쓸 수 없습니다. 이 작품은 연재 도우미나 원래 글콘티 편집으로 고쳐 주세요.')
    plan,chars,settings=contract.load_authoring(s,rid,ep);have=len(flat(plan))
    if kind=='character':
        old={c['key']:c for c in chars};rows=[]
        for c in q.get('characters') or []:
            if c.get('key') not in old:raise ValueError("'%s'는 이 작품에 없는 인물입니다. 바꿀 수 있는 인물: %s"%(c.get('key'),', '.join('%s(%s)'%(v['name'],k) for k,v in old.items())))
            row=dict(old[c['key']]);row.update({k:v for k,v in c.items() if v not in ('',None)});rows.append(row)
        if not rows:raise ValueError('바꿀 인물을 characters에 적어 주세요.')
        rows=contract.characters(s.a,rows)
        same=[r for r in rows if all(r.get(f)==old[r['key']].get(f) for f in ('anima','tags','subject_type','compose_name'))]
        if same:raise LookRevision(same,'의 외형이 지금 설정과 같습니다. 요청한 특징이 그림에 보이도록 고쳐 주세요.')
        if not re.search(FEATURE,str(last or '')):
            redesign=bool(re.search(NEW_DESIGN,str(last or '')))
            near=[r for r in rows if _alike(r['anima'],old[r['key']]['anima'])>0.6
                  and (redesign or look_words(r)==look_words(old[r['key']]))]
            if near:raise LookRevision(near,'의 외형이 지금 설정과 거의 같습니다. 요청에 맞는 구체적인 시각 특징을 외형 문장과 태그에 반영해 주세요.')
        return {'kind':'character','characters':rows,'reason':'인물 설정 고치기 · '+', '.join(c['name'] for c in rows)+' (나오는 모든 컷에 적용, 기준 그림 후보를 다시 만듦)'}
    if kind=='rewrite':
        old={c['key'] for c in chars};new=[c for c in (q.get('characters') or []) if c.get('key') not in old]
        allchars=contract.characters(s.a,chars+new);title=str(plan.get('title') or q.get('title') or '').strip()[:120] or '새 콘티'
        fmt=settings.get('format','page')
        new_plan=s.a.validate_plan({'characters':allchars,'mode':'idea'},{'title':title,'source':''},q.get('plan'))
        contract.validate_plan(new_plan,'lineart');contract.check_locations(new_plan)
        new_plan['pages']=pages_of(flat(new_plan),fmt);drawn=sum(1 for c in ctx['cuts'] if c.get('img'))
        return {'kind':'rewrite','title':title,'characters':allchars,'new_keys':[c['key'] for c in new],'mode':'idea','source':'','format':fmt,'plan':new_plan,
                'total_cuts':wanted(last,q.get('total_cuts') or have,len(flat(new_plan))),'have':have,'drawn':drawn,
                'reason':f'이 화의 콘티를 처음부터 새로 씁니다 · 지금 콘티 {have}컷(그림 {drawn}컷)은 지우지 않고 보관 폴더로 옮김 · 인물과 그림체는 그대로'}
    if kind=='extend':
        if have>=MAX_CUTS:raise ValueError(f'한 화는 최대 {MAX_CUTS}컷입니다. 더 긴 이야기는 다음 화로 나눠 주세요.')
        last_loc=flat(plan)[-1].get('loc','') if have else ''
        cuts,added=check_cuts(s.a,chars,settings.get('mode','idea'),settings.get('source',''),plan.get('title',''),_locations(plan),(q.get('cuts') or [])[:MAX_CUTS-have],q.get('locations'),last_loc)
        total=wanted(last,q.get('total_cuts'),len(cuts),have)
        return {'kind':'extend','cuts':cuts,'locations':added,'have':have,'total_cuts':total,'reason':f'{have+1}~{have+len(cuts)}번 컷 추가'}
    if kind=='episode':
        old={c['key'] for c in chars}
        new=[c for c in (q.get('characters') or []) if c.get('key') not in old]
        allchars=contract.characters(s.a,chars+new);title=str(q.get('title','')).strip()[:120] or '다음 화'
        ep_plan=s.a.validate_plan({'characters':allchars,'mode':'idea'},{'title':title,'source':''},q.get('plan'))
        contract.validate_plan(ep_plan,'lineart');contract.check_locations(ep_plan)
        sid,no=link(s,rid,ep);nxt=_next_no(s,sid) if sid else 2
        return {'kind':'episode','title':title,'summary':str(q.get('summary',''))[:3000],'characters':allchars,'new_keys':[c['key'] for c in new],'mode':'idea','source':'',
                'format':settings.get('format','page'),'plan':ep_plan,'total_cuts':wanted(last,q.get('total_cuts'),len(flat(ep_plan))),'episode_no':nxt,
                'reason':f'{nxt}화 「{title}」 만들기 · 인물과 그림체는 앞 화 그대로'}
    raise ValueError('지원하지 않는 작업입니다.')

def _next_no(s,sid):
    _,doc=nk_series._load(s.a.kit,sid)
    return max([int(e['no']) for e in doc['episodes']] or [0])+1

def count(q):
    return len(q['cuts']) if q['kind']=='extend' else len(flat(q['plan']))

def fill(s,rid,ep,q,progress=None,request=''):
    """Write the remaining cuts in batches until the proposal holds total_cuts. Returns a note when it stops early."""
    kind=q['kind'];target=int(q.get('total_cuts') or 0)
    if kind=='extend':
        plan,chars,settings=contract.load_authoring(s,rid,ep);have=q['have'];known=_locations(plan);known.update(q['locations'])
        mode,source,title=settings.get('mode','idea'),settings.get('source',''),plan.get('title','');before=flat(plan)
    else:
        chars,have,known,before=q['characters'],0,dict(q['plan']['locations']),[]
        mode,source,title=q.get('mode','idea'),q.get('source',''),q['title']
    new=lambda:q['cuts'] if kind=='extend' else flat(q['plan'])
    series=context(s,rid,ep,3000);fails=0;note='';error='';beats=[];start=have+count(q);thin=False;setting='';draft=[];kept=None
    if start<target:
        if progress:progress('줄거리 짜는 중')
        # A new episode is planned from its first cut: the opening the chat answer wrote had no plan and used up the story early.
        fresh=kind!='extend'
        try:beats,setting=outline(s,title,series,chars,before+([] if fresh else new()),0 if fresh else start,target,request,new() if fresh else None)
        except Exception:beats=[]
        if beats:q['beats']=beats
        if beats and fresh:
            draft=new();kept=(q['plan']['pages'],dict(q['plan']['locations']));start=0;q['plan']['pages']=[]
            # Places named after cut numbers ('1-5', '21-30') say nothing; the batches name the places they need.
            for k in [k for k in known if re.fullmatch(r'[\d\s_~-]+',k)]:known.pop(k);q['plan']['locations'].pop(k,None)
    while have+count(q)<target:
        done=have+count(q);upto=min(target,done+BATCH);story=before+new()
        if progress:progress(f'콘티 작성 중 · {done}/{target}컷')
        lines=[f"{i}. {str(c.get('description') or c.get('scene') or '')[:70]}" for i,c in enumerate(story,1)]
        if len(lines)>80:lines=lines[:10]+['…']+lines[-65:]
        ask={'title':title,'series':series,'characters':[dict({k:c.get(k,'') for k in ('key','name','personality')},call='the '+re.sub(r'^(the|a|an)\s+','',str(c.get('compose_name') or c.get('key')).strip(),flags=re.I)) for c in chars],'locations':known,
             'story_so_far':lines,'last_cuts':story[-2:],'write':f'{done+1}~{upto}번 컷 ({upto-done}개)','total':target,'is_last':upto==target}
        if request:ask['request']=request[:600]
        if beats:ask['outline']=beats;ask['now']=beats[min((done-start)//BATCH,len(beats)-1)]
        said=[str(l.get('text')) for c in story for l in c.get('lines') or [] if isinstance(l,dict) and l.get('kind')!='sfx'];ask['said']=said[-40:]
        if beats and upto==target and '→' in beats[-1]:ask['ending']=beats[-1].split('→')[-1].strip()
        # The chat answer's opening is not handed on: it told the whole story in eight cuts and the first batch copied it.
        if error:ask['previous_error']=error
        try:
            out=s.a._ollama([{'role':'system','content':BATCH_SYSTEM},{'role':'user','content':json.dumps(ask,ensure_ascii=False)}],schema=BATCH_SCHEMA)
            batch=(out.get('cuts') or [])[:upto-done]
            prev_loc=story[-1].get('loc','') if story else ''
            try:
                clean,added=check_cuts(s.a,chars,mode,source,title,known,batch,out.get('locations'),prev_loc)
            except (CastReferenceError,CrowdedCut) as issue:
                patched=recovery.repair_cast(s.a,{'kind':'extend','cuts':batch},issue,request,upto-done)
                if not patched:raise
                clean,added=check_cuts(s.a,chars,mode,source,title,known,patched['cuts'],out.get('locations'),prev_loc)
        except Exception as ex:
            fails+=1;error=str(ex)[:300]
            if fails>=3:
                note=f'요청한 {target}컷 중 {done}컷까지만 썼습니다. 이어 쓰기가 세 번 연달아 실패해 멈췄습니다(마지막 이유: {error}). 이 상태로 진행한 뒤 "컷을 더 이어 줘"라고 하면 이어서 씁니다.';break
            continue
        if not thin and weak(clean,set(said),story):
            # Poor picture material (silent cuts, one-word scenes, the same framing over and over): ask once more. The second answer is kept either way.
            thin=True;error='같은 내용으로 다시 쓰세요. '+weak(clean,set(said),story);continue
        thin=False
        # A cut that still copies an earlier cut after the retry is left out; the next batch writes the cuts still missing.
        dup=set(contract.repeated_cuts(clean,story));clean=[c for i,c in enumerate(clean) if i not in dup]
        if not clean:
            fails+=1;error='앞 컷과 똑같은 장면만 썼습니다. 다음에 일어나는 일을 쓰세요.'
            if fails>=3:
                note=f'요청한 {target}컷 중 {done}컷까지만 썼습니다. 같은 장면을 되풀이해 멈췄습니다.';break
            continue
        # A line repeated word for word after the retry is dropped; the cut keeps its other lines.
        for c in ([] if mode=='adapt' else clean):
            seen={contract._norm(x) for x in said}
            c['lines']=[l for l in c.get('lines') or [] if l.get('kind')=='sfx' or len(str(l.get('text')))<3 or contract._norm(l.get('text')) not in seen]
            said+=[str(l.get('text')) for l in c['lines'] if l.get('kind')!='sfx']
        fails=0;error='';known.update(added)
        if kind=='extend':q['cuts']+=clean;q['locations'].update(added)
        else:q['plan']['pages']+=pages_of(clean,q.get('format','page'));q['plan']['locations'].update(added)
    if kept and not count(q):q['plan']['pages'],q['plan']['locations']=kept[0],kept[1]
    if setting:
        # Each place is described on its own, so a later place drifted to another world ('top of a tower' became a modern city). Tie every new place to the episode's setting.
        places=q['locations'] if kind=='extend' else q['plan']['locations']
        for k,v in list(places.items()):
            if isinstance(v,str) and setting.lower() not in v.lower() and len(v)+len(setting)+2<=500:places[k]=v.rstrip(' .,')+', '+setting
    by_look(chars,new());size_notes(chars,new());q['total_cuts']=have+count(q)
    if kind=='extend':q['reason']=f"{have+1}~{have+len(q['cuts'])}번 컷 추가 ({len(q['cuts'])}컷 · 전체 {q['total_cuts']}컷)"
    elif count(q)>1:q['reason']=q['reason'].split(' · 콘티 ')[0]+f" · 콘티 {count(q)}컷"
    return note

# ------------------------------------------------------------------ apply
def save_bible(s,rid,ep,q,d):
    sid,_=ensure(s,rid,ep,d,q['title']);folder,doc=nk_series._load(s.a.kit,sid)
    (folder/'bible.md').write_text(q['text'].strip()+'\n',encoding='utf-8')
    plan_path=Path(s.app.ep_dir(ep,rid))/'plan.yaml';plan=yaml.safe_load(plan_path.read_text(encoding='utf-8')) or {}
    if not flat(plan) and str(plan.get('title','')).startswith('새 작품'):
        from nk_studio_tasks import write_owned
        plan['title']=q['title'];write_owned(s,d,plan_path,yaml.safe_dump(plan,allow_unicode=True,sort_keys=False))
    return sid,doc.get('title')

def _merge(dst,src):
    """Add what is missing, at any depth; never overwrite what the work already has."""
    for k,v in src.items():
        if isinstance(v,dict) and isinstance(dst.get(k),dict):_merge(dst[k],v)
        else:dst.setdefault(k,v)

def extend_work(s,rid,ep,q,d):
    """Append validated cuts to plan.yaml and conti.yaml. Existing cuts, pictures and edits stay as they are."""
    import nk_plan,nk_webtoon as W
    from nk_studio_tasks import write_owned
    plan,_,settings=contract.load_authoring(s,rid,ep);folder=Path(s.app.ep_dir(ep,rid))
    conti=yaml.safe_load((folder/'conti.yaml').read_text(encoding='utf-8'));have=len(flat(plan))
    if have!=q['have']:raise ValueError('컷 수가 바뀌었습니다. 현재 상태에서 다시 요청해 주세요.')
    strip=conti.get('format')=='strip'
    plan=clone(plan);locs=plan.setdefault('locations',{})
    for k,v in q['locations'].items():locs.setdefault(k,v)
    plan['pages']=list(plan.get('pages') or [])+pages_of(q['cuts'],'strip' if strip else 'page')
    info={key:yaml.safe_load((s.a.kit/'characters'/(name+'.yaml')).read_text(encoding='utf-8')) for key,name in plan['cast'].items()}
    compiled,_=nk_plan.compile_plan(plan,info,str(s.a.kit))
    if strip:
        W._flatten_pages(s.app.nk,compiled);fresh=[c for c in compiled['cuts'] if int(c['id'])>have]
        for cut in fresh:cut.pop('rect',None);cut.pop('page',None);cut['size']='832x1216'
        conti['cuts']=list(conti.get('cuts') or [])+fresh
    else:
        fresh_pages=[pg for pg in compiled['pages'] if pg['cuts'] and int(pg['cuts'][0]['id'])>have]
        fresh=[c for pg in fresh_pages for c in pg['cuts']]
        conti['pages']=list(conti.get('pages') or [])+fresh_pages
    if [int(c['id']) for c in fresh]!=list(range(have+1,have+len(q['cuts'])+1)):raise ValueError('새 컷 번호가 기존 콘티와 맞지 않아 붙이지 않았습니다.')
    _merge(conti,{k:v for k,v in compiled.items() if isinstance(v,dict)})          # new places etc.
    # 새 컷의 wear도 그려질 때는 world.wear로 적용된다 (_merge는 기존 목록을 그대로 둔다).
    conti.setdefault('world',{})['wear']=compiled.get('world',{}).get('wear') or []
    for name,value in (('plan.yaml',plan),('conti.yaml',conti)):
        write_owned(s,d,folder/name,yaml.safe_dump(value,allow_unicode=True,sort_keys=False))
    return have+len(fresh)

def episode_work(s,rid,ep,q,d):
    """Create the next episode as its own work: same characters (and locked reference pictures), style and format."""
    from nk_studio_tasks import register_work
    sid,no=ensure(s,rid,ep,d,None);plan,_,settings=contract.load_authoring(s,rid,ep)
    folder,doc=nk_series._load(s.a.kit,sid);nxt=_next_no(s,sid)
    if q.get('summary'):
        for e in doc['episodes']:
            if e['ep']==ep:e['summary']=q['summary']
    n=s.new({'root':rid});ep2=n['ep'];_,_,fp2=s.target(n);d2=s.read(fp2)
    try:
        refs=settings.get('references') or []
        q2={'title':q['title'],'style':settings.get('style',''),'format':settings.get('format','page'),'mode':'idea','source':'','characters':q['characters'],
            'plan':q['plan'],'reference_mode':settings.get('reference_mode','character'),'style_ref':bool(settings.get('style_ref'))}
        register_work(s,rid,ep2,q2,refs,d2,inherit={'cast':dict(plan.get('cast') or {}),'anima_tags':plan.get('anima_tags',''),'settings':{'series':sid,'episode_no':nxt}})
    except Exception:
        shutil.rmtree(Path(s.app.ep_dir(ep2,rid)),ignore_errors=True);fp2.unlink(missing_ok=True);raise
    doc['episodes'].append(_entry(nxt,ep2,q2['format']));nk_series._save(folder,doc)
    return ep2,fp2,d2,nxt

# ------------------------------------------------------------------ projects: a series with its episodes and settings
def _project(s,sid,full=False):
    folder,doc=nk_series._load(s.a.kit,sid);eps=[]
    for e in sorted(doc['episodes'],key=lambda x:int(x['no'])):
        f=Path(s.app.ep_dir(str(e['ep']),'0'))
        if not f.is_dir():continue
        plan=(yaml.safe_load((f/'plan.yaml').read_text(encoding='utf-8')) or {}) if (f/'plan.yaml').is_file() else {}
        st=nk_series._ep_status(s.app,str(e['ep']))
        eps.append({'no':int(e['no']),'ep':str(e['ep']),'title':str(plan.get('title') or ''),'cuts':st.get('cuts') or len(flat(plan)),'drawn':st['drawn'],'synopsis':_synopsis(f,plan)[0],'synopsis_written':_synopsis(f,plan)[2],
                    'summary':str(e.get('summary') or '') if full else bool(e.get('summary'))})
    bible=nk_series._text(folder/'bible.md')
    out={'id':sid,'title':doc.get('title') or sid,'bible':bible if full else bool(bible.strip()),'episodes':eps,'minor_guard':bool(doc.get('minor_guard'))}
    if full:
        import nk_studio_charref
        from nk_studio_tasks import task_states
        chars={};tasks=[]
        for e in eps:
            for c in nk_studio_charref.cast(s,'0',e['ep']):
                info=nk_series._char_info(s.a.kit,str(c['name'])) or {}
                row=chars.setdefault(c['name'],dict({k:c[k] for k in ('key','name','name_ko','ref','skip','subject_type')},appearance=str(info.get('qa_desc') or info.get('anima') or ''),personality=str(info.get('personality') or ''),episodes=[]))
                row['episodes'].append(e['no'])
            _,_,fp=s.target({'root':'0','ep':e['ep']})
            for t in task_states(s.app,'0',e['ep'],s.read(fp).get('tasks',[])):
                tasks.append({'no':e['no'],'ep':e['ep'],'label':t.get('label',''),'status':t.get('status',''),'created':t.get('created',''),'elapsed_s':t.get('elapsed_s',0),'error':t.get('error','')})
        out['characters']=list(chars.values());out['tasks']=sorted(tasks,key=lambda t:t['created'],reverse=True)[:60]
    return out

def projects(s,q):
    """Every series with the works that are its episodes; the work list is grouped by this."""
    root=Path(s.a.kit)/'series'
    if str(q.get('root') or '0')!='0' or not root.is_dir():return {'projects':[]}
    return {'projects':[_project(s,d.name) for d in sorted(root.iterdir()) if nk_series.SID_RE.match(d.name) and (d/'series.yaml').is_file()]}

def project_state(s,q):
    return _project(s,nk_series._dir(s.a.kit,q.get('id')).name,True)

def project_new(s,b):
    """A new series project with an empty first episode, ready for the settings talk."""
    from nk_assistant import atomic
    title=str(b.get('title') or '').strip()[:80]
    if not title:raise ValueError('연재 제목을 적어 주세요.')
    with s.a.lock:
        n=s.new({'root':'0'});ep=n['ep'];_,_,fp=s.target(n);d=s.read(fp)
        sid=nk_series.new(s.a,{'title':title})['id'];folder,doc=nk_series._load(s.a.kit,sid)
        doc['episodes'].append(_entry(1,ep,'page'));nk_series._save(folder,doc)
        _write_settings(s,'0',ep,d,{'series':sid,'episode_no':1})
        from nk_studio_tasks import write_owned
        write_owned(s,d,Path(s.app.ep_dir(ep,'0'))/'plan.yaml',yaml.safe_dump({'title':title+' 1화','pages':[]},allow_unicode=True,sort_keys=False))
        atomic(fp,d)
    return {'ok':True,'id':sid,'ep':ep}

def project_options(s,b):
    """Project switches (series.yaml). minor_guard: every episode of the project hides nudity of characters under 18 (nk_studio_wear)."""
    folder,doc=nk_series._load(s.a.kit,b.get('id'))
    if 'minor_guard' in b:
        if not isinstance(b['minor_guard'],bool):raise ValueError('설정 값을 확인해 주세요.')
        doc['minor_guard']=b['minor_guard']
    nk_series._save(folder,doc)
    return {'ok':True,'minor_guard':bool(doc.get('minor_guard'))}

def project_bible(s,b):
    """Save settings the user edited by hand (and optionally a new project title)."""
    folder,doc=nk_series._load(s.a.kit,b.get('id'));body=str(b.get('text') or '')
    if len(body)>20000:raise ValueError('설정집이 너무 깁니다(2만 자까지).')
    (folder/'bible.md').write_text(body.strip()+'\n',encoding='utf-8')
    title=str(b.get('title') or '').strip()[:80]
    if title and title!=doc.get('title'):doc['title']=title;nk_series._save(folder,doc)
    return {'ok':True}

def project_start(s,b):
    """First (empty) episode for a project that has none yet, e.g. a series made in the 연재 도우미."""
    from nk_assistant import atomic
    from nk_studio_tasks import write_owned
    with s.a.lock:
        sid=nk_series._dir(s.a.kit,b.get('id')).name
        if _project(s,sid)['episodes']:raise ValueError('이미 화가 있는 프로젝트입니다. 다음 화는 마지막 화에서 비서에게 요청해 주세요.')
        folder,doc=nk_series._load(s.a.kit,sid);no=_next_no(s,sid)
        n=s.new({'root':'0'});ep=n['ep'];_,_,fp=s.target(n);d=s.read(fp)
        doc['episodes'].append(_entry(no,ep,'page'));nk_series._save(folder,doc)
        _write_settings(s,'0',ep,d,{'series':sid,'episode_no':no})
        write_owned(s,d,Path(s.app.ep_dir(ep,'0'))/'plan.yaml',yaml.safe_dump({'title':'%s %d화'%(doc.get('title') or '',no),'pages':[]},allow_unicode=True,sort_keys=False))
        atomic(fp,d)
    return {'ok':True,'id':sid,'ep':ep}

def project_rename(s,b):
    folder,doc=nk_series._load(s.a.kit,b.get('id'));title=str(b.get('title') or '').strip()[:80]
    if not title:raise ValueError('연재 제목을 적어 주세요.')
    doc['title']=title;nk_series._save(folder,doc)
    return {'ok':True}

def _delete_plan(s,b):
    """What deleting a project removes. scope 'project': the project and its settings only; 'all': every episode too."""
    from nk_studio_delete import preview
    from nk_studio_tasks import sha
    from nk_assistant import digest
    scope=b.get('scope')
    if scope not in ('project','all'):raise ValueError('삭제 범위를 확인해 주세요.')
    folder=nk_series._dir(s.a.kit,b.get('id'));sid=folder.name;eps=[e['ep'] for e in _project(s,sid)['episodes']]
    own=sorted(p for p in folder.rglob('*') if p.is_file());files=[str(p) for p in own];size=sum(p.stat().st_size for p in own);kept=[];tokens=[]
    if scope=='all':
        plans=[x for x in Path(s.app.ep_dir('x','0')).parent.glob('*/plan.yaml') if x.parent.name not in eps]
        for ep in eps:
            pv=preview(s,{'root':'0','ep':ep,'scope':'work'});files+=pv['files'];size+=pv['bytes'];tokens.append(pv['token'])
            for k in pv['kept']:
                p=Path(k)
                # A character shared only between this project's episodes goes with the last of them.
                if p.parent==Path(s.a.kit)/'characters' and not any(p.stem in x.read_text(encoding='utf-8',errors='replace') for x in plans):
                    if k not in files:files.append(k);size+=p.stat().st_size
                elif k not in kept:kept.append(k)
    token=digest({'sid':sid,'scope':scope,'own':{str(p):sha(p) for p in own},'eps':tokens})
    summary=('프로젝트와 설정집, 그리고 %d개 화 전체(콘티·그림·대화·작업 기록)를 삭제합니다.'%len(eps) if scope=='all'
             else '프로젝트와 설정집만 삭제합니다. %d개 화는 지우지 않고 단독 작품으로 남깁니다.'%len(eps))
    return folder,eps,{'token':token,'files':files,'bytes':size,'kept':kept,'summary':summary}

def project_delete_preview(s,b):
    with s.a.lock:return _delete_plan(s,b)[2]

def project_delete(s,b):
    from nk_studio_delete import preview,delete
    with s.a.lock:
        folder,eps,plan=_delete_plan(s,b)
        if plan['token']!=b.get('token'):raise ValueError('삭제 대상이 변경됐습니다. 목록을 다시 확인해 주세요.')
        if b.get('scope')=='all':
            for ep in reversed(eps):          # later episodes first, so shared characters leave with the first one
                delete(s,{'root':'0','ep':ep,'scope':'work','token':preview(s,{'root':'0','ep':ep,'scope':'work'})['token']})
        else:
            for ep in eps:
                p=Path(s.app.ep_dir(ep,'0'))/'assistant-settings.yaml'
                if p.is_file():
                    st=yaml.safe_load(p.read_text(encoding='utf-8')) or {};st.pop('series',None);st.pop('episode_no',None)
                    p.write_text(yaml.safe_dump(st,allow_unicode=True,sort_keys=False),encoding='utf-8')
        shutil.rmtree(folder)
    return {'ok':True}

# ------------------------------------------------------------------ story: what each episode is about
SYNOPSIS_SCHEMA=obj({'reply':text(900)})
SYNOPSIS_SYSTEM="""너는 만화 편집자다. 한 화의 콘티(컷 순서대로의 장면과 대사)를 읽고, 작가가 '이 화가 어떤 이야기로 만들어졌는지' 확인할 수 있는 줄거리를 한국어로 쓴다.
3~5문장. 사건이 일어나는 순서대로, 누가 무엇을 했고 어떻게 끝나는지 쓴다. 콘티에 없는 내용은 지어내지 않는다. 인물은 characters의 한국어 이름으로 부른다. 감상이나 평가는 쓰지 않는다. reply에만 쓴다."""

def _cut_text(c):
    return str(c.get('description') or c.get('scene') or c.get('sentence') or c.get('action') or '').strip()

def _cut_lines(c):
    out=[]
    for ln in c.get('lines') or []:
        if isinstance(ln,dict) and str(ln.get('text') or '').strip():out.append({'who':str(ln.get('who') or ''),'kind':str(ln.get('kind') or ln.get('type') or 'speech'),'text':str(ln['text']).strip()})
        elif isinstance(ln,str) and ln.strip():out.append({'who':'','kind':'speech','text':ln.strip()})
    return out

def _digest(cuts):
    from nk_assistant import digest
    return digest([[_cut_text(c),[l['text'] for l in _cut_lines(c)]] for c in cuts])

def _story_file(folder):return Path(folder)/'.assistant'/'story.json'

def _synopsis(folder,plan):
    """(text, stale, written by the model?). Without a saved one, the plan's own page notes tell the beats."""
    from nk_assistant import read_json
    saved=read_json(_story_file(folder),{}) or {}
    if saved.get('synopsis'):return saved['synopsis'],saved.get('digest')!=_digest(flat(plan)),True
    notes=[str(pg.get('note') or '').strip() for pg in plan.get('pages') or [] if isinstance(pg,dict)]
    return ' / '.join(n for n in notes if n),False,False

def save_synopsis(s,rid,ep,value):
    from nk_assistant import atomic,now
    folder=Path(s.app.ep_dir(ep,rid));plan=(yaml.safe_load((folder/'plan.yaml').read_text(encoding='utf-8')) or {}) if (folder/'plan.yaml').is_file() else {}
    value=str(value or '').replace(chr(92)+'n',chr(10)).strip()[:1500]
    if value:atomic(_story_file(folder),{'synopsis':value,'digest':_digest(flat(plan)),'at':now()})

def write_synopsis(s,title,chars,cuts,bible=''):
    """One model call. chars: [{key,name}]. Caller holds the GPU lock."""
    names={c.get('key'):c.get('name') or c.get('key') for c in chars}
    rows=[]
    for i,c in enumerate(cuts,1):
        who=[names.get(k,k) for k in (c.get('who') or [])] if isinstance(c.get('who'),list) else []
        said=' '.join('%s"%s"'%((names.get(l['who'],l['who'])+': ') if l['who'] else '',l['text'][:80]) for l in _cut_lines(c))
        rows.append('%d. [%s] %s %s'%(i,'·'.join(who) or '인물 없음',_cut_text(c)[:110],said))
    if len(rows)>120:rows=rows[:60]+['…']+rows[-55:]
    ask={'title':title,'characters':[{'key':c.get('key'),'name':c.get('name')} for c in chars],'conti':rows}
    out=s.a._ollama([{'role':'system','content':SYNOPSIS_SYSTEM},{'role':'user','content':json.dumps(ask,ensure_ascii=False)}],schema=SYNOPSIS_SCHEMA)
    return str(out.get('reply') or '').strip()

def draft_synopsis(s,rid,ep,q):
    """Synopsis of what a create/extend/episode proposal will leave in the work, shown on the card before approval."""
    if q['kind']=='extend':
        plan,chars,_=contract.load_authoring(s,rid,ep);return write_synopsis(s,plan.get('title',''),chars,flat(plan)+q['cuts'])
    return write_synopsis(s,q['title'],q['characters'],flat(q['plan']))

def _cast_names(s,plan):
    out={}
    for key,name in (plan.get('cast') or {}).items():
        info=nk_series._char_info(s.a.kit,str(name)) if re.fullmatch(r'[A-Za-z0-9_-]+',str(name)) else None
        out[str(key)]=str((info or {}).get('name_ko') or key)
    return out

def story(s,q):
    """An episode as a script: synopsis, then every cut's scene and dialogue in order."""
    rid,ep,_=s.target(q)
    if not ep:raise ValueError('화를 선택해 주세요.')
    folder=Path(s.app.ep_dir(ep,rid));plan=(yaml.safe_load((folder/'plan.yaml').read_text(encoding='utf-8')) or {}) if (folder/'plan.yaml').is_file() else {}
    names=_cast_names(s,plan);imgs={int(c['id']):c.get('img') for c in s.app.episode(ep,rid).get('cuts',[]) if c.get('id') is not None}
    pages=[];n=0
    for pg in plan.get('pages') or []:
        rows=[]
        for c in pg.get('cuts') or []:
            n+=1;who=c.get('who') if isinstance(c.get('who'),list) else [c['who']] if isinstance(c.get('who'),str) and c['who']!='none' else []
            rows.append({'id':n,'who':[names.get(k,k) for k in who],'shot':str(c.get('shot') or ''),'text':_cut_text(c),'img':imgs.get(n),
                         'lines':[dict(l,who=names.get(l['who'],l['who'])) for l in _cut_lines(c)]})
        pages.append({'note':str(pg.get('note') or ''),'cuts':rows})
    text_,stale,written=_synopsis(folder,plan)
    return {'ep':ep,'title':str(plan.get('title') or ''),'synopsis':text_,'stale':stale,'written':written,'count':n,'pages':pages}

def story_refresh(s,b):
    """Write (or rewrite) the synopsis from the current plan. Works for any work that has a plan."""
    rid,ep,_=s.target(b)
    if not ep:raise ValueError('화를 선택해 주세요.')
    folder=Path(s.app.ep_dir(ep,rid));plan=(yaml.safe_load((folder/'plan.yaml').read_text(encoding='utf-8')) or {}) if (folder/'plan.yaml').is_file() else {}
    if not flat(plan):raise ValueError('아직 콘티가 없어 줄거리를 쓸 수 없습니다.')
    names=_cast_names(s,plan)
    with s.app.gpu:
        s.a.check_gpu_queue();value=write_synopsis(s,str(plan.get('title') or ''),[{'key':k,'name':v} for k,v in names.items()],flat(plan))
    if not value:raise ValueError('줄거리를 쓰지 못했습니다. 잠시 뒤 다시 눌러 주세요.')
    save_synopsis(s,rid,ep,value)
    return {'ok':True,'synopsis':value}

def hint(reason):
    """Offer a concrete choice only when it addresses the remaining obstacle."""
    table=(('원문에 없는 대사','원문을 그대로 옮기는 각색이 아니라면 "원문 없이 새로 창작해줘"라고 보내 주세요.'),
           ('다른 컷','어느 컷을 고칠지 "3번 컷"처럼 번호로 알려 주세요.'),('컷은 이 작품에 없습니다','있는 컷 번호로 다시 말해 주세요.'),
           ('기준 그림','패널의 「인물 기준 그림」에서 인물마다 한 장을 고정하거나 「글로만 그리기」를 고른 뒤 다시 요청해 주세요.'),
           ('등록 인물은','이 장면에서 그 이름이 가리키는 인물을 알려 주세요.'),
           ('한 컷에 그릴 수','같은 순간을 두 컷으로 나눌지, 한 컷에 담을 두 사람을 정할지 알려 주세요.'),
           ('외형','새 후보에서 가장 달라 보여야 할 특징 하나를 알려 주세요.'),('장소','배경을 한 줄로 알려 주세요(예: 해 질 녘의 학교 옥상).'))
    for key,value in table:
        if key in reason:return '할 수 있는 것: '+value
    return ''

CHARACTER=obj({'kind':{'const':'character'},'reason':text(600),'characters':array(contract.NATIVE_CHAR,4)})

def character_work(s,rid,ep,q,d):
    """Change registered characters for the whole work: files, every cut's compiled prompt, and the locked picture."""
    import nk_plan
    from nk_studio_tasks import write_owned
    plan,_,settings=contract.load_authoring(s,rid,ep);folder=Path(s.app.ep_dir(ep,rid))
    conti=yaml.safe_load((folder/'conti.yaml').read_text(encoding='utf-8'))
    info={key:yaml.safe_load((s.a.kit/'characters'/(name+'.yaml')).read_text(encoding='utf-8')) for key,name in plan['cast'].items()}
    for ch in q['characters']:
        fresh=contract.char_file(ch,plan['cast'][ch['key']]);keep={k:v for k,v in info[ch['key']].items() if k not in fresh and k!='assistant_ref'}
        info[ch['key']]=dict(keep,**fresh)          # the old reference picture no longer matches the new look
    compiled,_=nk_plan.compile_plan(plan,info,str(s.a.kit));fresh={int(c['id']):c for pg in compiled['pages'] for c in pg['cuts']}
    groups=[pg['cuts'] for pg in conti['pages']] if conti.get('pages') else [conti.get('cuts') or []]
    for cuts in groups:
        for old in cuts:
            new=fresh.get(int(old['id']))
            if not new:continue
            for key in ('scene','cast','char','anima_act','text'):
                if key in new:old[key]=new[key]
                else:old.pop(key,None)
    for ch in q['characters']:
        write_owned(s,d,s.a.kit/'characters'/(plan['cast'][ch['key']]+'.yaml'),yaml.safe_dump(info[ch['key']],allow_unicode=True,sort_keys=False))
    write_owned(s,d,folder/'conti.yaml',yaml.safe_dump(conti,allow_unicode=True,sort_keys=False))
    return [ch['key'] for ch in q['characters']]

RECAST=obj({'kind':{'const':'recast'},'reason':text(600),'keys':array(text(64),6)})

def validate_recast(s,rid,ep,q):
    """New reference-picture candidates for registered characters; their settings stay as they are."""
    import nk_studio_charref as R
    rows=R.cast(s,rid,ep) if ep else []
    if not rows:raise ValueError('이 작품에는 아직 등록된 인물이 없습니다. 콘티를 먼저 만들면 인물이 등록되고 기준 그림 후보를 만들 수 있습니다.')
    by={}
    for r in rows:by[str(r['key'])]=r['key'];by[str(r['name_ko'])]=r['key']
    asked=[str(k).strip() for k in q.get('keys') or [] if str(k).strip()]
    keys=list(dict.fromkeys(by[k] for k in asked if k in by))
    if asked and not keys:raise ValueError("'%s'는 이 작품에 없는 인물입니다. 다시 만들 수 있는 인물: %s"%(', '.join(asked),', '.join('%s(%s)'%(r['name_ko'],r['key']) for r in rows)))
    if not asked:keys=[r['key'] for r in rows]
    names={r['key']:r['name_ko'] for r in rows}
    return {'kind':'recast','keys':keys,'reason':'인물 기준 그림 후보를 다시 만듭니다 · '+', '.join(names[k] for k in keys)+' (인물 설정은 그대로, 지금 고정한 그림은 풀림, 이미 그린 컷은 그대로)'}

def recast_work(s,rid,ep,q,d):
    """Release the locked picture of each character so the new candidates can be chosen. Returns their Korean names."""
    import nk_studio_charref as R
    from nk_studio_tasks import write_owned
    conti=R._conti(Path(s.app.ep_dir(ep,rid)));names=[]
    for key in q['keys']:
        p=R.char_path(s.a.kit,str((conti.get('chars') or {}).get(key)));ch=yaml.safe_load(p.read_text(encoding='utf-8')) or {}
        names.append(str(ch.get('name_ko') or key))
        if 'assistant_ref' in ch:
            ch.pop('assistant_ref');write_owned(s,d,p,yaml.safe_dump(ch,allow_unicode=True,sort_keys=False))
    return names

KEEP_ON_REWRITE=('.assistant','.assistant-work','assistant-settings.yaml','cover.yaml','plan.yaml','conti.yaml')
def rewrite_work(s,rid,ep,q,d):
    """Replace this episode's plan with a new one. Characters (and their locked pictures), style and series link stay.
    The old plan and everything drawn from it move to .assistant/rewrite_<time>/ — nothing is deleted."""
    import time
    from nk_studio_tasks import register_work
    plan,_,settings=contract.load_authoring(s,rid,ep);folder=Path(s.app.ep_dir(ep,rid))
    backup=folder/'.assistant'/('rewrite_'+time.strftime('%Y%m%d_%H%M%S'));backup.mkdir(parents=True)
    for name in ('plan.yaml','conti.yaml'):
        if (folder/name).is_file():shutil.copy2(folder/name,backup/name)
    try:
        q2={'title':q['title'],'style':settings.get('style') or 'anime coloring, lineart','format':q['format'],'mode':'idea','source':'','characters':q['characters'],
            'plan':q['plan'],'reference_mode':settings.get('reference_mode','character'),'style_ref':bool(settings.get('style_ref'))}
        register_work(s,rid,ep,q2,settings.get('references') or [],d,inherit={'cast':dict(plan.get('cast') or {}),'anima_tags':plan.get('anima_tags',''),'settings':{}})
    except Exception:
        shutil.rmtree(backup,ignore_errors=True);raise
    # Pictures, poses and assembled pages belong to the old cut numbers.
    for p in list(folder.iterdir()):
        if p.name not in KEEP_ON_REWRITE:shutil.move(str(p),str(backup/p.name))
    _story_file(folder).unlink(missing_ok=True)
    return backup

def draw_until(text,cuts):
    """The last cut the user asked to draw: a number, 0 for 'all the rest', None when the message does not say."""
    t=str(text or '');missing=[c['id'] for c in cuts if not c.get('img')]
    m=re.search(r'(\d+)\s*(?:번|컷)?\s*(?:컷)?\s*(?:~|-|부터|에서)\s*(\d+)\s*(?:번|컷)',t) or re.search(r'()(\d+)\s*(?:번|컷)\s*(?:컷)?\s*까지',t)
    if m:return int(m.group(2))
    m=re.search(r'(\d+)\s*(?:컷|장|개)\s*(?:만|씩)?\s*(?:더\s*)?(?:그려|그리|진행|만들)',t)
    if m and missing:return missing[min(int(m.group(1)),len(missing))-1]
    if re.search(r'나머지|남은|전부|모두|끝까지|다\s*(그려|진행)',t):return 0
    return None
