"use strict";
const $=s=>document.querySelector(s), esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const S={p:null,e:null,selected:new Set(),index:[],stamp:"",busy:false,loading:false,attachments:[],uploading:0};
const attachmentURL=x=>"/api/assistant/image?id="+x.id+"&k="+encodeURIComponent(window.NKK);
const attachmentThumbs=xs=>(xs||[]).map(x=>'<a href="'+attachmentURL(x)+'" target="_blank" rel="noopener"><img class="attachment-thumb" src="'+attachmentURL(x)+'" alt="'+esc(x.name)+'"></a>').join("");
const name=k=>S.p?.characters.find(x=>x.key===k)?.name||k||"해설";
const ep=()=>S.p?.episodes.find(x=>x.id===S.e);
const img=f=>"/img?p="+encodeURIComponent(f)+"&k="+encodeURIComponent(window.NKK);
const btn=(label,action,extra="",cls="")=>'<button class="'+cls+'" data-do="'+action+'" '+extra+">"+label+"</button>";
const flat=p=>(p?.pages||[]).flatMap(x=>x.cuts);
async function api(path,body){const r=await fetch("/api/assistant/"+path,{method:body?"POST":"GET",headers:{"X-NK":"1","X-NK-K":window.NKK,"Content-Type":"application/json"},body:body?JSON.stringify(body):undefined});const d=await r.json();if(!r.ok)throw Error(d.error||"요청에 실패했습니다.");return d}
let toastTimer;
function toast(t){$("#toast").textContent=t;$("#toast").style.display="block";clearTimeout(toastTimer);toastTimer=setTimeout(()=>$("#toast").style.display="none",6500)}
function modal(title,html){$("#modalTitle").textContent=title;$("#modalBody").innerHTML=html;if(!$("#modal").open)$("#modal").showModal()}
function close(){$("#modal").close()}
async function index(){const d=await api("projects");S.index=d.projects;S.existing=d.existing;if(d.reasoning_effort&&$("#assistantEffort")){$("#assistantEffort").value=d.reasoning_effort;try{localStorage.setItem("comic-assistant-effort",d.reasoning_effort)}catch(e){}}renderProjects();return d}
function renderProjects(){$("#projects").innerHTML=S.index.map(p=>'<button class="project '+(S.p?.id===p.id?"active":"")+'" data-project="'+p.id+'"><strong>'+esc(p.title)+'</strong><small>'+(p.format==="strip"?"세로 웹툰":"페이지 만화")+" · "+p.episodes+"화</small></button>").join("")}
async function openProject(id){const p=await api("state?project="+encodeURIComponent(id));S.p=p;S.e=p.episodes.at(-1).id;S.selected.clear();S.stamp=JSON.stringify(p);localStorage.setItem("comic-assistant-project",id);render();renderProjects()}
async function refresh(){if(!S.p||S.loading)return;S.loading=true;const id=S.p.id;try{const p=await api("state?project="+encodeURIComponent(id));if(S.p?.id!==id)return;const stamp=JSON.stringify(p);if(stamp!==S.stamp){S.stamp=stamp;S.p=p;if(!ep())S.e=p.episodes.at(-1).id;S.selected=new Set([...S.selected].filter(i=>i<=ep().cuts.length));render()}}finally{S.loading=false}}
async function action(action,extra={}){if(S.busy)return;S.busy=true;try{const r=await api("action",{project:S.p.id,episode:S.e,action,...extra});if(r.episode)S.e=r.episode;await refresh();await index();return r}finally{S.busy=false}}
function fmtLines(lines){return(lines||[]).map(l=>'<div class="dialogue"><small>'+esc(name(l.who))+(l.kind==="speech"?"":" · "+esc(({narration:"해설",thought:"속마음",sfx:"효과음",shout:"외침",whisper:"속삭임",aside:"곁말"})[l.kind]||l.kind))+'</small>'+esc(l.text)+"</div>").join("")}
function render(){const p=S.p,e=ep();if(!p||!e)return;
 $("#workspace").innerHTML='<div class="pagehead"><div><div class="eyebrow">YOUR COMIC STUDIO</div><h1>'+esc(p.title)+'</h1><div class="meta">'+(p.format==="strip"?"세로 웹툰":"페이지 만화")+" · "+(p.mode==="adapt"?"원문 각색":"아이디어 창작")+" · "+(p.series?"연재 작품":"단편")+'</div></div><div class="actions">'+btn("↶ 되돌리기","undo",p.can_undo?"":"disabled")+btn("작품 설정","settings")+btn("삭제…","deleteData")+'</div></div>'+
 '<div class="episodebar"><select id="episodeSelect" aria-label="화 선택">'+p.episodes.map(x=>'<option value="'+x.id+'" '+(x.id===e.id?"selected":"")+'>'+esc(x.title)+'</option>').join("")+'</select>'+btn("＋ 다음 화","newEpisode")+'</div>'+
 '<div class="steps">'+[["01 콘티",e.approved_current],["02 대표 컷",e.sample_current],["03 전체 그림",e.cuts.length&&e.cuts.every(c=>c.image)],["04 내보내기",e.exports.some(x=>x.current)]].map(([t,v])=>'<div class="step '+(v?"done":"")+'">'+t+(v?" ✓":"")+"</div>").join("")+"</div>"+
 stage(p,e)+(p.characters.length?'<div class="cast">'+p.characters.map(c=>'<div class="character"><strong>'+esc(c.name)+'</strong><p>'+esc(c.appearance)+'</p></div>').join("")+"</div>":"")+
 (e.cuts.length?'<div class="selectionbar"><span>'+ (S.selected.size?S.selected.size+"컷 선택됨":"컷을 선택해 수정 범위를 지정하세요")+'</span><div class="actions">'+btn("선택 해제","clear")+btn("새 그림 후보","redraw",S.selected.size?"":"disabled")+'</div></div><div class="cutgrid">'+e.cuts.map(cutCard).join("")+"</div>":'<div class="empty"><h3>이야기의 첫 장면부터 함께 정해요.</h3><p>'+(!p.characters.length?"비서에게 주인공 외형과 만들고 싶은 이야기를 알려 주세요.":"캐릭터 설정을 바탕으로 비서에게 콘티를 요청하세요.")+'</p><div class="chips">'+btn("비서와 이야기 시작","prompt",'data-prompt="현재 작품 자료를 보고 부족한 중요한 정보만 질문해줘. 충분하다면 다음 설정을 제안해줘."')+btn("원문·설정 추가","settings")+"</div></div>")+
 runList(e)+exportsView(e);
 renderChat();renderTarget();
}
function stage(p,e){let title,text,buttons="";
 const running=e.runs.find(r=>["queued","running","paused"].includes(r.status));
 const ready=e.runs.slice().reverse().find(r=>r.status==="done"&&r.kind!=="export"&&r.cuts.some(i=>e.cuts[i-1]?.candidates.some(x=>x.run===r.id&&x.current&&x.file!==e.cuts[i-1]?.image?.file)));
 if(running){title=running.label+" · "+(statusName[running.status]||running.status);text="아래 작업 기록에서 진행 상황과 로그를 볼 수 있습니다. 완료되면 결과를 비교하고 채택해 주세요."}
 else if(e.approved_current&&ready){title="새 그림 후보를 확인해 주세요";text="아래 컷에서 기존 그림과 비교할 수 있습니다. 마음에 들면 한 장씩 또는 묶음으로 채택하세요.";buttons=btn("생성 결과 검토","reviewRun",'data-run="'+ready.id+'"',"primary")}
 else if(!e.plan){title=p.characters.length?"콘티를 함께 정할 차례예요":"이야기와 주인공을 정해 주세요";text="오른쪽 비서에게 요청하면 검토할 제안 카드가 표시됩니다. 적용 전까지 작품은 바뀌지 않습니다.";buttons=btn(p.characters.length?"콘티 요청하기":"캐릭터 설정 요청","prompt",'data-prompt="'+(p.characters.length?"현재 설정과 원문을 바탕으로 콘티를 제안해줘.":"현재 설정으로 캐릭터를 제안해줘. 외형이 불명확하면 먼저 질문해줘.")+'"',"primary")}
 else if(!e.approved_current){title="콘티를 확인하고 승인해 주세요";text="장면과 대사를 확인하세요. 변경 사항이 있으면 컷을 선택해 비서에게 요청하거나 대사를 직접 고칠 수 있습니다.";buttons=btn("콘티 승인","approve","","primary")}
 else if(!e.sample_current){title="먼저 대표 컷 한 장을 확인해요";text="화풍과 주인공 모습을 확인할 한 컷을 선택하세요. 선택이 없으면 첫 인물 컷을 사용합니다.";buttons=btn("대표 컷 생성","sample","","primary")}
 else if(e.cuts.some(c=>!c.image)){title="대표 컷을 채택했습니다";text="캐릭터·화풍 설정을 공유해 나머지를 생성합니다. 인물의 완전한 동일성은 보장되지 않으므로 결과를 확인하고 채택해 주세요.";buttons=btn("나머지 컷 생성","remaining","","primary")}
 else{title="모든 컷의 그림이 준비됐어요";text="대사를 마지막으로 확인하고 완성본을 내보내세요. 새 그림을 원하면 아래에서 컷을 선택할 수 있습니다.";buttons=btn("완성본 내보내기","export","","primary")}
 return '<div class="callout"><h3>'+title+'</h3><p>'+text+'</p><div class="actions">'+buttons+"</div></div>"
}
function cutCard(c){return '<article class="cut '+(S.selected.has(c.number)?"selected":"")+'"><div class="cuthead"><label><input type="checkbox" data-select="'+c.number+'" '+(S.selected.has(c.number)?"checked":"")+'>컷 '+c.number+'</label><small>'+c.data.who.map(x=>esc(name(x))).join(" · ")+'</small></div><div class="cutimage" data-do="viewImage" data-cut="'+c.number+'">'+(c.image?'<img src="'+img(c.image.file)+'" alt="'+esc(c.data.description)+'" loading="lazy">':"<span>그림 대기 중</span>")+'</div><div class="cutbody"><p>'+esc(c.data.description)+'</p>'+fmtLines(c.data.lines)+'<div class="actions">'+btn("대사 수정","editCut",'data-cut="'+c.number+'"')+(c.candidates.length?btn("후보 비교 "+c.candidates.length,"compare",'data-cut="'+c.number+'"'):"")+"</div></div></article>"}
const statusName={queued:"대기 중",running:"진행 중",done:"완료",failed:"실패",paused:"대기 중단",cancelled:"취소"};
function runList(e){if(!e.runs.length)return "";return '<section class="runs"><h3>작업 기록</h3>'+e.runs.slice().reverse().map(r=>'<div class="run"><div><strong>'+esc(r.label)+'</strong> · '+(statusName[r.status]||r.status)+'<small>'+r.cuts.length+"컷 · "+esc(r.at)+'</small>'+(r.error?'<div class="error">'+esc(r.error)+"</div>":"")+'</div><div class="actions">'+(r.status==="done"&&r.kind!=="export"?btn("묶음 검토","reviewRun",'data-run="'+r.id+'"'):"")+(r.status==="queued"?btn("대기 중단","cancel",'data-run="'+r.id+'"'):"")+(r.status==="paused"?btn("이어서 시작","resume",'data-run="'+r.id+'"')+btn("작업 취소","discard",'data-run="'+r.id+'"'):"")+(r.status==="failed"?btn("다시 시도","retry",'data-run="'+r.id+'"'):"")+btn("작업 로그","log",'data-run="'+r.id+'"')+"</div></div>").join("")+"</section>"}
function exportsView(e){return e.exports.slice().reverse().map(x=>'<section class="downloads"><h3>완성본 '+(x.current?"":"<small>이전 버전</small>")+'</h3><small>'+esc(x.at)+'</small>'+x.files.filter(f=>f.endsWith("page_01.png")||f.endsWith("strip.png")).map(f=>'<a href="'+img(f)+'" target="_blank"><img src="'+img(f)+'" alt="완성본 미리보기"></a>').join("")+x.files.filter(f=>f.endsWith(".pdf")||f.endsWith(".zip")||f.endsWith("strip.png")).map(f=>'<a download="'+esc(f.split("/").at(-1))+'" href="/api/assistant/download?project='+S.p.id+"&episode="+e.id+"&file="+encodeURIComponent(f)+"&k="+encodeURIComponent(window.NKK)+'">↓ '+(f.endsWith(".zip")?"PNG 전체 묶음 ZIP":f.endsWith(".pdf")?"PDF 내려받기":"긴 이미지 PNG")+"</a>").join("")+"</section>").join("")}
function renderChat(){const e=ep(),chat=$("#chat"),near=chat.scrollHeight-chat.scrollTop-chat.clientHeight<90;
 $("#chatContext").textContent=e.title+" · "+(S.selected.size?S.selected.size+"컷 선택":"이번 화 전체");
 chat.innerHTML=(e.messages.length?e.messages.map(m=>'<div class="message '+m.role+'">'+(m.role==="assistant"?'<span class="role">✦ 만화 비서</span>':"")+esc(m.text)+attachmentThumbs(m.attachments)+(m.cuts?.length?'<small> · 대상 '+m.cuts.join(", ")+"컷</small>":"")+"</div>").join(""):'<div class="assistantWelcome"><h3>이 작품에서 무엇을<br>함께 만들어 볼까요?</h3><p>원하는 이야기를 자유롭게 말해 주세요.<br>원문과 작품 설정은 이미 알고 있습니다.</p></div>')+(e.chat_status==="running"?'<div class="pending">✦ 내용을 읽고 제안을 준비하고 있어요…</div>':"")+(e.chat_error?'<div class="error">'+esc(e.chat_error)+'</div>':"")+(e.proposal?'<div class="proposal"><h3>'+esc(e.proposal.title)+'</h3><p>'+proposalSummary(e.proposal)+'</p>'+btn("내용 검토하기 →","reviewProposal","","primary")+"</div>":"");
 $("#send").disabled=e.chat_status==="running";$("#chatStatus").textContent=e.chat_status==="running"?"답변 준비 중 · 다른 작업은 계속할 수 있어요":"검토 후 적용 · 자동으로 덮어쓰지 않아요";
 if(near)chat.scrollTop=chat.scrollHeight;
}
function renderTarget(){$("#target").innerHTML=S.selected.size?'<span>선택 컷 '+[...S.selected].sort((a,b)=>a-b).join(", ")+'</span>'+btn("해제","clear"):""}
function proposalSummary(q){return({profile:"화풍·세계관 설정 변경",characters:"캐릭터 목록 전체를 검토하고 저장합니다.",plan:"새 콘티 "+flat(q.plan).length+"컷 · 기존 콘티가 있다면 교체됩니다.",cuts:"대상 "+(q.cuts||[]).join(", ")+"번 컷만 변경합니다.",redraw:"대상 "+(q.cuts||[]).join(", ")+"번 컷의 전체 그림을 새 후보로 생성합니다.",export:"현재 채택한 그림과 대사로 완성본을 만듭니다."})[q.kind]||""}
function planPreview(plan,ids){let n=0;return (plan.pages||[]).map((pg,i)=>'<h3>'+(S.p.format==="page"?"페이지 ":"장면 묶음 ")+(i+1)+" · "+esc(pg.note)+'</h3>'+pg.cuts.map(c=>{n++;if(ids&&!ids.includes(n))return "";const old=ep().cuts[n-1]?.data;return '<div class="reviewcut"><h3>컷 '+n+'</h3>'+(ids&&old?'<small>현재</small><p>'+esc(old.description)+'</p>'+fmtLines(old.lines)+'<small>변경 후</small>':"")+'<p>'+esc(c.description)+'</p>'+fmtLines(c.lines)+'</div>'}).join("")).join("")}
function reviewProposal(){const q=ep().proposal;if(!q)return;let h='<p class="reviewmeta">'+proposalSummary(q)+'</p>';
 if(q.kind==="profile")h+=Object.entries(q.changes).map(([k,v])=>'<div class="reviewcut"><h3>'+(k==="style"?"화풍":"세계관 메모")+'</h3><small>현재</small><p>'+esc(S.p[k]||"미설정")+'</p><small>제안</small><p>'+esc(v)+'</p></div>').join("");
 if(q.kind==="characters")h+='<p class="hint">아래 목록 전체로 저장합니다. 기존 인물이 모두 포함됐는지 확인하세요.</p>'+q.characters.map(c=>'<div class="reviewcut"><h3>'+esc(c.name)+'</h3><p>'+esc(c.appearance)+'</p><p>'+esc(c.personality)+'</p></div>').join("");
 if(q.kind==="plan"||q.kind==="cuts")h+=planPreview(q.plan,q.kind==="cuts"?q.cuts:null);
 if(q.kind==="redraw")h+='<p>'+esc(q.reason)+'</p><p class="hint">얼굴·손만 보존하며 편집하는 기능은 아닙니다. 기존 그림은 채택 전까지 유지됩니다.</p>';
 h+='<div class="modalfoot">'+btn("닫고 더 이야기하기","close")+btn(q.kind==="redraw"||q.kind==="export"?"이 내용으로 실행":"이 제안 적용","applyProposal",'data-proposal="'+q.id+'"',"primary")+"</div>";
 modal(q.title,h)
}
function field(label,key,value="",type="input",extra=""){return '<label class="field '+extra+'">'+label+(type==="textarea"?'<textarea name="'+key+'" rows="'+(key==="source"?8:3)+'">'+esc(value)+'</textarea>':'<input name="'+key+'" value="'+esc(value)+'" maxlength="'+(key==="style"?1000:120)+'">')+"</label>"}
function selectField(label,key,options,value){return '<label class="field">'+label+'<select name="'+key+'">'+options.map(([v,t])=>'<option value="'+v+'" '+(String(value)===v?"selected":"")+'>'+t+"</option>").join("")+"</select></label>"}
function projectForm(isNew){const p=isNew?{}:S.p,e=isNew?{}:ep();modal(isNew?"새 작품 시작하기":"작품과 원문 설정",'<form id="projectForm" data-new="'+isNew+'"><div class="formgrid">'+field("작품 제목","title",p.title||"","input","full")+(!isNew?field("이번 화 제목","episode_title",e.title,"input","full"):"")+selectField("만화 형식","format",[["page","페이지 만화"],["strip","세로 웹툰"]],p.format||"page")+selectField("시작 방식","mode",[["idea","아이디어 창작"],["adapt","원문 각색"]],p.mode||"idea")+selectField("작품 구성","series",[["true","연재 · 캐릭터와 설정 이어 쓰기"],["false","단편"]],p.series??true)+field("화풍 (비워 두면 비서가 질문해요)","style",p.style||"")+field("원문 또는 이야기 메모","source",e.source||"","textarea","full")+'<div class="full"><input class="sourcefile" id="sourceFile" type="file" accept=".txt,.md,text/plain" aria-label="원문 텍스트 파일"><span class="hint">텍스트 파일을 불러오거나 붙여 넣으세요. 한 화 최대 24,000자. 원문 각색은 사건·설정·대사를 유지하는 방향으로 제안합니다.</span></div>'+(!isNew?field("세계관·연속성 메모","lore",p.lore,"textarea","full"):"")+'</div><div class="modalfoot"><button type="button" data-do="close">취소</button><button class="primary" type="submit">'+(isNew?"작품 만들기":"설정 저장")+"</button></div></form>")}
function editCut(id){const c=ep().cuts[id-1];modal("컷 "+id+" · 대사 편집",'<form id="cutForm" data-cut="'+id+'">'+field("콘티 설명 메모 (그림 지시 변경은 비서에게 요청)","description",c.data.description,"textarea")+'<p class="hint">대사 수정은 그림을 다시 생성하지 않습니다. 원문은 별도로 보존합니다.</p><div class="lineseditor" id="linesEditor">'+c.data.lines.map(lineEditor).join("")+'</div>'+btn("＋ 대사 추가","addLine")+'<div class="modalfoot">'+btn("취소","close")+'<button class="primary" type="submit">글 수정 저장</button></div></form>')}
function lineEditor(l={kind:"speech",who:S.p.characters[0]?.key,text:""}){return '<div class="lineeditor"><div class="row"><select class="speaker" aria-label="화자"><option value="">해설/화자 없음</option>'+S.p.characters.map(c=>'<option value="'+c.key+'" '+(l.who===c.key?"selected":"")+'>'+esc(c.name)+'</option>').join("")+'</select><select class="kind" aria-label="말풍선 종류">'+Object.entries({speech:"대사",narration:"해설",thought:"속마음",sfx:"효과음",shout:"외침",whisper:"속삭임",aside:"곁말"}).map(([k,t])=>'<option value="'+k+'" '+(l.kind===k?"selected":"")+'>'+t+"</option>").join("")+'</select>'+btn("×","removeLine",'aria-label="대사 삭제"')+'</div><textarea class="lineText" rows="2" maxlength="2000" aria-label="대사 내용">'+esc(l.text)+"</textarea></div>"}
function compare(id,run){const c=ep().cuts[id-1],can=(run?c.candidates.find(x=>x.run===run):c.candidates.at(-1));if(!can)return toast("아직 생성된 후보가 없습니다.");
 const idx=c.candidates.indexOf(can);
 modal("컷 "+id+" · 후보 비교",'<div class="compare"><div><h3>현재 채택한 그림</h3>'+(c.image?'<img src="'+img(c.image.file)+'" alt="현재 그림">':'<p class="muted">아직 채택한 그림이 없습니다.</p>')+'</div><div><h3>새 후보 '+(idx+1)+" / "+c.candidates.length+'</h3><img src="'+img(can.file)+'" alt="새 후보"></div></div><p class="hint">'+(can.current?"채택하면 이 컷만 변경됩니다. 기존 그림은 후보와 되돌리기 기록에 남습니다.":"현재 콘티와 다른 과거 후보입니다. 다시 생성하거나 콘티를 되돌려 주세요.")+'</p><div class="modalfoot">'+(idx>0?btn("이전 후보","compare",'data-cut="'+id+'" data-run="'+c.candidates[idx-1].run+'"'):"")+(idx<c.candidates.length-1?btn("다음 후보","compare",'data-cut="'+id+'" data-run="'+c.candidates[idx+1].run+'"'):"")+btn("이 그림 채택","adopt",'data-cut="'+id+'" data-run="'+can.run+'" '+(can.current?"":"disabled"),"primary")+"</div>")
}
function confirmJob(kind,run){const e=ep(),ids=kind==="remaining"?e.cuts.filter(c=>!c.image).map(c=>c.number):kind==="export"?e.cuts.map(c=>c.number):[...S.selected];if(kind==="sample"&&!ids.length)ids.push(e.cuts.find(c=>c.data.who.length)?.number||1);
 const titles={sample:"대표 컷 생성",remaining:"나머지 컷 생성",redraw:"선택 컷의 새 후보",export:"완성본 내보내기",retry:"작업 다시 시도"};
 if(kind==="redraw"&&!ids.length)return toast("먼저 수정할 컷을 선택해 주세요.");
 modal(titles[kind],'<p>'+ (kind==="retry"?"실패한 작업을 새로 요청합니다.":"대상: "+ids.join(", ")+"번 컷 ("+ids.length+"컷)")+'</p><p class="reviewmeta">'+(kind==="export"?"현재 채택한 그림과 대사를 페이지/세로 형식으로 조립합니다. PNG 묶음과 PDF를 저장합니다.":"현재 콘티로 그림을 생성합니다. 결과를 확인하고 채택하기 전까지 기존 그림은 유지됩니다.")+'</p><div class="modalfoot">'+btn("취소","close")+btn("시작하기","startJob",'data-kind="'+kind+'" data-run="'+(run||"")+'" data-cuts="'+ids.join(",")+'"',"primary")+"</div>")
}
async function send(text){if(S.uploading)return toast("이미지 첨부가 끝난 뒤 보내 주세요.");if(!S.p)return toast("먼저 작품을 만들어 주세요.");if(ep().chat_status==="running")return;const t=(text??$("#chatInput").value).trim()||(S.attachments.length?"첨부한 이미지를 확인하고 보이는 내용을 설명해줘.":"");if(!t)return;const effort=$("#assistantEffort")?.value||"high";await api("chat",{project:S.p.id,episode:S.e,text:t,cuts:[...S.selected],attachments:S.attachments,view_cuts:$("#includeCutImages").checked,reasoning_effort:effort});S.attachments=[];renderAttachments();$("#chatInput").value="";await refresh();$("#chat").scrollTop=$("#chat").scrollHeight}
document.addEventListener("click",async ev=>{const el=ev.target.closest("button,[data-do]");if(!el)return;try{
 if(el.dataset.project){await openProject(el.dataset.project);return}
 const a=el.dataset.do;if(!a)return;ev.preventDefault();const id=Number(el.dataset.cut);
 if(a==="close")return close();
 if(a==="importLegacy"){modal("기존 작품 가져오기",'<p class="reviewmeta">원본을 유지하고 사본을 만듭니다. 인물·장면·대사·기본 그림을 가져오며, 세부 배치와 특수 효과는 새 콘티에서 다시 조립합니다. plan.yaml이 필요하고 LoRA 작품은 기존 작업실에서 이용해 주세요.</p>'+S.existing.map(x=>'<div class="run"><strong>'+esc(x.title)+'</strong>'+btn("사본 가져오기","importOne",'data-ep="'+esc(x.ep)+'"')+"</div>").join(""));return}
 if(a==="importOne"){el.disabled=true;const p=await api("import",{ep:el.dataset.ep});await index();await openProject(p.id);close();return}
 if(a==="settings")return projectForm(false);
 if(a==="clear"){S.selected.clear();render();return}
 if(a==="prompt"){$("#chatInput").value=el.dataset.prompt;$("#chatInput").focus();return}
 if(a==="reviewProposal")return reviewProposal();
 if(a==="applyProposal"){await action("apply",{proposal:el.dataset.proposal});close();toast("제안을 적용했습니다.");return}
 if(a==="approve"){await action("approve");toast("현재 콘티를 승인했습니다.");return}
 if(a==="undo"){await action("undo");toast("이전 상태로 되돌렸습니다.");return}
 if(a==="newEpisode"){modal("다음 화 시작하기",'<p class="reviewmeta">캐릭터·화풍·세계관을 이어서 사용합니다. 원문과 대화는 화마다 따로 저장합니다.</p><form id="newEpisodeForm">'+field("화 제목","title",(S.p.episodes.length+1)+"화")+'<div class="modalfoot"><button class="primary" type="submit">새 화 만들기</button></div></form>');return}
 if(["sample","remaining","redraw","export","retry"].includes(a))return confirmJob(a,el.dataset.run);
 if(a==="startJob"){el.disabled=true;await action(el.dataset.kind,{run:el.dataset.run,cuts:el.dataset.cuts?el.dataset.cuts.split(",").map(Number):[],request:crypto.randomUUID()});close();toast("작업을 대기열에 추가했습니다.");return}
 if(a==="editCut")return editCut(id);
 if(a==="addLine"){$("#linesEditor").insertAdjacentHTML("beforeend",lineEditor());return}
 if(a==="removeLine"){el.closest(".lineeditor").remove();return}
 if(a==="compare")return compare(id,el.dataset.run);
 if(a==="viewImage"){const c=ep().cuts[id-1];if(c.image)modal("컷 "+id,'<img class="largeimage" src="'+img(c.image.file)+'" alt="'+esc(c.data.description)+'">');return}
 if(a==="adopt"){await action("adopt",{cut:id,run:el.dataset.run});close();toast("그림을 채택했습니다.");return}
 if(a==="reviewRun"){const r=ep().runs.find(x=>x.id===el.dataset.run);modal("생성 결과 묶음 검토",'<p class="hint">각 그림을 눌러 기존 그림과 비교할 수 있습니다.</p><div class="cutgrid">'+r.cuts.map(cid=>{const c=ep().cuts[cid-1],x=c?.candidates.find(v=>v.run===r.id);return x?'<div><h3>컷 '+cid+'</h3><div class="cutimage" data-do="compare" data-cut="'+cid+'" data-run="'+r.id+'"><img src="'+img(x.file)+'" alt="컷 '+cid+' 후보"></div></div>':""}).join("")+'</div><div class="modalfoot">'+btn("이 묶음 모두 채택","adoptAll",'data-run="'+r.id+'"',"primary")+"</div>");return}
 if(a==="adoptAll"){await action("adopt_all",{run:el.dataset.run});close();toast("그림 묶음을 채택했습니다.");return}
 if(["cancel","resume","discard"].includes(a)){await action(a,{run:el.dataset.run});return}
 if(a==="log"){const r=ep().runs.find(x=>x.id===el.dataset.run);const res=await fetch("/api/log?id="+encodeURIComponent(r.job.replace(/\.json$/,"")),{headers:{"X-NK-K":window.NKK}}),d=await res.json();modal("작업 로그",'<pre style="white-space:pre-wrap;overflow-wrap:anywhere;font-size:11px">'+esc(Array.isArray(d.lines)?d.lines.join("\n"):d.lines||"아직 기록이 없습니다.")+"</pre>");return}
 }catch(err){toast(err.message);el.disabled=false}});
document.addEventListener("change",async ev=>{try{
 if(ev.target.dataset.select){const n=Number(ev.target.dataset.select);ev.target.checked?S.selected.add(n):S.selected.delete(n);render();return}
 if(ev.target.id==="episodeSelect"){S.e=ev.target.value;S.selected.clear();render();return}
 if(ev.target.id==="assistantEffort"){const v=ev.target.value||"high";try{localStorage.setItem("comic-assistant-effort",v)}catch(e){}await api("effort",{effort:v});return}
 if(ev.target.id==="sourceFile"){const f=ev.target.files[0];if(!f)return;if(f.size>150000)throw Error("원문은 화 단위로 나눠 주세요.");const t=await f.text();if(t.length>24000)throw Error("한 화 원문은 24,000자 이내로 넣어 주세요.");$("#projectForm [name=source]").value=t}
 }catch(err){toast(err.message)}});
document.addEventListener("submit",async ev=>{ev.preventDefault();const f=ev.target,submit=f.querySelector('[type=submit]');if(submit?.disabled)return;if(submit)submit.disabled=true;try{
 if(f.id==="chatForm")await send();
 if(f.id==="projectForm"){const b=Object.fromEntries(new FormData(f));b.series=b.series==="true";if(f.dataset.new==="true"){const p=await api("create",b);await index();await openProject(p.id)}else await action("settings",b);close()}
 if(f.id==="newEpisodeForm"){await action("new_episode",Object.fromEntries(new FormData(f)));S.selected.clear();close();render()}
 if(f.id==="cutForm"){const lines=[...f.querySelectorAll(".lineeditor")].map(r=>({who:r.querySelector(".speaker").value,kind:r.querySelector(".kind").value,text:r.querySelector(".lineText").value}));await action("edit_cut",{cut:Number(f.dataset.cut),description:f.querySelector("[name=description]").value,lines});close();toast("대사를 저장했습니다. 그림은 유지됩니다.")}
 }catch(err){toast(err.message)}finally{if(submit)submit.disabled=f.id==="chatForm"&&ep()?.chat_status==="running"}});
$("#chatInput").addEventListener("keydown",ev=>{if(ev.key==="Enter"&&!ev.shiftKey&&!ev.isComposing){ev.preventDefault();$("#chatForm").requestSubmit()}});
$("#newProject").onclick=$("#welcomeNew").onclick=()=>projectForm(true);$("#closeModal").onclick=close;
(async()=>{try{const d=await index();const saved=new URLSearchParams(location.search).get("project")||localStorage.getItem("comic-assistant-project");if(d.projects.some(p=>p.id===saved))await openProject(saved);else if(d.projects.length)await openProject(d.projects[0].id);if(d.existing.length){const a=document.createElement("a");a.href="/classic";a.target="_blank";a.textContent="기존 작업 "+d.existing.length+"개 열기 ↗";a.style="font-size:11px;display:block;padding:15px 8px";$(".librarybottom").prepend(a);const b=document.createElement("button");b.textContent="기존 작품 가져오기";b.dataset.do="importLegacy";b.style="font-size:11px";$(".librarybottom").prepend(b)}}catch(err){toast(err.message)}})();
setInterval(()=>refresh().catch(e=>toast(e.message)),3000);


function renderAttachments(){$("#attachmentsPreview").innerHTML=S.attachments.map((x,i)=>'<div>'+attachmentThumbs([x])+'<button type="button" data-remove-attachment="'+i+'" aria-label="첨부 이미지 제거">×</button></div>').join("")}
async function attachImages(files){for(const f of files){if(S.attachments.length>=3){toast("이미지는 최대 3장까지 첨부할 수 있습니다.");break}if(f.size>8*1024*1024){toast("이미지는 한 장당 8MB 이하로 넣어 주세요.");continue}S.uploading++;try{const data=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(",")[1]);r.onerror=reject;r.readAsDataURL(f)});S.attachments.push(await api("upload",{name:f.name,data}));renderAttachments()}catch(e){toast(e.message)}finally{S.uploading--}}}
$("#assistantImageFile").onchange=e=>{attachImages([...e.target.files]);e.target.value=""};
$("#attachmentsPreview").onclick=e=>{const b=e.target.closest("[data-remove-attachment]");if(b){S.attachments.splice(Number(b.dataset.removeAttachment),1);renderAttachments()}};
$("#chatInput").onpaste=e=>{const files=[...e.clipboardData.items].filter(x=>x.type.startsWith("image/")).map(x=>x.getAsFile());if(files.length){e.preventDefault();attachImages(files)}};
$(".assistant").ondragover=e=>{if(e.dataTransfer.types.includes("Files"))e.preventDefault()};
$(".assistant").ondrop=e=>{if(e.dataTransfer.files.length){e.preventDefault();attachImages([...e.dataTransfer.files])}};

let deleteSelection=null;
document.addEventListener('click',async ev=>{
 const button=ev.target.closest('[data-do]');if(!button)return;
 if(button.dataset.do==='deleteData'){deleteSelection=null;modal('삭제 범위 선택','<select id="legacyDeleteScope"><option value="chat">비서 대화만 삭제 · 설정과 결과 유지</option><option value="chat_assets">대화와 이 대화의 설정·결과 삭제</option><option value="history">작업 이력·관련 로그 삭제</option><option value="work">작품 전체 삭제</option></select><div class="modalfoot">'+btn('취소','close')+btn('삭제 대상 확인','previewDelete')+'</div>')}
 if(button.dataset.do==='previewDelete'){try{const scope=$('#legacyDeleteScope').value;const v=await api('delete-preview',{project:S.p.id,scope});deleteSelection={scope,token:v.token,project:S.p.id};modal('영구 삭제 확인','<p>'+esc(v.summary)+'</p><p>'+v.files.length+'개 파일</p><details><summary>실제 파일 목록</summary><pre>'+esc(v.files.join('\n'))+'</pre></details><p>'+esc(v.kept.join('\n'))+'</p><p>복구할 수 없습니다. 별도 다운로드와 운영체제·외부 프로그램 기록은 포함되지 않습니다.</p><div class="modalfoot">'+btn('취소','close')+btn('확인한 항목 영구 삭제','confirmDelete')+'</div>')}catch(e){toast(e.message)}}
 if(button.dataset.do==='confirmDelete'&&deleteSelection){try{await api('delete',deleteSelection);close();if(deleteSelection.scope==='work'){localStorage.removeItem('comic-assistant-project');S.p=null;S.e=null;$('#workspace').innerHTML='<div class="empty">작품을 삭제했습니다.</div>';$('#chat').innerHTML=''}else await refresh();await index();deleteSelection=null}catch(e){toast(e.message)}}
});
