(()=>{"use strict";
if(window.CV){document.getElementById("studio-assistant-toggle").hidden=true;return}
const q=s=>document.querySelector(s),esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const st={showHistory:false,finished:"",open:false,target:"",root:"0",ep:"",cuts:[],attachments:[],data:null,loading:false,stamp:"",sending:false,uploading:0};
const pic=x=>"/api/assistant/image?id="+encodeURIComponent(x.id)+"&k="+encodeURIComponent(window.NKK);
const thumbs=xs=>(xs||[]).map(x=>'<a href="'+pic(x)+'" target="_blank" rel="noopener"><img src="'+pic(x)+'" alt="'+esc(x.name)+'" title="'+esc(x.name)+'"></a>').join("");
async function api(path,b){const r=await fetch("/api/assistant/"+path,{method:b?"POST":"GET",headers:{"X-NK":"1","X-NK-K":window.NKK,"Content-Type":"application/json"},body:b?JSON.stringify(b):undefined});const d=await r.json();if(!r.ok)throw Error(d.error||"요청 실패");return d}
document.body.insertAdjacentHTML("beforeend",'<aside id="studio-assistant" hidden><div class="sa-head"><strong>✦ 만화 비서</strong><button id="sa-close" aria-label="비서 닫기">×</button></div><div class="sa-context"><strong id="sa-title">작품 미선택</strong><label title="Qwen4 추론 강도. 기획·콘티·검수 품질 우선이면 높음(기본)을 권장합니다. 간단한 수정은 낮음/끔으로 더 빠르게 할 수 있습니다.">추론 강도 (Qwen4)<select id="sa-effort" aria-label="비서 추론 강도"><option value="off">끔 (가장 빠름)</option><option value="low">낮음 (빠름)</option><option value="high" selected>높음 (기본 · 품질 우선)</option><option value="xhigh">매우 높음 (Max)</option></select></label><label>확인할 컷 (Ctrl로 여러 컷 선택)<select id="sa-cuts" multiple size="3" aria-label="비서 확인할 컷"></select></label><small id="sa-selection"></small><label title="켜 두면 비서가 준비한 작업(콘티 저장, 인물 그림, 컷 그리기, 콘티 새로 쓰기 등)을 확인 버튼 없이 바로 실행합니다. 끄면 줄거리를 보고 「이 내용으로 진행」을 눌러야 실행됩니다."><input id="sa-auto" type="checkbox" checked> 비서에게 맡기기 · 확인 없이 바로 실행</label><label><input id="sa-view" type="checkbox" checked> 선택한 컷 이미지도 함께 보기</label><label title="그림체만 참고할 때 첨부 이미지를 참조 어댑터에 약하게(0.6) 함께 넣습니다. 시험에서 색감이 정돈됐지만 첨부 그림체를 그대로 옮기지는 못했습니다."><input id="sa-styleref" type="checkbox"> 그림체 참고에 약한 이미지 참조도 쓰기<br><small>생성 시간 약 2배 · 첨부 속 인물 특징이 조금 섞일 수 있음</small></label></div><div class="sa-tools sa-work-tools"><button id="sa-new-work">＋ 새 작품</button><button id="sa-delete" class="sa-danger-outline" title="이 작품의 비서 대화·작업 이력·작품 전체 중 골라서 삭제">🗑 대화·작품 삭제</button></div><div id="sa-chars"></div><div id="sa-work-status" aria-live="polite"></div><div id="sa-messages" aria-live="polite"></div><div id="sa-pending"></div><form id="sa-form"><textarea id="sa-input" aria-label="원래 작업실 비서 요청" placeholder="이미지를 첨부하거나 현재 컷에 대해 물어보세요." maxlength="8000"></textarea><div class="sa-tools"><label class="sa-upload">＋ 이미지<input id="sa-file" type="file" accept="image/png,image/jpeg,image/webp" multiple hidden></label><button type="submit" id="sa-send">보내기</button></div><small title="첨부 용도는 대화로 정합니다. 화풍만 요청하면 분석 문장을 적용합니다.">PNG·JPG·WebP · 8MB/장 · 최대 3장</small><div id="sa-error" role="status"></div></form><a class="sa-new" href="/assistant" target="_blank">이전 도우미의 작품 열기 ↗</a></aside><dialog id="sa-confirm"><h3>기존 작업실에서 실행할 내용</h3><div id="sa-review"></div><div class="sa-tools"><button id="sa-no">취소</button><button id="sa-yes">확인하고 실행</button></div></dialog>');
function error(s){q("#sa-error").textContent=s}
function selected(){return [...q("#sa-cuts").selectedOptions].map(o=>Number(o.value))}
function selectionState(){const ids=selected();q('#sa-selection').textContent=ids.length?ids.join(', ')+'번 컷'+(q('#sa-view').checked?' · 현재 그림도 확인':' · 설정만 확인'):'컷을 고르지 않아도 됩니다 · 특정 컷을 볼 때만 고르거나 "3번 컷"처럼 말해 주세요.'}
function setCuts(cuts,chosen=[]){st.cuts=cuts;if(!chosen.length&&cuts.length===1)chosen=[cuts[0].id];q('#sa-cuts').innerHTML=cuts.map(c=>'<option value="'+c.id+'" '+(chosen.includes(c.id)?'selected':'')+'>'+c.id+'번 컷 · '+esc((c.scene||'').slice(0,50))+'</option>').join('');selectionState()}
q('#sa-cuts').onchange=selectionState;
const effort=()=>q('#sa-effort').value||'high';
try{const sv=localStorage.getItem('sa-effort');if(sv&&['off','low','high','xhigh'].includes(sv))q('#sa-effort').value=sv}catch(e){}
q('#sa-effort').onchange=async()=>{const v=effort();try{localStorage.setItem('sa-effort',v)}catch(e){}try{await api('effort',{effort:v})}catch(err){error(err.message)}};
const auto=()=>q('#sa-auto').checked;try{q('#sa-auto').checked=localStorage.getItem('sa-auto')!=='0'}catch(e){}q('#sa-auto').onchange=()=>{try{localStorage.setItem('sa-auto',auto()?'1':'0')}catch(e){}};
const styleRef=()=>q('#sa-styleref').checked;try{q('#sa-styleref').checked=localStorage.getItem('sa-styleref')==='1'}catch(e){}
q('#sa-styleref').onchange=()=>{try{localStorage.setItem('sa-styleref',styleRef()?'1':'0')}catch(e){}if(st.data)render(st.data)};q('#sa-view').onchange=selectionState;
function pending(){q("#sa-pending").innerHTML=st.attachments.map((x,i)=>'<div>'+thumbs([x])+'<button type="button" data-sa-remove="'+i+'" aria-label="첨부 제거">×</button></div>').join("");q("#sa-send").disabled=!!st.uploading||st.sending||st.data?.status==="running"}
function taskCards(d){
 charCards(d);
 if(d.title)q("#sa-title").textContent=d.title+(d.series?" · 연재 「"+d.series.title+"」 "+d.series.episode_no+"화":"")+(st.ep?" · "+st.ep:"");
 const names={queued:"대기 중",running:"생성 중",done:"완료",failed:"실패",paused:"대기 중 · 멈춤",cancelled:"취소됨",submitting:"접수 중"};
 const tasks=d.tasks||[];const html=(st.showHistory?tasks.slice().reverse():tasks.slice(-1)).map(t=>'<article class="sa-task '+esc(t.status)+'"><b>'+esc(names[t.status]||t.status)+' · '+esc(t.label)+'</b><small>'+esc(t.cuts?.length?t.cuts.join(", ")+"번 컷":"작품 전체")+' · '+esc(t.elapsed_s??0)+'초'+(t.stage?' · '+esc(t.stage):'')+'</small>'+(t.error?'<p class="sa-warn">'+esc(t.error)+'</p>':"")+(t.kind==='charsheet'?[]:t.images||[]).map(f=>'<a target="_blank" href="/img?root='+encodeURIComponent(st.root)+'&p='+encodeURIComponent(f)+'&k='+encodeURIComponent(window.NKK)+'"><img class="sa-result" src="/img?root='+encodeURIComponent(st.root)+'&p='+encodeURIComponent(f)+'&k='+encodeURIComponent(window.NKK)+'"></a>').join("")+(t.status==="queued"?'<button data-task="'+t.id+'" data-action="pause">대기 멈춤</button><button data-task="'+t.id+'" data-action="cancel">작업 취소</button>':t.status==="paused"?'<button data-task="'+t.id+'" data-action="resume">다시 대기열에 넣기</button><button data-task="'+t.id+'" data-action="cancel">작업 취소</button>':(t.status==="failed"||t.status==="cancelled")?'<button data-task="'+t.id+'" data-action="retry">다시 시도</button>':"")+(t.status==="done"&&t.kind==="create"?'<p>첫 컷을 확인해 주세요. 다음 컷은 확인 후 진행합니다.</p>':t.status==="done"&&t.kind==="charsheet"?'<p>위 「인물 기준 그림」에서 인물마다 한 장을 고정해 주세요.</p>':"")+'</article>').join("");
 const cards=(d.status==="running"?'<div class="sa-thinking">● '+esc(d.progress||'설정 확인 중')+' · '+Math.max(0,Math.floor(Date.now()/1000-(d.started||Date.now()/1000)))+'초</div>':d.status==="submitting"?'<div class="sa-thinking">● 작업 접수 중</div>':"")+html+(tasks.length>1?'<button id="sa-history">'+(st.showHistory?"이력 접기":"작업 이력 "+tasks.length+"건 보기")+'</button>':"");
 if(q("#sa-work-status").dataset.html!==cards){q("#sa-work-status").innerHTML=cards;q("#sa-work-status").dataset.html=cards}
 const done=tasks.filter(t=>t.status==="done").map(t=>t.id).join('|');
 if(done&&done!==st.finished){st.finished=done;if(typeof loadEp==="function"&&st.ep)loadEp(st.ep,true);if(typeof loadEps==="function")loadEps()}
}

// ---- 인물 기준 그림: 후보 만들기 -> 고정 -> 출연하는 컷마다 참조
function charCards(d){
 const el=q('#sa-chars'),cs=d.characters||[];if(!st.ep||!cs.length){if(el.dataset.html!==''){el.innerHTML='';el.dataset.html=''}return}
 const ver=(d.tasks||[]).filter(t=>t.kind==='charsheet'&&t.status==='done').map(t=>t.id).join('.');
 const busy=(d.tasks||[]).some(t=>['queued','running','submitting','paused'].includes(t.status));
 const img=(ch,f)=>'/img?root='+encodeURIComponent(st.root)+'&p='+encodeURIComponent('episodes/'+st.ep+'/.assistant/charsheet/'+ch.key+'/'+f)+'&w=360&v='+encodeURIComponent(ver)+'&k='+encodeURIComponent(window.NKK);
 const done=cs.filter(c=>c.ref||c.skip).length,needFirst=!(d.context_cuts||[]).some(c=>c.id===1&&c.img);
 const rows=cs.map(c=>{const b=(act,label,extra='')=>'<button data-ch-act="'+act+'" data-key="'+esc(c.key)+'"'+extra+(busy&&(act==='generate')?' disabled':'')+'>'+label+'</button>';
  let body;
  if(c.ref)body='<a href="'+pic({id:c.ref})+'" target="_blank"><img class="sa-ch-ref" src="'+pic({id:c.ref})+'" alt=""></a><span class="sa-ch-ok">고정됨 · 출연 컷마다 참조</span>'+b('unlock','다시 고르기');
  else if(c.skip)body='<span class="sa-ch-skip">글로만 그림 (기준 그림 없음)</span>'+b('unlock','기준 그림 쓰기');
  else body=(c.candidates.length?'<div class="sa-ch-cands">'+c.candidates.map(f=>'<figure><a href="'+img(c,f)+'" target="_blank"><img src="'+img(c,f)+'" alt=""></a>'+b('lock','이걸로 고정',' data-cand="'+esc(f)+'"')+'</figure>').join('')+'</div>':'<span class="sa-ch-skip">기준 그림 없음</span>')+
   '<div class="sa-ch-tools">'+b('generate',c.candidates.length?'후보 다시 만들기':'후보 3장 만들기')+(st.attachments.length?b('lock_attach','첨부 이미지로 고정'):'')+b('skip','글로만 그리기')+'</div>';
  return '<div class="sa-ch"><b>'+esc(c.name_ko)+'</b>'+(c.subject_type==='creature'?' <small>(비인간)</small>':'')+'<div>'+body+'</div></div>'}).join('');
 const first=done===cs.length&&needFirst?'<button class="sa-ch-first" data-ch-act="first_cut"'+(busy?' disabled':'')+'>모든 인물 준비됨 · 1번 컷 생성</button>':'';
 const html='<details class="sa-chars" '+(done<cs.length||needFirst?'open':'')+'><summary>인물 기준 그림 ('+done+'/'+cs.length+' 준비)</summary>'+rows+first+'</details>';
 if(el.dataset.html!==html){const open=el.querySelector('details')?.open;el.innerHTML=html;el.dataset.html=html;if(open!==undefined)el.querySelector('details').open=open}
}
q('#sa-chars').onclick=async e=>{const b=e.target.closest('[data-ch-act]');if(!b)return;e.preventDefault();const act=b.dataset.chAct,body={root:st.root,ep:st.ep,key:b.dataset.key,action:act==='lock_attach'?'lock':act};
 if(act==='lock')body.candidate=b.dataset.cand;if(act==='lock_attach')body.image=st.attachments[0].id;
 if(act==='unlock'&&!confirm('고정을 풀까요? 이미 그린 컷은 바뀌지 않습니다.'))return;
 b.disabled=true;error('');try{await api('studio/charref',body);if(act==='lock_attach'){st.attachments.shift();pending()}await poll(true)}catch(err){error(err.message)}finally{b.disabled=false}};
function outline(p){return (p.synopsis?'<p><b>줄거리</b> '+esc(p.synopsis)+'</p>':'')+(p.outline?.length?'<details><summary>줄거리 '+p.count+'컷 보기</summary><ol'+(p.kind==='extend'?' start="'+(p.have+1)+'"':'')+'>'+p.outline.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ol></details>':'')}
function settingsPreview(p){if(p.kind==='bible')return '<details open><summary>저장할 연재 설정집</summary><pre class="sa-bible">'+esc(p.text)+'</pre><p>그림은 그리지 않고 설정만 저장합니다. 이후 콘티·다음 화를 쓸 때마다 참고합니다.</p></details>';
if(p.kind==='character')return '<details open><summary>고칠 인물 설정</summary>'+p.characters.map(c=>'<p><b>'+esc(c.name)+'</b> · '+(c.subject_type==='creature'?'비인간 체형':c.subject_type==='anthro'?'수인':'사람')+'<br>'+esc(c.appearance)+'<br><small>'+esc(c.anima)+'</small></p>').join('')+'<p>이 인물이 나오는 모든 컷의 설정에 적용합니다. 이미 그린 컷은 바뀌지 않고, 기준 그림 후보를 다시 만듭니다.</p></details>';
if(p.kind==='recast')return '<p>인물 설정은 그대로 두고 기준 그림 후보 3장을 다시 만듭니다. 지금 고정한 그림은 풀리고, 이미 그린 컷은 바뀌지 않습니다.</p>';
if(p.kind==='rewrite')return '<p>이 화의 콘티를 새로 씁니다 · 지금 '+p.have+'컷(그림 '+p.drawn+'컷) → 새 콘티 '+p.count+'컷. 이전 콘티와 그림은 지우지 않고 보관 폴더로 옮깁니다. 인물·기준 그림·그림체는 그대로입니다.</p>'+(p.new_keys.length?'<p><b>새 인물</b> '+esc(p.characters.filter(c=>p.new_keys.includes(c.key)).map(c=>c.name+': '+c.appearance).join(' / '))+' — 기준 그림 후보를 먼저 만듭니다.</p>':'')+outline(p);
if(p.kind==='extend')return '<p>지금 '+p.have+'컷 → '+p.total_cuts+'컷. 기존 컷과 그림은 그대로 두고 콘티 뒤에 붙입니다. 그림은 따로 요청할 때 그립니다.</p>'+outline(p);
if(p.kind==='episode')return '<p>새 작품으로 '+p.episode_no+'화를 만듭니다 · 콘티 '+p.count+'컷 · '+(p.format==='strip'?'세로 웹툰':'페이지 만화')+'</p>'+(p.new_keys.length?'<p><b>새 인물</b> '+esc(p.characters.filter(c=>p.new_keys.includes(c.key)).map(c=>c.name+': '+c.appearance).join(' / '))+' — 기준 그림 후보를 먼저 만듭니다.</p>':'<p>인물은 앞 화 그대로(고정한 기준 그림 포함) · 바로 1번 컷을 그립니다.</p>')+(p.summary?'<p><b>지금 화 요약(다음 화 참고용으로 저장)</b> '+esc(p.summary)+'</p>':'')+outline(p);
if(p.kind==='repair')return '<details open><summary>설정 교정 내용</summary><p>'+esc(p.characters.map(c=>c.name+': '+c.appearance).join(' / '))+'</p><p>'+esc(p.scene.description)+'</p><p>'+esc(p.reference_mode==='style'?(styleRef()?'화풍: 이미지 분석 문장 + 약한 이미지 참조(0.6)':'화풍: 이미지 분석 문장 적용 · 직접 이미지 참조 아님'):p.reference_mode==='character'?'캐릭터 이미지 직접 참조':'기존 참조 설정 유지')+'</p></details>';if(p.kind!=="create")return "";const cut=p.plan?.pages?.[0]?.cuts?.[0];return '<details open><summary>첫 컷 상세 설정</summary><p><b>인물</b> '+esc(p.characters.map(c=>c.name+': '+c.appearance).join(' / '))+'</p><p><b>화풍</b> '+esc(p.style)+'</p>'+(p.style_applied?'<p><small>그림 모델에 실제로 들어가는 문구: '+esc(p.style_applied)+'</small></p>':'')+'<p><b>장면</b> '+esc(cut?.description)+'</p><p><b>형식</b> '+(p.format==='strip'?'세로 웹툰':'페이지 만화')+' · '+esc(cut?.shot)+'</p><p>'+esc(p.reference_mode==='style'?(styleRef()?'화풍: 이미지 분석 문장 + 약한 이미지 참조(0.6) · 생성 시간 약 2배':'화풍: 이미지 분석 문장 적용 · 직접 이미지 참조 아님'):p.reference_mode==='none'?'이미지 참조 없음':'캐릭터 이미지 직접 참조')+'</p><p>인물마다 기준 그림 후보 3장을 먼저 만듭니다. 고정한 뒤 1번 컷을 그립니다.</p></details>'+outline(p)}
function render(d){taskCards(d);const el=q("#sa-messages"),near=el.scrollHeight-el.scrollTop-el.clientHeight<100;
 el.innerHTML=d.messages.map(m=>'<div class="sa-msg '+m.role+'"><small>'+(m.role==="assistant"?"만화 비서":"나")+'</small><div>'+esc(m.text)+'</div><div class="sa-thumbs">'+thumbs(m.attachments)+'</div></div>').join("")+(d.messages.length?"":'<p class="sa-help">원래 작업실의 작품과 기능을 함께 사용하는 비서입니다.<br><br>“30컷 분량으로 1화를 만들어줘”<br>“지금까지 정한 기획을 연재 설정집으로 저장해줘”<br>“20컷 더 이어줘” · “2화 만들어줘”<br>“3번 컷의 동작을 바꿔줘”</p>')+(d.status==="running"?'<p class="sa-help">'+esc(d.progress||'내용과 이미지를 확인하고 있습니다…')+'</p>':"")+(d.error?'<p class="sa-warn">'+esc(d.error)+'</p>':"")+(d.proposal?'<div class="sa-proposal"><b>준비된 작업</b><p>'+esc(d.proposal.reason)+'</p>'+settingsPreview(d.proposal)+'<button id="sa-review-button">이 내용으로 진행</button></div>':"");
 if(near)el.scrollTop=el.scrollHeight;pending();
}
async function poll(force=false){if(!st.open||st.loading)return;st.loading=true;try{
 const root=String(typeof curRoot==="undefined"?"0":curRoot),ep=typeof curEp==="undefined"?"":curEp||"",target=root+"|"+ep;
 if(target!==st.target){st.target=target;st.root=root;st.ep=ep;st.stamp="";q("#sa-cuts").innerHTML="";q("#sa-title").textContent=ep||"작품 미선택 · 이미지 질문 가능";
  if(ep){const r=await fetch("/api/ep?root="+encodeURIComponent(root)+"&ep="+encodeURIComponent(ep),{headers:{"X-NK-K":window.NKK}});const c=await r.json();if(c.error)throw Error(c.error);setCuts(c.cuts||[]);q("#sa-title").textContent=c.title+" · "+ep}
 }
 const d=await api("studio/state?root="+encodeURIComponent(st.root)+"&ep="+encodeURIComponent(st.ep));
 if(d.moved&&typeof loadEp==="function"){if(typeof loadEps==="function")loadEps();await loadEp(d.moved);st.target="";return}
 if(d.reasoning_effort&&document.activeElement!==q('#sa-effort')&&q('#sa-effort').value!==d.reasoning_effort){q('#sa-effort').value=d.reasoning_effort;try{localStorage.setItem('sa-effort',d.reasoning_effort)}catch(e){}}
 const stamp=JSON.stringify(d);
 if(d.context_cuts&&JSON.stringify(d.context_cuts)!==JSON.stringify(st.cuts))setCuts(d.context_cuts,selected());

 if(force||stamp!==st.stamp){st.data=d;st.stamp=stamp;render(d)}else taskCards(d)
 }catch(e){error(e.message)}finally{st.loading=false}}
function toggle(on){st.open=on;q("#studio-assistant").hidden=!on;document.body.classList.toggle("studio-assistant-open",on);if(on)poll(true)}
q("#studio-assistant-toggle").onclick=()=>toggle(!st.open);q("#sa-close").onclick=()=>toggle(false);
async function attach(files){error("");for(const f of files){if(st.attachments.length>=3){error("최대 3장까지 첨부할 수 있습니다.");break}if(f.size>8*1024*1024){error("이미지는 한 장당 8MB 이하로 넣어 주세요.");continue}
 st.uploading++;pending();try{const data=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(",")[1]);r.onerror=reject;r.readAsDataURL(f)});st.attachments.push(await api("studio/upload",{name:f.name,data,root:st.root,ep:st.ep}));}catch(e){error(e.message)}finally{st.uploading--;pending()}}
}
q("#sa-file").onchange=e=>{attach([...e.target.files]);e.target.value=""};
q("#sa-pending").onclick=e=>{const b=e.target.closest("[data-sa-remove]");if(b){st.attachments.splice(Number(b.dataset.saRemove),1);pending()}};
q("#sa-input").onpaste=e=>{const files=[...e.clipboardData.items].filter(x=>x.type.startsWith("image/")).map(x=>x.getAsFile());if(files.length){e.preventDefault();attach(files)}};
q("#studio-assistant").ondragover=e=>{if(e.dataTransfer.types.includes("Files"))e.preventDefault()};
q("#studio-assistant").ondrop=e=>{if(e.dataTransfer.files.length){e.preventDefault();attach([...e.dataTransfer.files])}};
q("#sa-form").onsubmit=async e=>{e.preventDefault();if(st.sending||st.uploading||st.data?.status==="running")return;const text=q("#sa-input").value.trim()||(st.attachments.length?"첨부한 이미지를 확인하고 보이는 내용을 설명해줘.":"");if(!text)return;
 st.sending=true;pending();error("");try{const sent=await api("studio/chat",{root:st.root,ep:st.ep,text,cuts:selected(),view_cuts:q("#sa-view").checked,style_ref:styleRef(),auto:auto(),reasoning_effort:effort(),attachments:st.attachments,focus:(window.UI2&&window.UI2.cut&&window.UI2.cut())||0});st.attachments=[];q("#sa-input").value="";if(sent.ep&&sent.ep!==st.ep)await loadEp(sent.ep);await poll(true);q("#sa-messages").scrollTop=q("#sa-messages").scrollHeight}catch(e){error(e.message)}finally{st.sending=false;pending()}};
q("#sa-input").onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();q("#sa-form").requestSubmit()}};
async function apply(){try{const r=await api("studio/apply",{root:st.root,ep:st.ep,proposal:st.data.proposal.id,style_ref:styleRef()});projAt=0;if(r.ep&&r.ep!==st.ep)await loadEp(r.ep);await poll(true);if(typeof refresh==="function")refresh();if(typeof loadEps==="function")loadEps()}catch(e){error(e.message)}}
q("#sa-messages").onclick=e=>{if(e.target.closest("#sa-review-button"))apply()};
async function newWork(){try{const n=await api("studio/new",{root:typeof curRoot==="undefined"?"0":curRoot});st.attachments=[];q("#sa-input").value="";await loadEp(n.ep);toggle(true);await poll(true);q("#sa-input").focus()}catch(e){error(e.message)}}
q("#sa-new-work").onclick=newWork;
const mainNew=document.createElement('button');mainNew.id='sa-main-new';mainNew.textContent='＋ 새 작품';mainNew.onclick=newWork;
q('#eps')?.before(mainNew);
// ---- 연재 프로젝트: 1화·2화·3화를 한 프로젝트로 묶고, 설정집과 회차를 한 곳에서 관리
let projects=[],projAt=0;
const rootNow=()=>String(typeof curRoot==="undefined"?"0":curRoot);
async function loadProjects(force){if(!force&&Date.now()-projAt<3000)return;projAt=Date.now();try{projects=(await api('studio/projects?root='+encodeURIComponent(rootNow()))).projects||[]}catch(e){}}
function groupEps(){const box=q('#eps');if(!box)return;
 const sig=JSON.stringify(projects)+'|'+[...box.children].map(c=>c.dataset.ep||c.className).join(',');if(box.dataset.grouped===sig)return;
 box.querySelectorAll('.sa-proj,.sa-proj-rest').forEach(x=>x.remove());box.querySelectorAll('.sa-epno').forEach(x=>x.remove());box.querySelectorAll('.sa-in-proj').forEach(x=>x.classList.remove('sa-in-proj'));
 const frag=document.createDocumentFragment();let any=false;
 for(const p of projects){any=true;
  const h=document.createElement('div');h.className='sa-proj';h.innerHTML='<b>📚 '+esc(p.title)+'</b><small>'+p.episodes.length+'화 · '+(p.bible?'설정집 있음':'설정집 없음')+'</small><button data-proj-open="'+esc(p.id)+'">프로젝트 열기</button>';frag.appendChild(h);
  for(const e of p.episodes){const a=box.querySelector('a[data-ep="'+e.ep+'"]');if(!a)continue;a.classList.add('sa-in-proj');const n=document.createElement('span');n.className='sa-epno';n.textContent=e.no+'화';a.insertBefore(n,a.querySelector('b'));frag.appendChild(a)}}
 if(any&&box.querySelector('a[data-ep]:not(.sa-in-proj)')){const r=document.createElement('div');r.className='sa-proj-rest';r.textContent='단독 작품';frag.appendChild(r)}
 box.insertBefore(frag,box.firstChild);
 box.dataset.grouped=JSON.stringify(projects)+'|'+[...box.children].map(c=>c.dataset.ep||c.className).join(',')}
async function regroup(force){await loadProjects(force);groupEps()}
// send: false = 입력 칸에만 채움 / true = 바로 보냄 / 'start' = 대화가 비어 있을 때만 보냄.
// 이어 가던 대화에 같은 첫 요청을 또 보내면 비서가 처음부터 다시 묻기 때문에, 대화가 있으면 그 대화를 그대로 연다.
async function ask(ep,text,send){if(typeof loadEp==="function")await loadEp(ep);toggle(true);
 for(let i=0;i<100&&st.loading;i++)await new Promise(r=>setTimeout(r,50));
 await poll(true);const said=st.data?.messages||[],el=q('#sa-messages');
 if(send==='start'&&said.length){if(!said.some(m=>m.role==='user'&&m.text===text))q('#sa-input').value=text;q('#sa-input').focus();el.scrollTop=el.scrollHeight;return}
 q('#sa-input').value=text;q('#sa-input').focus();if(send&&st.data?.status!=="running")q('#sa-form').requestSubmit()}
const BIBLE_ASK='연재 설정집을 같이 만들자. 장르부터 단계별로 하나씩 물어봐 줘.';
document.body.insertAdjacentHTML('beforeend','<dialog id="sa-project"><div class="sa-tools"><h3 id="sp-title"></h3><span class="sp-head"><button id="sp-rename">이름 바꾸기</button><button id="sp-delete">프로젝트 삭제…</button><button id="sp-close">닫기</button></span></div><div id="sp-body"></div><div id="sp-error" class="sa-warn"></div></dialog>');
let proj=null;
async function openProject(id){try{proj=await api('studio/project?id='+encodeURIComponent(id))}catch(e){error(e.message);return}
 const p=proj,last=p.episodes[p.episodes.length-1];q('#sp-title').textContent='📚 '+p.title;q('#sp-error').textContent='';
 q('#sp-body').innerHTML='<h4>회차</h4><div class="sp-eps">'+(p.episodes.map(e=>'<a href="#" data-sp-ep="'+esc(e.ep)+'"><b>'+e.no+'화</b> '+esc(e.title)+'<small>콘티 '+e.cuts+'컷 · 그림 '+e.drawn+'컷'+(e.summary?' · 요약 있음':'')+'</small></a>').join('')||'<p class="sa-help">아직 화가 없습니다.</p>')+'</div>'+
  (!last?'<button id="sp-start">1화 시작하기 (빈 화를 만들고 비서 열기)</button>':'')+(last?'<button id="sp-next">'+(last.cuts?'＋ '+(last.no+1)+'화 만들기 (비서에게 요청)':last.no+'화 콘티 만들기 (비서에게 요청)')+'</button>':'')+
  '<h4>연재 설정집</h4><p class="sa-help">세계관·인물·큰 줄거리·화별 계획을 적어 두는 곳입니다. 비서가 콘티를 쓰거나 다음 화를 만들 때마다 이 내용을 함께 읽습니다.</p>'+
  '<textarea id="sp-bible" placeholder="아직 설정집이 없습니다. 아래 「비서와 대화로 만들기」를 누르면 비서가 장르·세계관·인물·줄거리·화별 계획을 차례로 물어보고 정리해 저장합니다. 여기에 직접 써도 됩니다.">'+esc(p.bible)+'</textarea>'+
  '<div class="sa-tools"><button id="sp-help">'+(p.bible.trim()?'비서와 대화로 다듬기':'비서와 대화로 만들기')+'</button><button id="sp-save">직접 고친 내용 저장</button></div>'+
  '<h4>그림 설정</h4><label class="sp-opt"><input type="checkbox" id="sp-minor"'+(p.minor_guard?' checked':'')+'> 미성년 인물 노출 차단</label>'+
  '<p class="sa-help">켜면 이 프로젝트의 모든 화에서, 외형에 teenage·child·18세 미만으로 적힌 인물이 나오는 컷의 노출 낱말(nude 등)을 빼고 금지 지시에 넣습니다. 바꾸면 다음에 그리는 컷부터 적용됩니다.</p>';
 if(!q('#sa-project').open)q('#sa-project').showModal()}
q('#sp-close').onclick=()=>q('#sa-project').close();
q('#sa-project').addEventListener('change',async e=>{if(e.target.id!=='sp-minor'||!proj)return;const box=e.target;box.disabled=true;q('#sp-error').textContent='';
 try{const r=await api('studio/project-options',{id:proj.id,minor_guard:box.checked});proj.minor_guard=r.minor_guard;box.checked=r.minor_guard}
 catch(x){box.checked=!box.checked;q('#sp-error').textContent=x.message}finally{box.disabled=false}});
q('#sa-project').onclick=async e=>{const p=proj;if(!p)return;const last=p.episodes[p.episodes.length-1],go=async(ep,text,send)=>{q('#sa-project').close();await ask(ep,text,send)};
 try{const a=e.target.closest('[data-sp-ep]');
  if(a){e.preventDefault();q('#sa-project').close();if(typeof loadEp==="function")await loadEp(a.dataset.spEp)}
  else if(e.target.id==='sp-rename'){const t=(prompt('새 연재 제목',p.title)||'').trim();if(t&&t!==p.title){await api('studio/project-rename',{id:p.id,title:t});await regroup(true);await openProject(p.id)}}
  else if(e.target.id==='sp-delete'){q('#sa-project').close();openDelete({title:'프로젝트 삭제 · '+p.title,scope:'project',scopes:[['project','프로젝트와 설정집만 삭제 · 화는 단독 작품으로 남김'],['all','프로젝트와 모든 화 삭제 · 콘티·그림·대화 포함']],preview:s=>api('studio/project-delete-preview',{id:p.id,scope:s}),run:(s,token)=>api('studio/project-delete',{id:p.id,scope:s,token}),after:async s=>{if(s==='all'&&typeof curEp!=='undefined'&&p.episodes.some(x=>x.ep===curEp)){curEp=null;q('#detail').innerHTML='<section><h2>프로젝트를 삭제했습니다.</h2></section>'}st.target='';if(typeof loadEps==='function')await loadEps();await regroup(true);await poll(true);if(typeof refresh==='function')refresh()}})}
  else if(e.target.id==='sp-save'){await api('studio/project-bible',{id:p.id,text:q('#sp-bible').value});if(typeof toast==='function')toast('설정집을 저장했습니다.');await regroup(true);await openProject(p.id)}
  else if(e.target.id==='sp-start'||(e.target.id==='sp-help'&&!last)){const n=await api('studio/project-start',{id:p.id});if(typeof loadEps==="function")await loadEps();await regroup(true);await go(n.ep,e.target.id==='sp-help'?BIBLE_ASK:'1화 콘티를 만들어줘. 분량은 20컷.',e.target.id==='sp-help'&&'start')}
  else if(e.target.id==='sp-help'&&last)await go(last.ep,p.bible.trim()?'지금 연재 설정집에서 비어 있거나 약한 부분을 짚어 주고, 하나씩 물어보면서 같이 다듬자.':BIBLE_ASK,'start')
  else if(e.target.id==='sp-next'&&last)await go(last.ep,last.cuts?(last.no+1)+'화를 만들어줘. 분량은 20컷.':last.no+'화 콘티를 만들어줘. 분량은 20컷.',false)
 }catch(err){q('#sp-error').textContent=err.message}};
const projNew=document.createElement('button');projNew.id='sa-proj-new';projNew.textContent='＋ 새 연재 프로젝트';
projNew.onclick=async()=>{const title=(prompt('연재 제목을 적어 주세요.')||'').trim();if(!title)return;try{const n=await api('studio/project-new',{title});if(typeof loadEps==="function")await loadEps();await regroup(true);await ask(n.ep,'',false)}catch(e){error(e.message);if(typeof toast==='function')toast(e.message,6000)}};
mainNew.after(projNew);
api('projects').then(data=>{if(!data.projects?.length)return;const legacy=document.createElement('details');legacy.className='sa-legacy';legacy.innerHTML='<summary>이전 도우미의 작품 ('+data.projects.length+')</summary>'+data.projects.map(p=>'<a href="/assistant?project='+encodeURIComponent(p.id)+'" target="_blank">'+esc(p.title)+'</a>').join('');q('#eps')?.after(legacy)}).catch(e=>error(e.message));
q("#sa-work-status").onclick=async e=>{if(e.target.closest("#sa-history")){st.showHistory=!st.showHistory;taskCards(st.data);return}const b=e.target.closest('[data-task]');if(!b)return;b.disabled=true;try{await api('studio/task',{root:st.root,ep:st.ep,task:b.dataset.task,action:b.dataset.action});await poll(true)}catch(e){error(e.message)}finally{b.disabled=false}};
// ---- 삭제: 비서 패널(작품·대화) / 만화 목록(작품 전체) / 컷 카드(그림) 모두 같은 2단계 확인 창을 씀
const WORK_SCOPES=[["chat","비서 대화만 삭제 · 작품 설정과 결과 유지"],["chat_assets","이 대화와 이 대화에서 만든 설정·결과 삭제"],["history","작업 이력·관련 로그 삭제 · 작품 결과 유지"],["work","작품 전체 삭제 · 대화·결과·관련 이력 포함"]];
const CUT_SCOPES=[["image","현재 컷 그림만 삭제 · 후보는 유지"],["cands","후보 그림만 삭제 · 현재 그림 유지"],["all","현재 그림·후보·이전 버전 모두 삭제"]];
let deletion=null,delTarget=null;
function openDelete(t){deletion=null;delTarget=t;q('#sa-confirm h3').textContent=t.title;q('#sa-review').innerHTML='<p>삭제할 범위를 고르세요.</p><select id="sa-delete-scope">'+t.scopes.map(([v,l])=>'<option value="'+v+'"'+(v===t.scope?' selected':'')+'>'+esc(l)+'</option>').join('')+'</select><p class="sa-warn">다음 화면에서 실제로 지워질 파일 목록을 보여드립니다. 아직 아무것도 지우지 않았습니다.</p>';q('#sa-yes').textContent='삭제 대상 확인';q('#sa-yes').classList.remove('sa-danger');q('#sa-confirm').showModal()}
const workDelete=(root,ep,title,scope)=>({title:'삭제 · '+title,scopes:WORK_SCOPES,scope,preview:s=>api('studio/delete-preview',{root,ep,scope:s}),run:(s,token)=>api('studio/delete',{root,ep,scope:s,token}),after:async s=>{
 if(s==='work'&&typeof curEp!=='undefined'&&curEp===ep){curEp=null;q('#detail').innerHTML='<section><h2>작품을 삭제했습니다.</h2></section>'}
 if(st.ep===ep)st.target='';if(typeof loadEps==='function')await loadEps();if(s!=='work'&&typeof curEp!=='undefined'&&curEp===ep&&typeof loadEp==='function')await loadEp(ep,true);await poll(true);if(typeof refresh==='function')refresh()}});
q("#sa-delete").onclick=()=>{if(!st.ep&&!(st.data?.messages||[]).length){error('삭제할 작품이나 대화가 없습니다.');return}openDelete(workDelete(st.root,st.ep,q('#sa-title').textContent,st.ep?'chat':'chat'))};
q('#sa-no').onclick=()=>{deletion=null;q('#sa-confirm').close()};
q('#sa-yes').onclick=async()=>{const b=q('#sa-yes'),t=delTarget;if(!t)return;b.disabled=true;try{
 if(!deletion){const scope=q('#sa-delete-scope').value;deletion=await t.preview(scope);deletion.scope=scope;q('#sa-review').innerHTML='<p>'+esc(deletion.summary)+'</p><p><b>'+deletion.files.length+'개 파일 · '+Math.round(deletion.bytes/1024)+'KB</b></p><details><summary>파일 목록 확인</summary><pre>'+esc(deletion.files.join('\n'))+'</pre></details>'+(deletion.kept?.length?'<p class="sa-warn">다른 곳에서 사용 중이거나 변경되어 보존: '+esc(deletion.kept.join(', '))+'</p>':'')+'<p class="sa-warn">복구할 수 없습니다. 앱이 관리하는 파일만 지웁니다. 별도로 내려받은 파일·운영체제·외부 프로그램 기록은 포함되지 않습니다.</p>';b.textContent='확인한 항목 영구 삭제';b.classList.add('sa-danger')}
 else{const scope=deletion.scope;await t.run(scope,deletion.token);q('#sa-confirm').close();deletion=null;delTarget=null;if(typeof toast==='function')toast('삭제했습니다.');await t.after(scope)}
 }catch(e){error(e.message);if(typeof toast==='function')toast(e.message,6000);deletion=null;q('#sa-confirm').close()}finally{b.disabled=false}};
// 만화 목록: 작품마다 삭제 버튼 (목록은 loadEps 가 다시 그리므로 그릴 때마다 붙임)
const eps=q('#eps');
function decorateEps(){regroup();eps.querySelectorAll('a[data-ep]').forEach(a=>{if(a.querySelector('.sa-ep-del'))return;const x=document.createElement('span');x.className='sa-ep-del';x.setAttribute('role','button');x.tabIndex=0;x.title='이 작품 삭제';x.setAttribute('aria-label','작품 삭제');x.textContent='삭제';a.appendChild(x)})}
if(eps){new MutationObserver(decorateEps).observe(eps,{childList:true});decorateEps();
 const fire=e=>{const o=e.target.closest('[data-proj-open]');if(o){e.preventDefault();e.stopPropagation();if(window.UI2)window.UI2.go('project',o.dataset.projOpen);else openProject(o.dataset.projOpen);return}const x=e.target.closest('.sa-ep-del');if(!x)return;e.preventDefault();e.stopPropagation();const a=x.closest('a[data-ep]'),root=String(typeof curRoot==='undefined'?'0':curRoot);openDelete(workDelete(root,a.dataset.ep,(a.querySelector('b')?.textContent||a.dataset.ep)+' · '+a.dataset.ep,'work'))};
 eps.addEventListener('click',fire,true);eps.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.closest('.sa-ep-del'))fire(e)},true)}
// 컷 카드: '다시 그리기' 줄 끝에 삭제 버튼
const detail=q('#detail');
function decorateCuts(){if(!detail)return;detail.querySelectorAll('button[data-redo]').forEach(r=>{const row=r.parentElement;if(row.querySelector('[data-sa-cutdel]'))return;const x=document.createElement('button');x.className='sa-cut-del';x.dataset.saCutdel=r.dataset.redo;x.title='이 컷의 그림이나 후보 삭제 (콘티·대사는 유지)';x.textContent='삭제…';row.appendChild(x)})}
if(detail){new MutationObserver(decorateCuts).observe(detail,{childList:true,subtree:true});decorateCuts();
 detail.addEventListener('click',e=>{const x=e.target.closest('[data-sa-cutdel]');if(!x)return;e.preventDefault();const root=String(typeof curRoot==='undefined'?'0':curRoot),ep=typeof curEp==='undefined'?'':curEp,cut=Number(x.dataset.saCutdel);if(!ep)return;
  openDelete({title:cut+'번 컷 그림 삭제',scopes:CUT_SCOPES,scope:'image',preview:s=>api('studio/cut-delete-preview',{root,ep,cut,scope:s}),run:(s,token)=>api('studio/cut-delete',{root,ep,cut,scope:s,token}),after:async()=>{if(typeof loadEp==='function')await loadEp(ep,true);if(typeof loadEps==='function')loadEps();await poll(true)}})})}
// ---- 그림 크게 보기: 패널 안의 그림(인물 후보·고정 그림·작업 결과·첨부)은 새 탭 대신 이 화면 위에 띄움
document.body.insertAdjacentHTML('beforeend','<div id="sa-zoom" hidden><button id="sa-zoom-prev" aria-label="이전 그림">‹</button><figure><img alt=""><figcaption></figcaption></figure><button id="sa-zoom-next" aria-label="다음 그림">›</button><button id="sa-zoom-close" aria-label="닫기">×</button></div>');
const zoom={list:[],i:0};
function zoomClose(){q('#sa-zoom').hidden=true;zoom.list=[]}
function zoomShow(){const x=zoom.list[zoom.i];if(!x){zoomClose();return}const z=q('#sa-zoom'),n=zoom.list.length;
 z.querySelector('img').src=x.src;z.querySelector('figcaption').innerHTML=(n>1?'<span>'+(zoom.i+1)+' / '+n+'</span>':'')+(x.cand?'<button id="sa-zoom-lock">이걸로 고정</button>':'')+'<span class="sa-zoom-tip">'+(n>1?'← → 로 넘기기 · ':'')+'Esc 또는 바깥을 누르면 닫힘</span>';
 q('#sa-zoom-prev').hidden=q('#sa-zoom-next').hidden=n<2;z.hidden=false}
function zoomStep(d){const n=zoom.list.length;if(n>1){zoom.i=(zoom.i+d+n)%n;zoomShow()}}
q('#studio-assistant').addEventListener('click',e=>{const a=e.target.closest('a[target="_blank"]');if(!a||!a.querySelector('img'))return;e.preventDefault();e.stopPropagation();
 const box=a.closest('.sa-ch-cands,.sa-task,.sa-thumbs')||a.parentElement,links=[...box.querySelectorAll('a[target="_blank"]')].filter(x=>x.querySelector('img'));
 zoom.list=links.map(x=>{const b=x.closest('figure')?.querySelector('[data-ch-act="lock"]');return {src:x.href.replace(/&w=\d+/,''),key:b?.dataset.key,cand:b?.dataset.cand}});zoom.i=Math.max(0,links.indexOf(a));zoomShow()},true);
q('#sa-zoom').onclick=async e=>{if(e.target.id==='sa-zoom-prev')zoomStep(-1);else if(e.target.id==='sa-zoom-next')zoomStep(1);
 else if(e.target.id==='sa-zoom-lock'){const x=zoom.list[zoom.i];e.target.disabled=true;try{await api('studio/charref',{root:st.root,ep:st.ep,key:x.key,action:'lock',candidate:x.cand});zoomClose();await poll(true)}catch(err){error(err.message);zoomClose()}}
 else if(e.target.tagName!=='IMG'&&!e.target.closest('figcaption'))zoomClose()};
document.addEventListener('keydown',e=>{if(q('#sa-zoom').hidden)return;if(e.key==='Escape')zoomClose();else if(e.key==='ArrowLeft')zoomStep(-1);else if(e.key==='ArrowRight')zoomStep(1)});
window.SA={api,esc,pic,ask,toggle,poll,regroup,openDelete,workDelete,newWork,BIBLE_ASK,projects:()=>projects,newProject:()=>projNew.onclick(),state:()=>st};
setInterval(()=>poll(),2000);
})();
