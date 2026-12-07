// 연재 도우미: 설정집 -> 인물 -> 회차(줄거리 먼저 -> 글콘티 -> 그리기 -> 요약)
// 외부 AI 모드: 요청 글과 첨부 파일을 보여 주고, 사용자가 받아 온 답을 붙여 넣는다.
// 로컬 AI 모드: 같은 요청 글을 이 PC의 로컬 모델이 바로 써서 답 칸에 초안을 채운다.
(()=>{"use strict";
const T=document.getElementById("series-helper-toggle");
if(window.CV){if(T)T.hidden=true;return}
const q=s=>document.querySelector(s),esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function api(path,b){const r=await fetch("/api/assistant/series/"+path,{method:b?"POST":"GET",headers:{"X-NK":"1","X-NK-K":window.NKK,"Content-Type":"application/json"},body:b?JSON.stringify(b):undefined});const d=await r.json();if(!r.ok||d.error)throw Error(d.error||"요청 실패");return d}
const ls={get:k=>{try{return localStorage.getItem(k)}catch(e){return null}},set:(k,v)=>{try{localStorage.setItem(k,v)}catch(e){}}};
const S={open:false,id:ls.get("sh-id")||"",no:Number(ls.get("sh-no"))||0,data:null,sig:"",req:{},keep:{},result:{}};
document.body.insertAdjacentHTML("beforeend",'<aside id="series-helper" hidden><div class="sh-head"><strong>📖 연재 도우미</strong><button id="sh-close" aria-label="닫기">×</button></div>'+
 '<div class="sh-top"><select id="sh-series" aria-label="연재 선택"></select><button id="sh-new">새 연재</button></div>'+
 '<label class="sh-mode"><input type="checkbox" id="sh-local"> 로컬 AI로 직접 작업 (외부 AI 안내 안 함)</label>'+
 '<p class="sh-note" id="sh-note"></p><div id="sh-body"></div><p id="sh-error" class="sh-err"></p></aside>');
const err=s=>{q("#sh-error").textContent=s||""};
const toastMsg=(m,t)=>{if(typeof toast==="function")toast(m,t||4000)};

// ---------- 입력 보존 (다시 그려도 사용자가 쓰던 글이 사라지지 않게)
function keep(){document.querySelectorAll("#sh-body [data-keep]").forEach(el=>{S.keep[el.id]=el.type==="checkbox"?el.checked:el.value})}
function restore(){document.querySelectorAll("#sh-body [data-keep]").forEach(el=>{if(!(el.id in S.keep))return;if(el.type==="checkbox")el.checked=S.keep[el.id];else if(S.keep[el.id]!=="")el.value=S.keep[el.id]})}

// ---------- 한 단계의 '요청 글 -> 답' 칸
function flow(step,key,label,saveLabel){
 const d=S.data,local=d.mode==="local",run=d.running||{},busy=run.step&&!run.error,mine=busy&&run.step===step;
 const draft=(d.drafts||{})[key]||"";let h="";
 if(local){
  h+='<div class="sh-row"><button class="sh-pri" data-act="local" data-step="'+step+'"'+(busy?" disabled":"")+'>로컬 AI로 '+label+'</button></div>';
  if(mine)h+='<div class="sh-running">● 로컬 AI가 쓰는 중 · '+Math.max(0,Math.floor(Date.now()/1000-run.started))+'초 (글콘티는 몇 분 걸릴 수 있음)</div>';
  if(run.error&&run.step===step)h+='<p class="sh-bad">로컬 AI 오류: '+esc(run.error)+'</p>';
 }else{
  h+='<div class="sh-row"><button data-act="request" data-step="'+step+'">'+label+' 요청 글 만들기</button></div>';
  const r=S.req[key];
  if(r){h+='<div class="sh-req">'+(r.attach.length?'<div>① 외부 AI 새 대화에 첨부: '+r.attach.map(a=>'<a href="/api/assistant/series/file?name='+encodeURIComponent(a.name)+'&k='+encodeURIComponent(window.NKK)+'" download="'+esc(a.name)+'">'+esc(a.name)+'</a> <span class="sh-mute">('+esc(a.path)+')</span>').join(", ")+'</div>':'<div>① 외부 AI 대화에 아래 글을 보냄 (첨부 없음)</div>')+
   '<div>② 이 글을 복사해서 보내기 <button data-act="copy" data-key="'+key+'">복사</button></div><textarea readonly id="sh-reqtext-'+key+'">'+esc(r.text)+'</textarea><div>③ AI 답 전체를 아래 칸에 붙여 넣고 저장</div></div>'}
 }
 h+='<textarea data-keep id="sh-ans-'+key+'" placeholder="'+(local?"로컬 AI 초안이 여기에 나옵니다 (고쳐서 저장 가능)":"외부 AI의 답 전체를 여기에 붙여 넣기")+'">'+esc(draft)+'</textarea>'+
  '<div class="sh-row"><button class="sh-pri" data-act="save" data-step="'+step+'">'+(saveLabel||"답 저장")+'</button></div>';
 return h;
}

function render(){
 const d=S.data;const body=q("#sh-body");
 if(!d){body.innerHTML='<p class="sh-note">위에서 연재를 고르거나 「새 연재」를 눌러 시작하세요.</p>';q("#sh-note").textContent="";return}
 keep();const focus=document.activeElement&&document.activeElement.closest("#sh-body")?{id:document.activeElement.id,s:document.activeElement.selectionStart,e:document.activeElement.selectionEnd}:null;
 q("#sh-local").checked=d.mode==="local";
 q("#sh-note").innerHTML=d.mode==="local"?"로컬 AI(이 PC의 12B 모델)가 각 단계 답을 직접 씁니다. 외부 AI보다 품질이 낮을 수 있으니 초안을 확인하고 저장하세요.":
  "각 단계의 요청 글을 외부 AI(ChatGPT·Gemini·Claude·Grok 등)에 보내고, 받은 답을 붙여 넣습니다. 글콘티는 원래 검사와 원래 그리기로 이어집니다.";
 let h=d.models_ok?"":'<div class="sh-warn">DWPose 모델(models/dwpose/dw-ll_ucoco_384.onnx)이 없어 그리기가 자세 잡는 컷에서 멈춥니다. 안내서의 필수 모델을 먼저 받아 주세요.</div>';
 // 1. 설정집
 h+='<details class="sh-step" '+(d.bible?"":"open")+'><summary>1. 작품 설정집 '+(d.bible?'<span class="sh-ok">✓</span>':'')+'</summary>'+
  (d.bible?'<details><summary class="sh-mute">지금 설정집 보기</summary><div class="sh-pre">'+esc(d.bible)+'</div></details>':'')+
  '<textarea data-keep id="sh-bible-in" data-field="'+(d.bible?"revise":"idea")+'" placeholder="'+(d.bible?"고칠 점 (예: 마법 체계를 원소 4가지로)":"작품 아이디어: 장르, 세계관, 분위기, 주인공 구상 (예: 드래곤이 사는 대륙의 토벌대 이야기, 진지하고 실감 나게)")+'"></textarea>'+
  flow("bible","bible",d.bible?"설정집 고치기":"설정집 쓰기")+'</details>';
 // 2. 인물
 const chars=d.characters||[];
 h+='<details class="sh-step" '+(d.bible&&!chars.length?"open":"")+'><summary>2. 인물 설정 ('+chars.length+'명)</summary><div class="sh-chars">'+
  chars.map(c=>'<div><span>'+esc(c.name_ko)+' <span class="sh-mute">'+esc(c.name)+(c.exists?'':' · 파일 없음')+(c.story&&c.story.role?' · '+esc(c.story.role):'')+'</span></span><button data-act="rmchar" data-name="'+esc(c.name)+'">빼기</button></div>').join("")+'</div>'+
  ((d.other_characters||[]).length?'<div class="sh-row"><select id="sh-other">'+d.other_characters.map(n=>'<option>'+esc(n)+'</option>').join("")+'</select><button data-act="addchar">기존 캐릭터 넣기</button></div>':'')+
  '<textarea data-keep id="sh-char-in" data-field="brief" placeholder="만들 인물 (예: 카엘 — 과묵한 베테랑 기사, 금발에 은색 판금 갑옷, 파란 망토)"></textarea>'+
  '<label class="sh-mute"><input type="checkbox" data-keep id="sh-overwrite"> 같은 이름이 이 연재에 있으면 덮어쓰기</label>'+
  flow("character","character","인물 파일 쓰기","캐릭터 파일 저장")+'</details>';
 // 3. 회차
 const eps=d.episodes||[];if(eps.length&&!eps.some(e=>e.no===S.no))S.no=eps[eps.length-1].no;
 const e=eps.find(x=>x.no===S.no);
 h+='<details class="sh-step" open><summary>3. 회차</summary><div class="sh-row"><select id="sh-ep">'+eps.map(x=>'<option value="'+x.no+'"'+(x.no===S.no?" selected":"")+'>'+x.no+'화 · '+esc(x.ep)+'</option>').join("")+'</select><button data-act="newep">새 화</button></div>';
 if(e){
  const st=e.status||{},r=e.request||{},k=n=>n+"_"+e.no;
  h+='<p class="sh-mute">'+(st.done?'<span class="sh-ok">완성</span> · ':'')+(st.plan?'계획표 있음':'계획표 없음')+(st.cuts?' · 그린 컷 '+st.drawn+'/'+st.cuts:'')+(st.plan?' · <a href="#" data-act="open" data-ep="'+esc(e.ep)+'">작업실에서 보기</a>':'')+'</p>';
  // 3-1 줄거리
  const cast=r.cast||chars.map(c=>c.name);
  h+='<div class="sh-sub"><b>① 줄거리 먼저 '+(e.plot_ok?'<span class="sh-ok">✓ 승인</span>':e.plot?'<span class="sh-bad">승인 전</span>':'')+'</b>'+
   '<textarea data-keep id="sh-plot-idea-'+e.no+'" data-field="idea" placeholder="이번 화 내용 (예: 둘만 남은 토벌대가 용의 둥지에 들어가 싸운다)">'+esc(r.idea||"")+'</textarea>'+
   '<div class="sh-grid"><label class="sh-mute">쪽수 <select data-keep id="sh-plot-pages-'+e.no+'" data-field="pages">'+[2,3,4,5].map(n=>'<option'+((r.pages||3)==n?" selected":"")+'>'+n+'</option>').join("")+'</select></label>'+
   '<input type="text" data-keep id="sh-plot-mood-'+e.no+'" data-field="mood" placeholder="분위기" value="'+esc(r.mood||"")+'"></div>'+
   '<input type="text" data-keep id="sh-plot-scene-'+e.no+'" data-field="scene" placeholder="꼭 넣을 장면 (선택)" value="'+esc(r.scene||"")+'">'+
   '<input type="text" data-keep id="sh-plot-tags-'+e.no+'" data-field="tags" placeholder="꼭 넣을 태그 (선택, 예: 불, 용)" value="'+esc(r.tags||"")+'">'+
   '<input type="text" data-keep id="sh-plot-ending-'+e.no+'" data-field="ending" placeholder="끝 반전·마무리 (선택)" value="'+esc(r.ending||"")+'">'+
   '<div class="sh-cast">등장: '+chars.map(c=>'<label><input type="checkbox" data-cast value="'+esc(c.name)+'"'+(cast.includes(c.name)?" checked":"")+'> '+esc(c.name_ko)+'</label>').join("")+'</div>'+
   (e.plot?'<div class="sh-pre">'+esc(e.plot)+'</div><div class="sh-row">'+(e.plot_ok?'<button data-act="unapprove">승인 취소</button>':'<button class="sh-pri" data-act="approve">이 줄거리로 승인</button>')+'</div>'+
     '<input type="text" data-keep id="sh-plot-revise-'+e.no+'" data-field="revise" placeholder="줄거리 고칠 점 (적으면 고쳐 달라는 요청이 됨)">':'')+
   flow("plot",k("plot"),e.plot?"줄거리 (다시)":"줄거리","줄거리 저장")+'</div>';
  // 3-2 글콘티
  const c=e.check||{};
  h+='<div class="sh-sub"><b>② 글콘티 '+(c.passed?'<span class="sh-ok">✓ 검사 통과</span>':c.can_make?'<span class="sh-bad">고칠 점 있음</span>':c.error?'<span class="sh-bad">불통과</span>':'')+'</b>'+
   '<div class="sh-row">형식 <label><input type="radio" name="sh-fmt" value="page"'+(e.format!=="strip"?" checked":"")+'> 페이지 만화</label><label><input type="radio" name="sh-fmt" value="strip"'+(e.format==="strip"?" checked":"")+'> 세로 웹툰</label></div>';
  if(!e.plot_ok)h+='<p class="sh-mute">줄거리를 승인하면 글콘티를 받을 수 있습니다.</p>';
  else{
   if(c.title||c.error)h+='<div class="sh-pre">'+esc((c.title?c.title+" · "+(c.pages||"?")+"쪽 "+(c.cuts||"?")+"컷"+(c.est_s?" · 그리기 약 "+Math.round(c.est_s/60)+"분":""):"")+(c.error?"\n오류: "+c.error:"")+((c.notes||[]).length?"\n참고:\n- "+c.notes.join("\n- "):""))+'</div>';
   if(c.fix_prompt)h+='<details><summary class="sh-bad">고칠 점 보기</summary><div class="sh-pre">'+esc(c.fix_prompt)+'</div></details><div class="sh-row">'+(d.mode==="local"?'<button data-act="localfix"'+((d.running||{}).step&&!(d.running||{}).error?" disabled":"")+'>로컬 AI로 고치기</button>':'<button data-act="fixreq">고칠 점 요청 글 만들기</button>')+'</div>';
   if(S.req["fix_"+e.no])h+='<div class="sh-req"><div>같은 외부 AI 대화에 이 글을 보내고, 새 답을 아래 칸에 붙여 넣기 <button data-act="copy" data-key="fix_'+e.no+'">복사</button></div><textarea readonly id="sh-reqtext-fix_'+e.no+'">'+esc(S.req["fix_"+e.no].text)+'</textarea></div>';
   h+=flow("conti",k("conti"),"글콘티","답 저장 + 원래 검사");
   if(c.can_make&&!st.drawn)h+='<div class="sh-row"><button class="sh-pri" data-act="make">'+(c.passed?"그리기 시작":"고칠 점 그대로 두고 그리기")+'</button><span class="sh-mute">작업 줄에 넣음 (공유 GPU가 비면 시작)</span></div>';
  }
  h+='</div>';
  // 3-3 회차 요약
  h+='<div class="sh-sub"><b>③ 회차 요약 '+(e.summary?'<span class="sh-ok">✓</span>':'')+'</b><p class="sh-mute">다음 화 요청에 자동으로 들어갑니다.</p>'+
   (e.summary?'<div class="sh-pre">'+esc(e.summary)+'</div>':'')+(st.plan?flow("summary",k("summary"),"요약","요약 저장"):'<p class="sh-mute">계획표가 생기면 요약할 수 있습니다.</p>')+'</div>';
 }else h+='<p class="sh-mute">「새 화」를 눌러 1화를 시작하세요.</p>';
 h+='</details>';
 const opened=[...body.querySelectorAll("details")].map(x=>x.open);
 body.innerHTML=h;restore();
 if(opened.length)[...body.querySelectorAll("details")].forEach((x,i)=>{if(i<opened.length)x.open=opened[i]});
 if(focus&&focus.id){const el=document.getElementById(focus.id);if(el){el.focus();try{el.setSelectionRange(focus.s,focus.e)}catch(e){}}}
}

// ---------- 서버
async function loadList(){const r=await api("list");const sel=q("#sh-series");
 sel.innerHTML='<option value="">연재 선택…</option>'+r.series.map(s=>'<option value="'+s.id+'"'+(s.id===S.id?" selected":"")+'>'+esc(s.title)+' ('+s.episodes+'화)</option>').join("");
 if(S.id&&!r.series.some(s=>s.id===S.id)){S.id="";ls.set("sh-id","")}}
async function load(force){if(!S.id){S.data=null;render();return}
 try{const d=await api("state?id="+encodeURIComponent(S.id));
  const sig=JSON.stringify([d.running,d.episodes.map(e=>[e.status,e.check&&e.check.at,e.plot,e.plot_ok,e.summary,e.format]),Object.keys(d.drafts),d.characters.length,d.bible.length,d.mode]);
  if(force||sig!==S.sig){S.sig=sig;S.data=d;render()}else S.data=d;
  if(d.running&&d.running.step&&!d.running.error){const el=q("#sh-body .sh-running");if(el)el.textContent="● 로컬 AI가 쓰는 중 · "+Math.max(0,Math.floor(Date.now()/1000-d.running.started))+"초 (글콘티는 몇 분 걸릴 수 있음)"}
 }catch(e){err(e.message)}}
function inputs(step){const b={id:S.id,step};const sub=step==="bible"?"#sh-bible-in":step==="character"?"#sh-char-in":null;
 if(sub){const el=q(sub);if(el)b[el.dataset.field]=el.value}
 if(["plot","conti","summary"].includes(step)){b.no=S.no;
  document.querySelectorAll('#sh-body [id^="sh-plot-"][id$="-'+S.no+'"]').forEach(el=>{b[el.dataset.field]=el.value});
  b.cast=[...document.querySelectorAll("#sh-body [data-cast]:checked")].map(x=>x.value);if(!b.cast.length)delete b.cast;
  if(step!=="plot")delete b.revise}
 return b}
const ansKey=step=>["bible","character"].includes(step)?step:step+"_"+S.no;

q("#sh-body").onclick=async ev=>{const b=ev.target.closest("[data-act]");if(!b)return;const act=b.dataset.act;if(act==="open"){ev.preventDefault();if(typeof loadEp==="function")loadEp(b.dataset.ep);return}
 if(b.tagName==="BUTTON")b.disabled=true;err("");
 try{
  if(act==="request"){const step=b.dataset.step;S.req[ansKey(step)]=await api("request",inputs(step));render()}
  else if(act==="copy"){const t=q("#sh-reqtext-"+b.dataset.key);try{await navigator.clipboard.writeText(t.value);toastMsg("복사함 — 외부 AI 대화에 붙여 넣기")}catch(e){t.select();toastMsg("글을 직접 복사해 주세요")}}
  else if(act==="local"){const step=b.dataset.step;S.keep["sh-ans-"+ansKey(step)]="";await api("local",inputs(step));await load(true)}
  else if(act==="localfix"){S.keep["sh-ans-conti_"+S.no]="";await api("local",{id:S.id,step:"conti",no:S.no,fix:true});await load(true)}
  else if(act==="fixreq"){S.req["fix_"+S.no]=await api("request",{id:S.id,step:"conti",no:S.no,fix:true});render()}
  else if(act==="save"){const step=b.dataset.step,el=q("#sh-ans-"+ansKey(step));const body=Object.assign(inputs(step),{text:el.value});if(step==="character")body.overwrite=q("#sh-overwrite").checked;
   if(step==="conti"){b.textContent="검사 중… (몇 초~1분)"}
   const r=await api("save",body);S.keep[el.id]="";delete S.req[ansKey(step)];delete S.req["fix_"+S.no];
   if(step==="conti")toastMsg(r.passed?"✓ 검사 통과 — 「그리기 시작」을 누르세요":r.can_make?"고칠 점이 있습니다 (그대로 그릴 수도 있음)":"검사 불통과: "+(r.error||""),6000);
   else toastMsg(step==="character"?"캐릭터 파일 저장: "+r.name+" (글콘티 첨부 파일도 새로 만듦)":"저장했습니다");
   if(["bible","character"].includes(step)){const i=q(step==="bible"?"#sh-bible-in":"#sh-char-in");if(i){i.value="";S.keep[i.id]=""}}
   if(step==="plot"){const rv=q("#sh-plot-revise-"+S.no);if(rv){rv.value="";S.keep[rv.id]=""}}
   await load(true)}
  else if(act==="approve"||act==="unapprove"){await api("approve",{id:S.id,no:S.no,ok:act==="approve"});await load(true)}
  else if(act==="make"){const r=await api("make",{id:S.id,no:S.no});toastMsg("작업 줄에 넣음: "+r.job,6000);if(typeof refresh==="function")refresh();await load(true)}
  else if(act==="newep"){const r=await api("episode",{id:S.id});S.no=r.no;ls.set("sh-no",r.no);await loadList();await load(true)}
  else if(act==="addchar"){await api("add-character",{id:S.id,name:q("#sh-other").value});await load(true)}
  else if(act==="rmchar"){if(!confirm("이 연재 목록에서만 뺍니다 (캐릭터 파일은 그대로). 뺄까요?"))return;await api("remove-character",{id:S.id,name:b.dataset.name});await load(true)}
 }catch(e){err(e.message);if(act==="save")toastMsg(e.message,7000)}finally{if(b.tagName==="BUTTON"&&document.body.contains(b))b.disabled=false}};
q("#sh-body").onchange=async ev=>{const t=ev.target;
 if(t.id==="sh-ep"){keep();S.no=Number(t.value);ls.set("sh-no",S.no);render();return}
 if(t.name==="sh-fmt"){try{await api("format",{id:S.id,no:S.no,format:t.value});await load(true)}catch(e){err(e.message)}}};
q("#sh-series").onchange=async()=>{S.id=q("#sh-series").value;ls.set("sh-id",S.id);S.req={};S.keep={};S.sig="";err("");await load(true)};
q("#sh-new").onclick=async()=>{const title=prompt("연재 제목");if(!title)return;try{const r=await api("new",{title});S.id=r.id;ls.set("sh-id",S.id);S.req={};S.keep={};await loadList();await load(true)}catch(e){err(e.message)}};
q("#sh-local").onchange=async()=>{try{await api("mode",{id:S.id,mode:q("#sh-local").checked?"local":"external"});await load(true)}catch(e){err(e.message);q("#sh-local").checked=!q("#sh-local").checked}};
function toggle(on){S.open=on;q("#series-helper").hidden=!on;document.body.classList.toggle("series-helper-open",on);
 if(on){const sa=q("#studio-assistant");if(sa&&!sa.hidden)q("#sa-close")?.click();loadList().then(()=>load(true)).catch(e=>err(e.message))}}
if(T)T.onclick=()=>toggle(!S.open);q("#sh-close").onclick=()=>toggle(false);
document.getElementById("studio-assistant-toggle")?.addEventListener("click",()=>{if(S.open)toggle(false)});
setInterval(()=>{if(S.open&&S.id)load(false)},3000);
})();
