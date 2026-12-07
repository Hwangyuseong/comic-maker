// 화면 틀(2026-11-17 시안 적용): 머리줄 + 왼쪽 길잡이 + 본문 + 오른쪽 도구 칸(비서 / 연재 도우미).
// 원래 작업실의 요소와 기능은 지우지 않고 자리만 옮겨 보여 준다. 시안: local_setup/ui-mockup.html
(()=>{"use strict";
if(window.CV||!window.SA)return;
const SA=window.SA,esc=SA.esc,q=s=>document.querySelector(s),qa=s=>[...document.querySelectorAll(s)];
const main=q("main"),left=main&&main.firstElementChild,detail=q("#detail"),header=q("header");
if(!main||!left||!detail||!header)return;
const U={view:"home",proj:null,tab:"eps",data:null,eps:[],sel:{},dirty:false,edit:false};
const ls={get:k=>{try{return localStorage.getItem(k)}catch(e){return null}},set:(k,v)=>{try{localStorage.setItem(k,v)}catch(e){}}};
const say=(m,t)=>{if(typeof toast==="function")toast(m,t||4000)};
const root=()=>String(typeof curRoot==="undefined"?"0":curRoot),cur=()=>typeof curEp==="undefined"?null:curEp;
const pic=(p,w)=>img(p,w||400);
function put(el,html){if(el&&el.dataset.html!==html){el.innerHTML=html;el.dataset.html=html;return true}return false}

// ---------- 밝게 / 어둡게
function theme(t){document.documentElement.dataset.theme=t;ls.set("ui-theme",t);qa("#ui-theme button").forEach(b=>b.classList.toggle("on",b.dataset.theme===t))}

// ---------- 틀 만들기 (요소를 옮기기만 하므로 원래 버튼·입력은 그대로 동작)
document.body.classList.add("ui2");
const secs=[...left.querySelectorAll(":scope>section")];
main.insertAdjacentHTML("afterbegin",'<div id="ui-home"></div><div id="ui-project"></div><details id="ui-more"><summary>폴더 바꾸기 · 원래 목록 · 글콘티 붙여 넣기로 만들기</summary><div id="ui-more-body"></div></details>');
document.body.insertAdjacentHTML("beforeend",'<aside id="ui-side"><div id="ui-side-top"></div><button class="ui-nav" data-go="home"><span class="ic">⌂</span>홈</button><h4>연재 프로젝트</h4><div id="ui-side-projects"></div><h4>단독 작품</h4><div id="ui-side-works"></div><div id="ui-side-new"></div><div class="ui-queue" id="ui-queue"></div></aside>'+
 '<aside id="ui-jobs" hidden><div class="ui-drawer-head"><strong>작업 줄</strong><button id="ui-jobs-close" aria-label="작업 줄 닫기">×</button></div><div id="ui-jobs-body"></div></aside>');
if(secs[0])q("#ui-jobs-body").appendChild(secs[0]);
secs.slice(1).forEach(s=>q("#ui-more-body").appendChild(s));
const bProj=q("#sa-proj-new"),bWork=q("#sa-main-new");
if(bProj)q("#ui-side-top").appendChild(bProj);           // 새 연재 프로젝트는 늘 맨 위
if(bWork)q("#ui-side-new").appendChild(bWork);
left.hidden=true;
const jobs=on=>{q("#ui-jobs").hidden=!on};q("#ui-jobs-close").onclick=()=>jobs(false);
// 머리줄
const h1=header.querySelector("h1");
if(h1){h1.insertAdjacentHTML("afterend",'<nav id="ui-crumb" aria-label="현재 위치"></nav>');h1.setAttribute("role","link");h1.tabIndex=0;h1.title="홈으로";h1.onclick=()=>go("home");h1.onkeydown=e=>{if(e.key==="Enter")go("home")}}
header.insertAdjacentHTML("beforeend",'<div class="ui-seg" id="ui-theme"><button data-theme="light">밝게</button><button data-theme="dark">어둡게</button></div><button id="ui-dock">도구 칸</button>');
q("#ui-theme").onclick=e=>{const b=e.target.closest("[data-theme]");if(b)theme(b.dataset.theme)};
theme(ls.get("ui-theme")||(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"));

// ---------- 오른쪽 도구 칸: 비서와 연재 도우미를 한 자리에서 전환
const sa=q("#studio-assistant"),sh=q("#series-helper"),tSa=q("#studio-assistant-toggle"),tSh=q("#series-helper-toggle");
const SEG='<div class="ui-seg ui-dockseg"><button data-dock="sa">✦ 비서</button><button data-dock="sh">연재 도우미</button></div>';
[[sa,".sa-head","sa"],[sh,".sh-head","sh"]].forEach(([el,head,me])=>{const h=el&&el.querySelector(head);if(!h)return;h.insertAdjacentHTML("afterbegin",SEG);h.querySelector('[data-dock="'+me+'"]').classList.add("on");
 h.querySelector(".ui-dockseg").onclick=e=>{const b=e.target.closest("[data-dock]");if(b&&b.dataset.dock!==me)(b.dataset.dock==="sa"?tSa:tSh)?.click()}});
const dockOpen=()=>(sa&&!sa.hidden)||(sh&&!sh.hidden);
q("#ui-dock").onclick=()=>{if(dockOpen()){if(sa&&!sa.hidden)q("#sa-close")?.click();if(sh&&!sh.hidden)q("#sh-close")?.click();ls.set("ui-dock","0")}else{tSa?.click();ls.set("ui-dock","1")}};
if(ls.get("ui-dock")!=="0"&&innerWidth>=1280&&!dockOpen())tSa?.click();
// 비서: 볼 컷을 번호 칩으로 고름 (원래 선택 상자는 그대로 두고 값만 바꿈)
const sel=q("#sa-cuts");
if(sel){sel.insertAdjacentHTML("afterend",'<div id="ui-chips" role="group" aria-label="볼 컷"></div>');
 const chips=()=>put(q("#ui-chips"),[...sel.options].map(o=>'<button type="button" class="'+(o.selected?"on":"")+'" data-v="'+esc(o.value)+'" title="'+esc(o.textContent)+'">'+esc(o.value)+'</button>').join("")||'<span class="ui-mute">아직 컷이 없습니다</span>');
 q("#ui-chips").onclick=e=>{const b=e.target.closest("[data-v]");if(!b)return;const o=[...sel.options].find(x=>x.value===b.dataset.v);if(!o)return;if(!e.ctrlKey&&!e.shiftKey&&!o.selected)[...sel.options].forEach(x=>x.selected=false);o.selected=!o.selected;sel.dispatchEvent(new Event("change"));q("#ui-chips").dataset.html="";chips()};
 new MutationObserver(()=>{q("#ui-chips").dataset.html="";chips()}).observe(sel,{childList:true});chips()}
// 비서: 지금 상황에 맞는 빠른 요청 (누르면 입력 칸에 채움)
const form=q("#sa-form");if(form){form.insertAdjacentHTML("beforebegin",'<div id="ui-quick"></div>');
 q("#ui-quick").onclick=e=>{const b=e.target.closest("button");if(!b)return;const i=q("#sa-input");i.value=b.textContent;i.focus()}}
function quick(){const el=q("#ui-quick");if(!el||!sa||sa.hidden)return;const st=SA.state(),d=st.data,cs=(d&&d.context_cuts)||[];let xs;
 if(!st.ep)xs=["연재 설정집을 같이 만들자","새 작품을 만들고 싶어"];
 else if(!cs.length)xs=d&&d.series&&!d.series.bible?[SA.BIBLE_ASK,"20컷 분량으로 1화를 만들어줘"]:["20컷 분량으로 1화를 만들어줘","설정집을 같이 다듬자"];
 else{const todo=cs.filter(c=>!c.img).length,one=[...(sel?sel.selectedOptions:[])].map(o=>o.value)[0];
  xs=(todo&&todo<cs.length?["나머지 컷 그려 줘"]:[]).concat(one?[one+"번 컷 표정을 바꿔줘"]:[],["10컷 더 이어줘",d.series?(d.series.episode_no+1)+"화 만들어줘":"다음 화 만들어줘"])}
 put(el,xs.slice(0,3).map(x=>'<button type="button">'+esc(x)+'</button>').join(""))}

// ---------- 이동
// 마지막으로 보던 곳을 기억해 두고, 창을 다시 열거나 새로 고쳐도 그 화(와 그 화의 비서 대화)로 돌아옴
function remember(){ls.set("ui-last",JSON.stringify({view:U.view,ep:cur(),proj:U.proj,root:root()}))}
function projectOf(ep){for(const p of SA.projects())for(const e of p.episodes)if(e.ep===ep)return [p,e];return [null,null]}
function crumb(){let h='<a href="#" data-go="home">홈</a>';
 if(U.view==="project"&&U.data)h+='<i>›</i><b>'+esc(U.data.title)+'</b>';
 if(U.view==="episode"){const [p,e]=projectOf(cur());if(p)h+='<i>›</i><a href="#" data-go="project" data-id="'+esc(p.id)+'">'+esc(p.title)+'</a><i>›</i><b>'+e.no+'화</b>';else h+='<i>›</i><b>단독 작품</b>'}
 put(q("#ui-crumb"),h)}
function go(view,id,tab){if(U.view==="project"&&U.dirty&&!confirm("저장하지 않은 설정집 변경이 있습니다. 버리고 이동할까요?"))return;U.dirty=false;
 U.view=view;if(view==="project"){if(U.proj!==id)U.data=null;U.proj=id;U.tab=tab||"eps";U.edit=false}
 document.body.dataset.ui=view;remember();crumb();side();if(view==="home")loadHome();if(view==="project")loadProject(true);main.scrollTop=0;window.scrollTo(0,0)}
document.addEventListener("click",e=>{const a=e.target.closest("[data-go]");if(!a||a.closest("#ui-project .ui-tabs"))return;e.preventDefault();go(a.dataset.go,a.dataset.id,a.dataset.tab)});
const original=window.loadEp;
window.loadEp=async function(ep,keep){const r=await original.apply(this,arguments);if(!keep&&ep){U.view="episode";U.dirty=false;document.body.dataset.ui="episode";remember();crumb();side();window.scrollTo(0,0)}cuts();storyUI();return r};

// ---------- 공통 조각
function status(e,w){const live=w&&["대기 중","생성 중","설정 확인 중","대기 멈춤"].includes(w.work_status)?w.work_status:"";
 if(live)return ["warn",live];if(w&&w.work_status==="실패")return ["bad","실패 · 확인 필요"];
 if(!e.cuts)return ["","콘티 전"];if(!e.drawn)return ["acc","콘티 완료"];if(e.drawn<e.cuts)return ["warn","그림 "+e.drawn+"/"+e.cuts];return ["ok","그림 완료"]}
const thumb=(w,cls)=>w&&w.thumb?'<img class="'+cls+'" loading="lazy" src="'+pic(w.thumb)+'" alt="">':'<div class="'+cls+' ui-noimg"></div>';
const when=w=>w?new Date(w.mtime*1000).toLocaleDateString("ko-KR",{month:"long",day:"numeric"}):"";
const pct=(a,b)=>b?Math.round(100*Math.min(a,b)/b):0;
const by=()=>Object.fromEntries(U.eps.map(e=>[e.ep,e]));

// ---------- 왼쪽 길잡이
function side(){const ps=root()==="0"?SA.projects():[],used=new Set(ps.flatMap(p=>p.episodes.map(e=>e.ep))),ep=cur(),[cp]=U.view==="episode"?projectOf(ep):[null];
 const open=U.view==="project"?U.proj:cp&&cp.id;
 put(q("#ui-side-projects"),ps.map(p=>'<button class="ui-nav'+(U.view==="project"&&U.proj===p.id&&U.tab!=="bible"?" on":"")+'" data-go="project" data-id="'+esc(p.id)+'"><span class="ic">▤</span><span class="tx">'+esc(p.title)+'</span><small>'+p.episodes.length+'화</small></button>'+
  (open===p.id?'<button class="ui-nav sub'+(U.view==="project"&&U.tab==="bible"?" on":"")+'" data-go="project" data-id="'+esc(p.id)+'" data-tab="bible"><span class="tx">설정집</span>'+(p.bible?'':'<small>없음</small>')+'</button>'+p.episodes.map(e=>'<button class="ui-nav sub'+(U.view==="episode"&&ep===e.ep?" on":"")+'" data-ep="'+esc(e.ep)+'"><span class="tx">'+e.no+'화 · '+esc(e.title||"제목 없음")+'</span></button>').join(""):"")).join("")||'<p class="ui-mute ui-pad">아직 프로젝트가 없습니다.</p>');
 const solo=U.eps.filter(w=>!used.has(w.ep)&&!w.test);
 put(q("#ui-side-works"),solo.slice(0,8).map(w=>'<button class="ui-nav'+(U.view==="episode"&&ep===w.ep?" on":"")+'" data-ep="'+esc(w.ep)+'"><span class="ic">▢</span><span class="tx">'+esc(w.title)+'</span></button>').join("")+(solo.length>8?'<button class="ui-nav" data-go="home"><span class="tx ui-mute">외 '+(solo.length-8)+'개 — 홈에서 보기</span></button>':"")||'<p class="ui-mute ui-pad">없음</p>');
 q('#ui-side .ui-nav[data-go="home"]').classList.toggle("on",U.view==="home");
 const run=(q("#t-run")||{}).textContent||"",now=((q("#cur")||{}).textContent||"").trim(),wait=qa("#queue li").length;
 put(q("#ui-queue"),'<b>작업 줄</b><span>'+esc(run.replace("우체통: ",""))+(wait?" · 대기 "+wait+"건":"")+'</span>'+(now?'<span class="ui-mute">'+esc(now.slice(0,60))+'</span>':"")+'<button id="ui-jobs-open">작업 줄 열기</button>')}
q("#ui-side").addEventListener("click",e=>{if(e.target.id==="ui-jobs-open"){jobs(q("#ui-jobs").hidden);return}const b=e.target.closest("[data-ep]");if(b){if(U.dirty&&!confirm("저장하지 않은 설정집 변경이 있습니다. 버리고 이동할까요?"))return;U.dirty=false;loadEp(b.dataset.ep)}});

// ---------- 홈
async function loadHome(){let eps;try{eps=await get("/api/episodes?root="+encodeURIComponent(root()));await SA.regroup(true)}catch(e){return}
 if(!Array.isArray(eps))return;U.eps=eps;const m=by(),ps=root()==="0"?SA.projects():[],used=new Set(ps.flatMap(p=>p.episodes.map(e=>e.ep)));
 const all=ps.flatMap(p=>p.episodes),cutsN=all.reduce((a,e)=>a+e.cuts,0),drawn=all.reduce((a,e)=>a+e.drawn,0),run=((q("#t-run")||{}).textContent||"").replace("우체통: ","");
 const solo=eps.filter(w=>!used.has(w.ep)&&!w.test);
 put(q("#ui-home"),'<div class="ui-head"><div><h1>홈</h1><p>연재 프로젝트와 작품을 한눈에 봅니다.</p></div><span class="ui-sp"></span><button data-act="work">＋ 새 작품</button><button class="pri" data-act="proj">＋ 새 연재 프로젝트</button></div>'+
  '<div class="ui-stats"><div><span>연재 프로젝트</span><b>'+ps.length+'</b></div><div><span>만든 화</span><b>'+all.length+'<small>콘티 '+cutsN+'컷</small></b></div><div><span>그린 컷</span><b>'+drawn+'<small>/ '+cutsN+'컷</small></b></div><div><span>작업 줄</span><b class="ui-statetext">'+esc(run||"-")+'</b></div></div>'+
  '<div class="ui-sect"><h2>연재 프로젝트</h2><small>'+ps.length+'개</small></div>'+
  (ps.map(p=>{const c=p.episodes.reduce((a,e)=>a+e.cuts,0),d=p.episodes.reduce((a,e)=>a+e.drawn,0),th=p.episodes.map(e=>m[e.ep]).filter(w=>w&&w.thumb).slice(0,3),last=p.episodes[p.episodes.length-1],lw=last&&m[last.ep];
   const next=!p.bible&&!c?"비서와 설정집 만들기":!last?"1화 시작하기":!last.cuts?last.no+"화 콘티 만들기":last.drawn<last.cuts?last.no+"화 그림 이어 그리기":(last.no+1)+"화 만들기";
   return '<a href="#" class="ui-card ui-proj" data-go="project" data-id="'+esc(p.id)+'"><div class="ui-strip">'+[0,1,2].map(i=>thumb(th[i],"ui-ph")).join("")+'</div><div><h3>'+esc(p.title)+'</h3><div class="ui-meta">'+(p.episodes.length?p.episodes.length+"화 · 콘티 "+c+"컷"+(lw?" · 마지막 작업 "+when(lw):""):"아직 화가 없습니다")+'</div><div class="ui-tags"><span class="ui-pill '+(p.bible?"ok":"warn")+'">'+(p.bible?"설정집 있음":"설정집 없음")+'</span>'+(last?'<span class="ui-pill '+status(last,lw)[0]+'">'+last.no+'화 '+esc(status(last,lw)[1])+'</span>':"")+'</div></div>'+
    '<div class="ui-prog"><small><span>그림 진행</span><span>'+d+' / '+c+'컷</span></small><div class="ui-meter ok"><i style="width:'+pct(d,c)+'%"></i></div><small><span>다음 할 일</span><span>'+esc(next)+'</span></small></div><span class="ui-btn">열기</span></a>'}).join("")||'<div class="ui-empty"><b>첫 연재 프로젝트를 시작해 보세요</b><p>프로젝트 하나에 설정집과 1화·2화·3화를 함께 묶어 관리합니다.</p></div>')+
  '<div class="ui-sect"><h2>단독 작품</h2><small>프로젝트에 속하지 않은 작품 '+solo.length+'개</small></div><div class="ui-grid">'+
  (solo.map(w=>'<a href="#" class="ui-card ui-work" data-ep="'+esc(w.ep)+'">'+thumb(w,"ui-ph")+'<b>'+esc(w.title)+'</b><div class="ui-row"><span class="ui-pill '+(w.pages?"ok":w.thumb?"acc":"")+'">'+esc(w.pages?"완성 · "+w.pages+"쪽":w.work_status||"제작 전")+'</span><span class="ui-sp"></span><small>'+when(w)+'</small><button class="ui-del" data-del="'+esc(w.ep)+'" data-title="'+esc(w.title)+'">삭제</button></div></a>').join("")||'<div class="ui-empty"><p>프로젝트에 속하지 않은 작품이 여기에 나옵니다.</p></div>')+'</div>');
 side()}
q("#ui-home").addEventListener("click",e=>{const d=e.target.closest("[data-del]");
 if(d){e.preventDefault();e.stopPropagation();SA.openDelete(SA.workDelete(root(),d.dataset.del,d.dataset.title+" · "+d.dataset.del,"work"));return}
 const a=e.target.closest("[data-act]");if(a){a.dataset.act==="proj"?SA.newProject():SA.newWork();return}
 const w=e.target.closest("a[data-ep]");if(w){e.preventDefault();loadEp(w.dataset.ep)}});

// ---------- 설정집 읽기
const WANT=[["장르","장르·분위기"],["세계관","세계관"],["장소","주요 장소"],["줄거리|갈등","큰 줄거리"],["인물","인물"],["화별|회차","화별 계획"],["규칙","지킬 규칙"]];
function sections(text){const out=[];let c=null;
 for(const line of String(text||"").split(/\r?\n/)){const m=line.match(/^(#{1,2})\s+(.+)$/);if(m){c={title:m[2].trim(),body:[],top:m[1].length===1};out.push(c)}else if(c)c.body.push(line);else if(line.trim()){c={title:"내용",body:[line],top:false};out.push(c)}}
 return out.map(s=>({title:s.title,body:s.body.join(String.fromCharCode(10)).trim(),top:s.top&&!s.body.join("").trim()}))}
function prose(t){const inl=s=>esc(s).replace(/\*\*(.+?)\*\*/g,"<b>$1</b>");let h="",ul=false;
 for(const raw of t.split("\n")){const l=raw.trimEnd(),m=l.match(/^\s*(?:[-*]|\d+\.)\s+(.*)$/),hd=l.match(/^#{3,4}\s+(.+)$/);
  if(m){if(!ul){h+="<ul>";ul=true}h+="<li>"+inl(m[1])+"</li>";continue}if(ul){h+="</ul>";ul=false}
  if(hd)h+="<h4>"+inl(hd[1])+"</h4>";else if(l.trim())h+="<p>"+inl(l)+"</p>"}
 return h+(ul?"</ul>":"")}
function checklist(text){const ss=sections(text);return WANT.map(([re,label])=>{const s=ss.find(x=>new RegExp(re).test(x.title));return {label,ok:!!(s&&s.body.replace(/\s/g,"").length>10)}})}

// ---------- 프로젝트
const TABS=[["eps","회차"],["story","스토리"],["bible","설정집"],["chars","인물"],["tasks","작업 기록"]];
const TN={queued:"대기 중",running:"생성 중",done:"완료",failed:"실패",paused:"멈춤",cancelled:"취소됨",submitting:"접수 중"},TC={done:"ok",failed:"bad",running:"warn",queued:"warn"};
async function loadProject(force){if(!U.proj)return;let p,eps;
 try{p=await SA.api("studio/project?id="+encodeURIComponent(U.proj));eps=await get("/api/episodes?root=0")}catch(e){if(force){say(e.message,6000);U.proj=null;go("home")}return}
 if(Array.isArray(eps))U.eps=eps;U.data=p;if(U.view==="project"){crumb();side();renderProject(force)}}
function renderProject(force){const p=U.data,box=q("#ui-project");if(!p)return;const m=by(),last=p.episodes[p.episodes.length-1],chars=p.characters||[],tasks=p.tasks||[];
 if(U.tab==="bible"&&!force&&(U.dirty||U.edit))return;
 const fmt=last&&m[last.ep]?"":"",nextLabel=last?(last.cuts?"＋ "+(last.no+1)+"화 만들기":"＋ "+last.no+"화 콘티 만들기"):"＋ 1화 시작하기";
 const head='<div class="ui-head"><div><h1>'+esc(p.title)+'</h1><p>'+p.episodes.length+'화 · 인물 '+chars.length+'명 · 설정집 '+(p.bible.trim()?p.bible.length.toLocaleString()+"자":"없음")+fmt+'</p></div><span class="ui-sp"></span><button class="ghost" data-act="rename">이름 바꾸기</button><button class="ghost ui-bad" data-act="delete">삭제…</button><button class="pri" data-act="next">'+nextLabel+'</button></div>'+
  '<div class="ui-tabs" role="tablist">'+TABS.map(([k,l])=>'<button role="tab" data-tab="'+k+'" class="'+(U.tab===k?"on":"")+'">'+l+(k==="eps"?'<small>'+p.episodes.length+'</small>':k==="chars"?'<small>'+chars.length+'</small>':"")+'</button>').join("")+'</div>';
 const who=c=>'<div class="ui-who">'+(c.ref?'<img src="'+SA.pic({id:c.ref})+'" alt="">':'<span class="ui-noimg"></span>')+'<div>'+esc(c.name_ko)+'<small>'+(c.ref?"기준 그림 고정":c.skip?"글로만 그림":"기준 그림 미고정")+'</small></div></div>';
 let body="";
 if(U.tab==="eps"){const cl=checklist(p.bible);
  body='<div class="ui-two"><div class="ui-card ui-flat"><table><thead><tr><th>화</th><th>상태</th><th>콘티</th><th>그림</th><th>마지막 작업</th><th></th></tr></thead><tbody>'+
   (p.episodes.map(e=>{const w=m[e.ep],s=status(e,w);return '<tr data-ep="'+esc(e.ep)+'"><td><div class="ui-epcell">'+thumb(w,"ui-ph")+'<div><span class="ui-no">'+e.no+'화</span><b>'+esc(e.title||"제목 없음")+'</b>'+(e.synopsis?'<div class="ui-syn2">'+esc(e.synopsis)+'</div>':e.cuts?'<div class="ui-mute">줄거리 요약 없음 — 스토리 탭에서 만들 수 있습니다</div>':"")+'</div></div></td><td><span class="ui-pill '+s[0]+'">'+esc(s[1])+'</span></td><td>'+e.cuts+'컷</td><td><div class="ui-mini"><div class="ui-meter ok"><i style="width:'+pct(e.drawn,e.cuts)+'%"></i></div><span class="ui-mute">'+e.drawn+' / '+e.cuts+'</span></div></td><td class="ui-mute">'+when(w)+'</td><td><span class="ui-btn sm">열기</span></td></tr>'}).join("")||'<tr class="ui-none"><td colspan="6">아직 화가 없습니다.</td></tr>')+
   '</tbody></table><a href="#" class="ui-addrow" data-act="next">'+nextLabel+' <span>— 비서가 설정집과 앞 화 요약을 읽고 씁니다</span></a></div>'+
   '<div class="ui-aside"><div class="ui-card"><h3>설정집 <a href="#" data-tab="bible">'+(p.bible.trim()?"열기":"만들기")+'</a></h3><p>'+(p.bible.trim()?esc(p.bible.replace(/[#*>`]/g," ").replace(/\s+/g," ").trim().slice(0,130))+"…":"아직 없습니다. 세계관·인물·큰 줄거리를 정해 두면 모든 화가 같은 설정을 따릅니다.")+'</p><div class="ui-tags">'+cl.map(c=>'<span class="ui-pill '+(c.ok?"ok":"warn")+'">'+esc(c.label)+(c.ok?"":" 없음")+'</span>').join("")+'</div></div>'+
   '<div class="ui-card"><h3>인물 <a href="#" data-tab="chars">전체 보기</a></h3>'+(chars.slice(0,5).map(who).join("")||'<p>첫 화 콘티를 만들면 인물이 모입니다.</p>')+'</div>'+
   '<div class="ui-card"><h3>최근 작업 <a href="#" data-tab="tasks">전체 보기</a></h3>'+(tasks.slice(0,4).map(t=>'<div class="ui-log"><span class="ui-pill '+(TC[t.status]||"")+'">'+esc(TN[t.status]||t.status)+'</span><span>'+t.no+'화 '+esc(t.label)+'</span><small>'+esc(String(t.created).slice(5,16))+'</small></div>').join("")||'<p>비서로 요청한 그리기 작업이 여기에 쌓입니다.</p>')+'</div></div></div>'}
 else if(U.tab==="story"){
  body=p.episodes.length?'<p class="ui-help">각 화가 어떤 이야기로 만들어졌는지 1화부터 이어서 읽습니다. 줄거리는 콘티가 생기거나 바뀔 때 비서가 콘티를 읽고 씁니다.</p><div class="ui-storylist">'+p.episodes.map(e=>{const w=m[e.ep],s=status(e,w);return '<div class="ui-card ui-storycard">'+thumb(w,"ui-ph")+'<div><div class="ui-storyhead"><span class="ui-no">'+e.no+'화</span><b>'+esc(e.title||"제목 없음")+'</b><span class="ui-pill '+s[0]+'">'+esc(s[1])+'</span><span class="ui-mute">콘티 '+e.cuts+'컷</span></div>'+
    (e.synopsis?'<p>'+esc(e.synopsis)+'</p>'+(e.synopsis_written?'':'<p class="ui-mute">콘티에 적힌 쪽 메모입니다.</p>'):'<p class="ui-mute">'+(e.cuts?"아직 줄거리 요약이 없습니다.":"아직 콘티가 없습니다.")+'</p>')+
    '<div class="ui-row">'+(e.cuts?'<button class="sm" data-story-ep="'+esc(e.ep)+'">컷별 스토리 보기</button><button class="sm ghost" data-refresh="'+esc(e.ep)+'">'+(e.synopsis_written?"줄거리 다시 쓰기":"비서가 줄거리 요약 쓰기")+'</button>':"")+'</div></div></div>'}).join("")+'</div>':'<div class="ui-empty"><b>아직 화가 없습니다</b><p>첫 화 콘티를 만들면 그 화의 줄거리가 여기에 나옵니다.</p></div>'}
 else if(U.tab==="bible"){const ss=sections(p.bible),cl=checklist(p.bible),has=p.bible.trim(),edit=U.edit||!has;
  body='<div class="ui-bible"><nav class="ui-toc">'+ss.filter(s=>!s.top).map((s,i)=>'<a href="#" data-sec="'+i+'" class="'+(s.body?"":"miss")+'">'+esc(s.title)+'</a>').join("")+cl.filter(c=>!c.ok&&!ss.some(s=>s.title.includes(c.label))).map(c=>'<a href="#" class="miss" data-ask="'+esc(c.label)+'">'+esc(c.label)+'</a>').join("")+'</nav>'+
   '<div class="ui-card ui-flat ui-editor"><div class="ui-edbar"><span>'+(has?p.bible.length.toLocaleString()+"자":"아직 비어 있습니다")+'</span><span id="ui-bible-note"></span><span class="ui-sp"></span><div class="ui-seg"><button data-act="read" class="'+(edit?"":"on")+'"'+(has?"":" disabled")+'>읽기</button><button data-act="edit" class="'+(edit?"on":"")+'">고치기</button></div><button class="pri sm" data-act="save"'+(edit?"":" hidden")+'>저장</button></div>'+
   (edit?'<textarea id="ui-bible" placeholder="## 장르·분위기&#10;## 세계관&#10;## 주요 장소&#10;## 인물&#10;## 큰 줄거리&#10;## 화별 계획&#10;## 지킬 규칙&#10;&#10;직접 써도 되고, 오른쪽 「대화 시작」을 누르면 비서가 차례로 묻고 정리해 저장합니다.">'+esc(p.bible)+'</textarea>':
    '<div class="ui-doc">'+ss.filter(s=>!s.top).map((s,i)=>'<h2 id="ui-sec-'+i+'">'+esc(s.title)+'</h2>'+(s.body?prose(s.body):'<div class="ui-fill"><span>아직 비어 있습니다.</span><span class="ui-sp"></span><button class="sm" data-ask="'+esc(s.title)+'">비서에게 맡기기</button></div>')).join("")+cl.filter(c=>!c.ok&&!ss.some(s=>s.title.includes(c.label))).map(c=>'<h2>'+esc(c.label)+'</h2><div class="ui-fill"><span>아직 없습니다. 정해 두면 콘티를 쓸 때 그대로 따릅니다.</span><span class="ui-sp"></span><button class="sm" data-ask="'+esc(c.label)+'">비서에게 맡기기</button></div>').join("")+'</div>')+'</div>'+
   '<div class="ui-aside"><div class="ui-card"><h3>'+(has?"비서와 다듬기":"비서와 만들기")+'</h3><p>'+(has?"비어 있거나 약한 항목부터 하나씩 묻고, 정리한 내용을 설정집에 저장합니다.":"장르·세계관·인물·줄거리·화별 계획을 차례로 묻고 정리해 저장합니다.")+'</p><button class="pri ui-wide" data-act="help">대화 시작</button></div>'+
   '<div class="ui-card"><h3>그림 설정</h3><label class="ui-opt"><input type="checkbox" id="ui-minor"'+(p.minor_guard?' checked':'')+'> 미성년 인물 노출 차단</label>'+
   '<p>켜면 이 프로젝트의 모든 화에서, 외형에 teenage·child·18세 미만으로 적힌 인물이 나오는 컷의 노출 낱말(nude 등)을 빼고 금지 지시에 넣습니다. 바꾸면 다음에 그리는 컷부터 적용됩니다.</p></div>'+
   '<div class="ui-card"><h3>채워진 항목</h3>'+cl.map(c=>'<div class="ui-check'+(c.ok?"":" no")+'"><i>'+(c.ok?"✓":"!")+'</i>'+esc(c.label)+'</div>').join("")+'</div>'+
   '<div class="ui-card"><h3>이 설정집을 읽는 곳</h3><p>비서가 콘티를 쓸 때, 컷을 이어 붙일 때, 다음 화를 만들 때마다 함께 읽습니다. 연재 도우미의 요청 글에도 들어갑니다.</p></div></div></div>'}
 else if(U.tab==="chars"){
  body=chars.length?'<p class="ui-help">기준 그림을 고정한 인물은 출연하는 모든 화에서 같은 그림을 참고합니다. 고정·변경은 화를 연 뒤 비서의 「인물 기준 그림」에서 합니다.</p><div class="ui-grid">'+chars.map(c=>'<div class="ui-card ui-char">'+(c.ref?'<img class="ui-ph" loading="lazy" src="'+SA.pic({id:c.ref})+'" alt="">':'<div class="ui-ph ui-noimg">'+(c.skip?"글로만 그림":"기준 그림 없음")+'</div>')+'<b>'+esc(c.name_ko)+(c.subject_type==="creature"?' <small>비인간</small>':'')+'</b><div class="ui-meta">'+esc(c.appearance)+'</div><div class="ui-tags"><span class="ui-pill '+(c.ref?"ok":"")+'">'+(c.ref?"기준 그림 고정":c.skip?"글로만":"미고정")+'</span><span class="ui-pill">'+c.episodes.join("·")+'화 출연</span></div></div>').join("")+'</div>':'<div class="ui-empty"><b>아직 인물이 없습니다</b><p>첫 화 콘티를 만들면 그 화의 인물이 여기에 모입니다.</p></div>'}
 else body=tasks.length?'<div class="ui-card ui-flat"><table><thead><tr><th>상태</th><th>화</th><th>작업</th><th>시각</th><th>걸린 시간</th></tr></thead><tbody>'+tasks.map(t=>'<tr data-ep="'+esc(t.ep)+'"><td><span class="ui-pill '+(TC[t.status]||"")+'">'+esc(TN[t.status]||t.status)+'</span></td><td>'+t.no+'화</td><td>'+esc(t.label)+(t.error?'<div class="ui-err">'+esc(t.error)+'</div>':"")+'</td><td class="ui-mute">'+esc(t.created)+'</td><td class="ui-mute">'+(t.elapsed_s?t.elapsed_s+"초":"-")+'</td></tr>').join("")+'</tbody></table></div>':'<div class="ui-empty"><p>비서로 요청한 그리기 작업이 여기에 시간순으로 쌓입니다. 지금 도는 작업은 왼쪽 아래 「작업 줄」에서 봅니다.</p></div>';
 put(box,head+'<div class="ui-tabbody">'+body+'</div>');
 const ta=q("#ui-bible");if(ta)ta.oninput=()=>{U.dirty=true;q("#ui-bible-note").textContent="· 저장하지 않은 변경이 있습니다"}}
q("#ui-project").addEventListener("change",async e=>{if(e.target.id!=="ui-minor"||!U.data)return;const box=e.target;box.disabled=true;
 try{const r=await SA.api("studio/project-options",{id:U.data.id,minor_guard:box.checked});U.data.minor_guard=r.minor_guard;box.checked=r.minor_guard;say(r.minor_guard?"미성년 인물 노출 차단을 켰습니다.":"미성년 인물 노출 차단을 껐습니다.")}
 catch(err){box.checked=!box.checked;say(err.message,6000)}finally{box.disabled=false}});
q("#ui-project").addEventListener("click",async e=>{const p=U.data;if(!p)return;const last=p.episodes[p.episodes.length-1];
 const leave=()=>!U.dirty||confirm("저장하지 않은 설정집 변경이 있습니다. 버리고 이동할까요?");
 const first=async()=>{const n=await SA.api("studio/project-start",{id:p.id});await SA.regroup(true);return n.ep};
 const target=async()=>last?last.ep:await first();
 try{
  const tab=e.target.closest("[data-tab]");
  if(tab){e.preventDefault();if(!leave())return;U.dirty=false;U.edit=false;U.tab=tab.dataset.tab;side();renderProject(true);return}
  const sec=e.target.closest("[data-sec]");if(sec){e.preventDefault();const h=q("#ui-sec-"+sec.dataset.sec);if(h)h.scrollIntoView({behavior:"smooth",block:"start"});return}
  const so=e.target.closest("[data-story-ep]");if(so){e.preventDefault();try{epView="cuts"}catch(x){}await loadEp(so.dataset.storyEp);return}
  const rf=e.target.closest("[data-refresh]");if(rf){e.preventDefault();await rewrite(rf.dataset.refresh,rf);await loadProject(true);return}
  const ask=e.target.closest("[data-ask]");if(ask){e.preventDefault();if(!leave())return;U.dirty=false;await SA.ask(await target(),"연재 설정집의 「"+ask.dataset.ask+"」 항목이 비어 있어. 지금 설정에 맞게 몇 가지 안을 제안하고, 정해지면 설정집 전체에 반영해서 저장해줘.",true);return}
  const act=e.target.closest("[data-act]");
  if(act){e.preventDefault();const a=act.dataset.act;
   if(a==="rename"){const t=(prompt("새 연재 제목",p.title)||"").trim();if(t&&t!==p.title){await SA.api("studio/project-rename",{id:p.id,title:t});await SA.regroup(true);await loadProject(true)}}
   else if(a==="delete")SA.openDelete({title:"프로젝트 삭제 · "+p.title,scope:"project",scopes:[["project","프로젝트와 설정집만 삭제 · 화는 단독 작품으로 남김"],["all","프로젝트와 모든 화 삭제 · 콘티·그림·대화 포함"]],preview:s=>SA.api("studio/project-delete-preview",{id:p.id,scope:s}),run:(s,token)=>SA.api("studio/project-delete",{id:p.id,scope:s,token}),after:async()=>{U.proj=null;U.data=null;U.dirty=false;if(typeof loadEps==="function")await loadEps();go("home")}});
   else if(a==="edit"){U.edit=true;renderProject(true);const ta=q("#ui-bible");if(ta)ta.focus()}
   else if(a==="read"){if(!leave())return;U.dirty=false;U.edit=false;renderProject(true)}
   else if(a==="save"){await SA.api("studio/project-bible",{id:p.id,text:q("#ui-bible").value});U.dirty=false;U.edit=false;say("설정집을 저장했습니다.");await SA.regroup(true);await loadProject(true)}
   else if(a==="help"){if(U.dirty&&!confirm("저장하지 않은 변경은 비서가 읽지 못합니다. 그대로 진행할까요?"))return;U.dirty=false;await SA.ask(await target(),p.bible.trim()?"지금 연재 설정집에서 비어 있거나 약한 부분을 짚어 주고, 하나씩 물어보면서 같이 다듬자.":SA.BIBLE_ASK,"start")}
   else if(a==="next"){if(!leave())return;U.dirty=false;if(!last)await SA.ask(await first(),"1화 콘티를 만들어줘. 분량은 20컷.",false);else await SA.ask(last.ep,last.cuts?(last.no+1)+"화를 만들어줘. 분량은 20컷.":last.no+"화 콘티를 만들어줘. 분량은 20컷.",false)}
   return}
  const ep=e.target.closest("[data-ep]");if(ep){e.preventDefault();await loadEp(ep.dataset.ep)}
 }catch(err){say(err.message,6000)}});

// ---------- 화 편집: 컷 격자 + 고른 컷 상세 칸 (컷 카드를 통째로 옮기므로 원래 버튼이 그대로 동작)
function pick(card){const sec=detail.querySelector("#sec-cuts");if(!sec)return;const grid=sec.querySelector(".cuts"),insp=sec.querySelector("#ui-insp");if(!grid||!insp)return;
 const old=insp.querySelector(":scope>.cut");if(old===card)return;
 if(old){const g=grid.querySelector(".ui-ghost");if(g)g.replaceWith(old);else grid.appendChild(old)}
 const ghost=document.createElement("div");ghost.className="cut ui-ghost";ghost.dataset.cut=card.dataset.cut;const im=card.querySelector(":scope>img"),t=card.querySelector(":scope>.t");
 const stx=card.querySelector(":scope>.ui-st");ghost.innerHTML=(im?'<img src="'+im.src+'" alt="">':'<div class="ui-noimg">아직 없음</div>')+'<div class="t">'+(t?t.innerHTML:"")+'</div>'+(stx?stx.outerHTML:"");
 card.replaceWith(ghost);insp.appendChild(card);U.sel[cur()||""]=card.dataset.cut}
function cuts(){const sec=detail.querySelector("#sec-cuts");if(!sec||sec.querySelector("#ui-insp"))return;const grid=sec.querySelector(".cuts");if(!grid)return;
 const cards=[...grid.querySelectorAll(":scope>.cut")];if(!cards.length)return;
 cards.forEach(c=>{const id=c.querySelector("[data-redo]")?.dataset.redo;if(id)c.dataset.cut=id;if(c.querySelector(":scope>.th"))c.classList.add("ui-hascand")});
 const wrap=document.createElement("div");wrap.className="ui-split";grid.before(wrap);const insp=document.createElement("aside");insp.id="ui-insp";wrap.append(grid,insp);
 const want=U.sel[cur()||""],first=cards.find(c=>c.dataset.cut===want)||cards.find(c=>c.dataset.cut);if(first)pick(first);tell()}
detail.addEventListener("click",e=>{const c=e.target.closest(".cuts>.cut");if(!c||c.classList.contains("ui-ghost")||!c.dataset.cut)return;e.stopPropagation();e.preventDefault();pick(c)},true);
new MutationObserver(cuts).observe(detail,{childList:true});

// ---------- 화 편집: 컷 격자에 스토리를 함께 (맨 위 줄거리 + 컷마다 장면·대사)
async function rewrite(ep,btn){const label=btn.textContent;btn.disabled=true;btn.textContent="쓰는 중… (15~30초)";
 try{await SA.api("studio/story-refresh",{root:root(),ep});say("줄거리를 새로 썼습니다.")}catch(e){say(e.message,7000)}finally{if(document.body.contains(btn)){btn.disabled=false;btn.textContent=label}}}
const KIND={narration:"해설",sfx:"효과음",thought:"생각",aside:"혼잣말",whisper:"속삭임",shout:"외침"};
const said=l=>'<div class="ui-dlg '+esc(l.kind)+'">'+(l.who?'<b>'+esc(l.who)+'</b>':'')+(KIND[l.kind]?'<i>'+KIND[l.kind]+'</i>':'')+'<span>'+(l.kind==="narration"||l.kind==="sfx"?esc(l.text):"“"+esc(l.text)+"”")+'</span></div>';
function paint(st){const sec=detail.querySelector("#sec-cuts");if(!sec||cur()!==st.ep)return;const split=sec.querySelector(".ui-split");if(!split)return;
 let box=sec.querySelector(".ui-synbox");if(!box){box=document.createElement("div");box.className="ui-synbox";split.before(box)}
 put(box,'<div class="ui-row"><h3>줄거리</h3>'+(st.written?(st.stale?'<span class="ui-pill warn">콘티가 바뀌었습니다</span>':''):st.synopsis?'<span class="ui-pill">콘티의 쪽 메모</span>':'')+'<span class="ui-sp"></span>'+(st.count?'<button class="sm" data-refresh="'+esc(st.ep)+'">'+(st.written?"줄거리 다시 쓰기":"비서가 줄거리 요약 쓰기")+'</button>':'')+'</div><p>'+(st.synopsis?esc(st.synopsis):'<span class="ui-mute">'+(st.count?"아직 줄거리 요약이 없습니다. 오른쪽 버튼을 누르면 비서가 콘티를 읽고 씁니다.":"아직 콘티가 없습니다.")+'</span>')+'</p>');
 const by={};st.pages.forEach(pg=>pg.cuts.forEach(c=>by[c.id]=c));
 sec.querySelectorAll(".cut[data-cut]").forEach(card=>{const c=by[card.dataset.cut];if(!c)return;
  let el=card.querySelector(":scope>.ui-st");if(!el){el=document.createElement("div");el.className="ui-st";(card.querySelector(":scope>.t")||card.firstChild).after(el)}
  put(el,'<p>'+esc(c.text||"장면 설명 없음")+'</p>'+(c.lines.length?c.lines.map(said).join(""):'<div class="ui-dlg none"><span>대사 없음</span></div>'));
  const t=card.querySelector(":scope>.t");if(t&&c.who.length&&!t.dataset.ko){t.dataset.ko="1";t.textContent=c.id+"번 · "+c.who.join(" + ")+(c.shot?" · "+c.shot:"")}})}
U.st={};
async function tell(){const ep=cur();if(!ep||!detail.querySelector("#sec-cuts .ui-split"))return;if(U.st[ep])paint(U.st[ep]);
 try{const st=await SA.api("studio/story?root="+encodeURIComponent(root())+"&ep="+encodeURIComponent(ep));U.st[ep]=st;paint(st)}catch(e){}}
function storyUI(){}
detail.addEventListener("click",async e=>{const rf=e.target.closest(".ui-synbox [data-refresh]");if(!rf)return;e.preventDefault();e.stopPropagation();await rewrite(rf.dataset.refresh,rf);tell()},true);

// ---------- 주기 갱신
// 연재 도우미를 열면 지금 보고 있는 프로젝트를 골라 둠 (아직 아무것도 고르지 않았을 때만)
function helper(){if(!sh||sh.hidden)return;const s=q("#sh-series");if(!s||s.value)return;const id=U.view==="project"?U.proj:(projectOf(cur())[0]||{}).id;if(id&&[...s.options].some(o=>o.value===id)){s.value=id;s.dispatchEvent(new Event("change"))}}
setInterval(()=>{quick();helper();if(document.hidden)return;side();q("#ui-dock").classList.toggle("on",dockOpen())},2000);
setInterval(()=>{if(document.hidden)return;
 if(U.view==="home")loadHome();else if(U.view==="project")loadProject(false);
 else if(U.view==="episode"){if(!cur())go("home");else crumb()}},6000);
const rootSel=q("#root");if(rootSel)rootSel.addEventListener("change",()=>setTimeout(()=>go("home"),300));
window.UI2={go,cut:()=>U.view==="episode"?Number(U.sel[cur()||""])||0:0};
(async()=>{let last=null;try{last=JSON.parse(ls.get("ui-last")||"null")}catch(e){}
 if(cur()){go("episode");return}go("home");if(!last||last.root!==root())return;
 try{if(last.view==="episode"&&last.ep){const eps=await get("/api/episodes?root="+encodeURIComponent(root()));if(Array.isArray(eps)&&eps.some(e=>e.ep===last.ep)&&!cur())await loadEp(last.ep)}
  else if(last.view==="project"&&last.proj){await SA.regroup(true);if(SA.projects().some(p=>p.id===last.proj)&&U.view==="home")go("project",last.proj)}}catch(e){}})();
})();
