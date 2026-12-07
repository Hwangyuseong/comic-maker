import sys,json,time,tempfile,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import nk
from nk_assistant import Assistant,SYSTEM
from types import SimpleNamespace
with tempfile.TemporaryDirectory() as d:
 a=Assistant(SimpleNamespace(kit=d,nk=nk,gpu=threading.Lock(),episodes=lambda r:[]))
 t=time.time()
 messages=[{"role":"system","content":SYSTEM},{"role":"user","content":"새 단편 페이지 만화. 화풍은 선명한 일본 TV 애니 스타일로 확정. 주인공 하루는 검은 단발머리와 초록 재킷을 입은 성인 여성이고 차분하게 말해. 기차역에서 출발하는 2컷 이야기를 만들 거야. 모든 외형은 정했으니 질문 없이 캐릭터 설정만 제안해줘."}]
 try:
  data=a._ollama(messages)
  p=a.create({"title":"실연결 검증","style":"anime"});e=p["episodes"][0]
  q=a.validate_proposal(p,e,data.get("proposal"),[])
  result={"ok":True,"seconds":round(time.time()-t,1),"reply":data,"validated_kind":q["kind"]}
 except Exception as ex:result={"ok":False,"seconds":round(time.time()-t,1),"error":str(ex)}
 Path("local_setup/assistant-ollama-smoke.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
 print(json.dumps(result,ensure_ascii=False))

