'use strict';
const $=id=>document.getElementById(id), view=$('view'), err=$('error');
const teacher=location.pathname==='/teacher', demo=location.pathname==='/demo';
const hint=new URLSearchParams(location.search).get('room')||'';
const invitedRoom=!demo&&!teacher&&/^[a-f0-9]{8}$/i.test(hint)?hint.toUpperCase():'';
let storeKey='pg-v1'+location.pathname, session=JSON.parse(sessionStorage.getItem(storeKey)||'{}');
if(invitedRoom){
 const roomKey=storeKey+'#'+invitedRoom;
 if(sessionStorage.getItem(roomKey)||(session.key && session.code!==invitedRoom)){
  storeKey=roomKey;session=JSON.parse(sessionStorage.getItem(roomKey)||'{}');
 }
}
let mode=session.mode||(demo?'demo':'practice'), last=null, choices=null, timer=null;
let activeRead=null, watching=false, connectionError='';
let clockEnd=null, clockTick=null;
let demoOverview=false, draft=null;
let ownHistory=[],monitor=null;
const save=()=>sessionStorage.setItem(storeKey,JSON.stringify(session));
const esc=v=>String(v??'未設定').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const btn=(id,label)=>'<button id="'+id+'">'+label+'</button>';
const dashboardButton='<button id="showDashboard" class="secondary" hidden>Dashboard</button>';
const field=(id,title,type='text',required=false)=>'<label for="'+id+'">'+title+' <input id="'+id+'" type="'+type+'"'+(required?' required':'')+'></label>';
const select=(id,title,options,required=false)=>'<label for="'+id+'">'+title+' <select id="'+id+'"'+(required?' required':'')+'>'+options.map(([v,l])=>'<option value="'+v+'">'+l+'</option>').join('')+'</select></label>';
const scoreSelect=(id,title)=>select(id,title,[['','選択してください'],...Array.from({length:21},(_,n)=>[n,n])],true);
function click(id,fn){
 const button=$(id);
 const activate=async event=>{
  event.preventDefault();
  if(button.disabled || button.hasAttribute('aria-busy'))return;
  err.textContent='';
  const original=button.textContent;
  button.disabled=true;
  button.setAttribute('aria-busy','true');
  button.textContent='処理中…';
  try{await fn()}catch(e){err.textContent=e.message;err.scrollIntoView({block:'nearest'})}
  finally{
   button.removeAttribute('aria-busy');button.textContent=original;
   button.disabled=button.id==='enter' && !$('agree')?.checked;
   if(id==='advance' && button.isConnected && last)updateHostCounts(last);
  }
 };
 if(button.form && button.type==='submit')button.form.onsubmit=activate;
 else button.onclick=activate;
}
const activeLink=document.querySelector('nav a[href="'+location.pathname+'"]');
if(activeLink)activeLink.setAttribute('aria-current','page');
const terms={responsible:'研究責任者',ethics:'倫理審査',payment:'報酬・換算',contact:'問い合わせ',retention:'保管・利用期間',withdrawal:'撤回後の記録の取扱い'};

async function api(op,data={},signal){
 const r=await fetch('/api',{method:'POST',signal,headers:{'Content-Type':'application/json',Authorization:'Bearer '+(session.key||'')},body:JSON.stringify({mode,code:session.code,op,...data})});
 const j=await r.json();if(!r.ok)throw Object.assign(Error(j.error),{status:r.status});return j;
}
function end(message,href='/',label='参加者トップへ'){
 watching=false;clearTimeout(timer);clearTimeout(clockTick);clockEnd=null;activeRead?.abort();activeRead=null;
 last=null;draft=null;ownHistory=[];monitor?.hide();$('participation').hidden=true;
 sessionStorage.removeItem(storeKey);
 view.innerHTML='<h1>'+esc(message)+'</h1><a href="'+href+'">'+label+'</a>';
}
function banner(){
 document.body.dataset.mode=mode;
 $('mode').hidden=!teacher&&!demo;
 $('mode').textContent=demo?'デモ':mode==='formal'?'研究用ルーム':'予備実験用ルーム';
}
function consent(){
 banner();
 view.innerHTML=`
 <section class="hero"><div><h1>${demo?'公共財ゲーム':'研究参加のご案内'}</h1>
 <div class="facts"><span>1組 <b>5</b> 人</span><span>持ち点 <b>20</b> 点</span><span id="roundCount">${demo?'24 回':''}</span></div></div>
 <div class="coins" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></div></section>
 <div class="columns"><section class="panel reading"><h2>${demo?'進め方':'研究の説明'}</h2>
 ${demo?'':'<p>この研究では、組の構成が拠出額にどう影響するかを調べます。</p>'}
 <p>各回、手元の点から拠出額を選びます。締切後、同じ組の拠出額と自分の得点が表示されます。途中で組が変わる場合があります。${demo?'デモの相手はコンピューターです。':''}</p>
 ${demo?'':'<h3>負担と中止</h3><p>意思決定に疲労や心理的負担を感じることがあります。参加は任意で、いつでも中止できます。不参加による不利益はありません。</p>'}
 <h3>記録</h3><p>回答、所要時間、組構成、得点は匿名の参加番号で記録します。</p>
 <div id="roomTerms"></div>
 </section>
 <section class="panel entry"><h2>${demo?'参加の確認':'ルームに参加'}</h2>
 ${demo?'':field('room','ルームコード')+field('ticket','個別参加券')+'<p id="entryStatus" role="status"></p>'}
 <label class="check" for="agree"><input type="checkbox" id="agree">説明を読み、${demo?'デモの利用':'参加'}に同意します</label>
 ${btn('enter','同意して練習を始める')}${btn('no','同意せず終了')}</section></div>`;
 if(!demo){
  const room=$('room'),ticket=$('ticket'),agree=$('agree'),status=$('entryStatus');
  room.value=invitedRoom;
  let pending,version=0;
  function lookup(){
   const current=++version;
   clearTimeout(pending);agree.checked=false;agree.disabled=true;$('enter').disabled=true;
   $('roomTerms').replaceChildren();$('roundCount').textContent='';status.textContent='';
   const code=room.value.trim().toUpperCase(),pass=ticket.value.trim();
   if(!code || !pass)return;
   pending=setTimeout(async()=>{
    if(!room.isConnected)return;
    try{
     const info=await api('entry',{code,ticket:pass});
     if(version!==current||!room.isConnected)return;
     mode=info.mode;$('roundCount').textContent=info.rounds+' 回';
     if(mode==='formal')$('roomTerms').innerHTML='<details open><summary>責任者・倫理審査・報酬・連絡先</summary><dl class="terms">'+Object.entries(terms).map(([k,v])=>'<div><dt>'+v+'</dt><dd>'+esc(info.terms[k]||'承認・設定待ち')+'</dd></div>').join('')+'</dl></details>';
     status.textContent='';agree.disabled=false;
    }catch(e){if(version===current && room.isConnected)status.textContent=e.message}
   },250);
  }
  room.oninput=ticket.oninput=lookup;
  ticket.onblur=()=>{if(agree.disabled)lookup()};
  lookup();
 }
 $('enter').disabled=true;$('agree').onchange=()=>{$('enter').disabled=!$('agree').checked};click('no',()=>end('参加を終了しました'));
 click('enter',async()=>{
  if(!$('agree').checked)return;
  const controls=view.querySelectorAll('.entry input, #no');
  for(const control of controls)control.disabled=true;
  try{
   let code,ticket;
   if(demo){
    const room=await api('demo',{agree:true});
    code=room.code;ticket=room.tickets[0];
   }else{
    code=$('room').value.trim().toUpperCase();ticket=$('ticket').value.trim();
   }
   const joined=await api('join',{code,ticket,agree:true});
   Object.assign(session,{code,key:joined.token,mode});save();
   view.innerHTML='<p role="status">練習を読み込んでいます…</p>';
   await refresh();
  }finally{for(const control of controls)control.disabled=false}
 });
}
function amountPicker(value=null,locked=false){
 choices=value;
 $('picker').innerHTML=Array.from({length:21},(_,v)=>'<button aria-pressed="'+(v===value)+'" value="'+v+'"'+(locked?' disabled':'')+'>'+v+'</button>').join('');
 if($('send'))$('send').disabled=value===null||locked;
 if(locked)return;
 $('picker').onclick=e=>{if(e.target.tagName!=='BUTTON')return;choices=Number(e.target.value);for(const b of $('picker').children)b.setAttribute('aria-pressed',Number(b.value)===choices);$('send').disabled=false};
}
function points(value,missing='未確定'){
 return value==null?missing:`${value}<small> 点</small>`;
}
function feedback(s){
 const f=s.feedback;
 if(!f)return '';
 const ranked=Object.entries(f.members).sort(([id,a],[other,b])=>(b??-1)-(a??-1)||id.localeCompare(other));
 const rows=ranked.map(([id,value])=>{
  const mine=id===f.ownLabel;
  return `<li class="member-row${mine?' mine':''}">
   <span class="member-id">${esc(id)}${mine?' <b>あなた</b>':''}</span>
   <span class="bar-track" aria-hidden="true">${value==null?'':`<i style="width:${value*5}%"></i>`}</span>
   <strong>${points(value,'欠測')}</strong></li>`;
 }).join('');
 return `<section class="round-results" aria-label="第${s.previous}回の結果">
  <div class="result-heading"><h2>第${s.previous}回の結果</h2></div>
  <div class="result-columns"><div class="result-score">
   <dl><dt>あなたの得点</dt><dd>${points(f.score)}</dd></dl>
   <div class="score-detail"><span>あなたの拠出</span><strong>${points(f.own,'欠測')}</strong></div>
   ${f.score==null?'<p class="score-formula">組内に未回答があります。</p>':`<p class="score-formula">20 − ${f.own} ＋ 0.4 × ${f.total} ＝ ${f.score}</p>`}
  </div><div class="group-result"><h3>組の拠出</h3>
   <dl class="group-stats"><div><dt>合計</dt><dd>${points(f.total)}</dd></div><div><dt>平均</dt><dd>${points(f.mean)}</dd></div></dl>
   <ul class="member-chart" aria-label="匿名ID別の拠出">${rows}</ul>
  </div></div><section id="personalHistory" class="personal-history"><h3 id="historyTitle">自分の記録</h3><div class="history-content" role="region" tabindex="0" aria-labelledby="historyTitle"></div></section></section>`;
}
async function bindHistory(s){
 const panel=$('personalHistory');
 if(!panel)return;
 const content=panel.querySelector('.history-content');
  try{
   const after=ownHistory.at(-1)?.round||0;
   if(after+1===s.previous && s.feedback){
    ownHistory.push({round:s.previous,own:s.feedback.own,score:s.feedback.score});
   }else if(after<s.previous){
    content.textContent='読み込み中…';
    const rows=await api('personalHistory',{after});
    if(!panel.isConnected)return;
    ownHistory.push(...rows);
   }
   const rows=ownHistory.filter(r=>r.round<=s.previous).reverse();
   content.innerHTML='<table aria-labelledby="historyTitle"><thead><tr><th scope="col">回</th><th scope="col">あなたの拠出</th><th scope="col">得点</th></tr></thead><tbody>'+
    rows.map(r=>`<tr><th scope="row">${r.round}</th><td>${points(r.own,'欠測')}</td><td>${points(r.score)}</td></tr>`).join('')+'</tbody></table>';
  }catch{
   if(!panel.isConnected)return;
   content.innerHTML='<button type="button">もう一度試す</button>';
   content.firstElementChild.onclick=()=>bindHistory(s);
  }
}
function roundStrip(s){
 const steps=Array.from({length:s.rounds},(_,i)=>{
  const n=i+1,done=n<s.round||(n===s.round&&s.phase==='done');
  return `<li class="round-step${done?' done':''}"${n===s.round&&!done?' aria-current="step"':''}><span>${n}</span></li>`;
 }).join('');
 return `<ol class="round-strip" aria-label="ラウンドの進行">${steps}</ol>`;
}
function confirmAction(title,detail,label){
 const dialog=$('confirmation');
 $('confirmTitle').textContent=title;$('confirmDetail').textContent=detail;$('confirmAction').textContent=label;
 dialog.returnValue='';dialog.showModal();
 return new Promise(resolve=>dialog.addEventListener('close',()=>resolve(dialog.returnValue==='confirm'),{once:true}));
}
function poll(){
 if(watching && !activeRead)void refresh();
}
function timeLeft(s){
 return s.paused?s.remaining*1000:Math.max(0,clockEnd-performance.now());
}
function clockMarkup(s){
 if(s.phase!=='open'&&s.phase!=='feedback')return '';
 const label=s.phase==='open'?'回答締切まで':s.round===s.rounds?'終了まで':'次のラウンドまで';
 const seconds=timeLeft(s)/1000;
 return `<span class="round-clock"><span id="clockLabel">${label}</span> <strong role="timer" aria-labelledby="clockLabel" id="clockValue">${Math.ceil(seconds)} 秒</strong><progress id="clockBar" max="10" value="${seconds}" aria-labelledby="clockLabel"></progress></span>`;
}
function tickClock(s){
 clearTimeout(clockTick);
 if(s.phase!=='open'&&s.phase!=='feedback')return;
 const ms=timeLeft(s),seconds=Math.ceil(ms/1000),value=$('clockValue');
 if(value && value.textContent!==seconds+' 秒')value.textContent=seconds+' 秒';
 const bar=$('clockBar');
 if(bar)bar.value=ms/1000;
 if(!s.paused && ms>0)clockTick=setTimeout(()=>tickClock(s),Math.min(ms+5,125));
 if(!ms && s.phase==='open'){
  for(const el of view.querySelectorAll('#picker button,#send'))el.disabled=true;
 }
}
window.addEventListener('online',poll);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll()});
async function refresh(){
 watching=true;clearTimeout(timer);
 activeRead?.abort();
 const request=new AbortController();
 activeRead=request;
 const timeout=setTimeout(()=>request.abort(),10000);
 let delay=1800;
 try{
  const {serverTime,monitor:groups,...s}=await api(teacher?'host':'state',demoOverview?{monitor:true}:{},request.signal);
  if(activeRead!==request)return;
  clockEnd=s.deadline==null?null:performance.now()+(s.deadline-serverTime)*1000;
  if(connectionError && err.textContent===connectionError)err.textContent='';
  connectionError='';
  if(JSON.stringify(s)!==JSON.stringify(last)){
   if(demo && last && s.phase!==last.phase && $('confirmation').open)$('confirmation').close();
   if(!teacher)student(s);
   else{
    if(!last || s.rev!==last.rev)hostRoom(s);
    updateHostCounts(s);
   }
   last=s;
  }
  if(groups && (teacher||demoOverview)){
   if(!monitor){
    const {createTeacherDashboard}=await import('./dashboard.js');
    if(activeRead!==request)return;
    monitor=createTeacherDashboard(n=>api('roundResults',{round:n}),esc);
   }
   monitor.update(groups,teacher?s:s.counts);
  }
  tickClock(s);
  if(s.phase==='done')watching=false;
 }catch(e){
  if(activeRead!==request)return;
  if(e.status===403){end(e.message,location.pathname,'入口に戻る');return}
  connectionError='接続を確認しています…';err.textContent=connectionError;
  delay=3500;
 }finally{
  clearTimeout(timeout);
  if(activeRead===request){
   activeRead=null;
   if(watching){
    let next=(document.hidden?10000:delay)+Math.random()*400;
    if(!connectionError && !document.hidden && clockEnd!==null){
     next=Math.min(next,Math.max(0,clockEnd-performance.now())+100+Math.random()*200);
    }
    timer=setTimeout(poll,next);
   }
  }
 }
}
function preparation(s){
 if(s.stage==='practice')return '<h1>練習</h1><p>20点のうち、何点を組に拠出しますか？ 残した点と、5人の拠出合計の0.4倍があなたの得点です。</p><p>練習では、他の4人の拠出合計を16点とします。練習の得点は本実験に含めません。</p><div class="grid" role="group" aria-label="練習の拠出点" id="picker"></div>'+btn('send','練習の結果を見る');
 if(s.stage==='quiz')return `<h1>理解問題</h1>
 <p>練習では、あなたの拠出は${s.practice.own}点、他の4人の拠出は合計${s.practice.others}点でした。あなたの得点は 20 − ${s.practice.own} ＋ 0.4 × ${s.practice.own+s.practice.others} ＝ ${s.practice.score} 点です。</p>
 <form>
 ${s.quizCases.map(({own,others},i)=>field('q'+(i+1),`あなたの拠出額は${own}点、他の4人の拠出額は合わせて${others}点です。この回のあなたの得点は何点ですか？`,'number',true)).join('')}
 <button type="submit" id="checkQuiz">回答を確認</button></form>
 ${demo?btn('skipQuiz','理解問題をスキップする'):''}`;
 return `<h1>事前の選択</h1><form>
 ${s.single?scoreSelect('pre','1回だけプレイするとしたら、あなたは何点拠出しますか？'):''}
 ${s.conditional?'<fieldset><legend>他の4人の平均拠出額が次の値なら、あなたは何点拠出しますか？</legend>'+Array.from({length:11},(_,i)=>scoreSelect('c'+i,'平均 '+2*i+' 点')).join('')+'</fieldset>':''}
 <button type="submit" id="ready">回答を確定</button></form>`;
}
function demoToolbar(s){
 const finished=s.phase==='done';
 const switchScreen=demoOverview?'学生画面':'教員画面';
 let step;
 if(s.phase==='lobby')step=[s.ready?'next':'demoSkip','確認して開始'];
 else if(s.phase==='open')step=[s.submitted?'next':'demoSkip','この回を締め切る'];
 else step=['next',s.round===s.rounds?'実験終了':'次のラウンドへ'];
 return `<section class="demo-controls" aria-label="デモ操作">
  <div class="demo-options"><strong>${demoOverview?'教員':'参加者'}</strong><button class="secondary" id="switchDemo" aria-label="${switchScreen}を見る">${switchScreen}<span class="demo-full-label">を見る</span></button>${demoOverview?dashboardButton:''}</div>
  <div class="demo-actions">${finished?btn('restartDemo','やり直す'):
   `<button class="secondary" id="demoPause">${s.paused?'再開':'一時停止'}</button>
   <button id="${step[0]}"${s.paused?' disabled':''}>${step[1]}</button>
   <button class="end-action" id="demoEnd">実験を終了</button>`}</div></section>`;
}
function bindDemoControls(s){
 const command=async op=>{await api(op,{rev:s.rev});await refresh()};
 click('switchDemo',async()=>{demoOverview=!demoOverview;if(!demoOverview)monitor?.hide();student(s);await refresh()});
 if(s.phase==='done'){
  click('restartDemo',()=>{sessionStorage.removeItem(storeKey);location.reload()});
  return;
 }
 click('demoPause',()=>command(s.paused?'demoResume':'demoPause'));
 if($('next'))click('next',()=>command('demoNext'));
 if($('demoSkip'))click('demoSkip',async()=>{
  if(s.phase==='open'&&!await confirmAction('この回を締め切る','あなたの拠出は欠測として記録されます。','この回を締め切る'))return;
  await command('demoSkip');
 });
 click('demoEnd',async()=>{
  const detail=s.phase==='open'?'現在の回を締め切ります。未回答の拠出は欠測になります。':'このデモの進行を終了します。';
  if(await confirmAction('実験を終了',detail,'実験を終了'))await command('demoEnd');
 });
}
function sessionHeader(s){
 const title=s.phase==='done'?(demo?'デモが終了しました':'実験が終了しました'):`第 ${s.round} / ${s.rounds} 回`;
 const status=s.paused?'一時停止中':s.phase==='open'?(s.submitted?'送信済み':'回答受付中'):s.phase==='feedback'?'結果表示':'終了';
 return `<section class="session-overview"><div class="session-line"><h1>${title}</h1><div class="session-status"><span class="session-phase">${status}</span>${clockMarkup(s)}</div></div>
  ${s.round?roundStrip(s):''}</section>`;
}
function roundWorkspace(s){
 if(s.phase==='done' || s.phase==='feedback')return sessionHeader(s)+feedback(s);
 const decision=`<section class="panel decision"><h2>何点拠出しますか？</h2><div class="grid" role="group" aria-label="拠出点" id="picker"></div>
  ${s.submitted?'<p>送信済みです。締切までお待ちください。</p>':btn('send','選択を確定')}</section>`;
 return sessionHeader(s)+(s.round===9?'<p class="phase">メンバーを再編成しました。</p>':'')+
  `<div class="decision-workspace">${decision}${feedback(s)}</div>`;
}
function student(s){
 const stageKey=[s.phase,s.stage,s.ready,s.round,s.submitted].join('/');
 const oldWork=view.querySelector('[data-draft]');
 if(!draft||draft.key!==stageKey)draft={key:stageKey,fields:{},amount:null};
 else if(oldWork){
  for(const el of oldWork.querySelectorAll('form input, form select'))draft.fields[el.id]=el.value;
  if($('picker'))draft.amount=choices;
 }
 const focus=view.contains(document.activeElement)||document.activeElement===document.body;
 banner();if(demo)$('mode').hidden=true;
 $('participation').hidden=demo||s.phase==='done';
 if(!demo&&s.phase!=='done'&&location.hash==='#participation'){
  view.innerHTML='<section class="panel task"><h1>参加情報</h1><p>ルーム '+esc(session.code)+'</p><div class="dialog-actions"><a href="#">実験に戻る</a><button class="end-action" id="leave">参加を中止する</button></div></section>';
  click('leave',async()=>{
   if(!await confirmAction('参加を中止しますか？','この参加券で実験に戻ることはできません。','参加を中止する'))return;
   await api('leave');history.replaceState(null,'',location.pathname+location.search);end('参加を終了しました');
  });
  view.querySelector('h1').tabIndex=-1;view.querySelector('h1').focus();
  return;
 }
 let body;
 if(demo&&demoOverview){
  const names={practice:'練習',quiz:'理解問題',pre:'事前の選択'};
  const phase={lobby:'開始待ち',open:'回答受付中',feedback:'結果表示',done:'終了'};
  const title=s.paused?'一時停止中':names[s.stage]||phase[s.phase];
  body=`<section class="panel demo-monitor"><h1>教員画面</h1><p class="session-line">${s.round?'第 '+s.round+' / '+s.rounds+' 回 · ':''}${title}${clockMarkup(s)}</p>
   ${s.round?roundStrip(s):''}<dl class="metrics">${[['参加者',s.counts.joined],['準備完了',s.counts.ready],['提出済み',s.counts.submitted]].map(([k,v])=>`<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl></section>`;
 }else if(s.phase==='done')body=roundWorkspace(s);
 else if(!s.ready)body='<section class="panel task" data-draft>'+preparation(s)+'</section>';
 else if(s.phase==='lobby')body='<section class="panel task"><h1>'+(demo?'準備完了':'本実験の開始をお待ちください')+'</h1></section>';
 else body='<div data-draft>'+roundWorkspace(s)+'</div>';
 view.innerHTML=(demo?demoToolbar(s):'')+body;
 if(demo)bindDemoControls(s);
 void bindHistory(s);
 if(focus){
  const heading=view.querySelector('h1');heading.tabIndex=-1;heading.focus({preventScroll:true});
 }
 const current=view.querySelector('[aria-current="step"]');
 if(current){
  const strip=current.parentElement;
  const offset=current.getBoundingClientRect().left-strip.getBoundingClientRect().left;
  if(offset<0||offset+current.offsetWidth>strip.clientWidth)strip.scrollLeft+=offset-strip.clientWidth/2+current.offsetWidth/2;
 }
 for(const [id,value] of Object.entries(draft.fields))if($(id))$(id).value=value;
 if($('checkQuiz')){
  const submit=async quiz=>{await api('quiz',{quiz});await refresh()};
  click('checkQuiz',()=>submit(s.quizCases.map((_,i)=>$('q'+(i+1)).valueAsNumber)));
  if($('skipQuiz'))click('skipQuiz',()=>submit(null));
 }
 if($('ready'))click('ready',async()=>{
  const number=id=>Number($(id).value);
  await api('ready',{pre:s.single?number('pre'):null,curve:s.conditional?Array.from({length:11},(_,i)=>number('c'+i)):null});
  await refresh();
 });
 if($('picker')){
  amountPicker(s.submitted?s.submittedValue:draft.amount,s.submitted||s.paused);
  if($('send'))click('send',async()=>{
   if(s.stage==='practice')await api('practiceRound',{value:choices});
   else await api('vote',{round:s.round,value:choices});
   await refresh();
  });
 }
 if(s.paused){
  for(const el of view.querySelectorAll('[data-draft] button,[data-draft] input,[data-draft] select'))el.disabled=true;
 }
}
window.addEventListener('hashchange',()=>{if(!teacher&&!demo&&last)student(last)});
function hostSetup(){
 banner();view.innerHTML='<h1>教員コンソール</h1><div class="columns"><section class="panel"><h2>実験ルームを作成</h2><div class="form-grid">'+field('key','教員キー','password')+select('kind','用途',[['practice','予備実験用'],['formal','研究用（承認必須）']])+select('size','定員',[150,30,60,90,120].map(v=>[v,v]))+select('rounds','ラウンド数',Array.from({length:24},(_,i)=>[24-i,24-i]))+select('arms','割付（暫定）',['ABC','AAA','BBB','CCC'].map(v=>[v,v]))+select('window','層別集計期間（暫定）',[[6,'R1–6'],[8,'R1–8']])+'</div><h3>事前測定</h3><label><input type="checkbox" id="single" checked> 単発拠出</label><label><input type="checkbox" id="conditional" checked> 条件付き拠出表</label><p><a href="/settings" target="_blank">暫定設定・決定待ち事項</a></p>'+btn('create','ルームを作成')+'</section><section class="panel entry"><h2>既存ルームに戻る</h2><p>作成時と同じ教員キーと用途を選んでください。</p>'+field('existing','既存ルームコード')+btn('reopen','再入室')+'</section></div>';
 const auth=()=>{mode=$('kind').value;Object.assign(session,{mode,key:$('key').value})};
 click('create',async()=>{auth();const j=await api('create',{size:+$('size').value,rounds:+$('rounds').value,arms:$('arms').value,window:+$('window').value,single:$('single').checked,conditional:$('conditional').checked});Object.assign(session,j);save();await refresh()});
 click('reopen',async()=>{auth();session.code=$('existing').value.trim().toUpperCase();delete session.tickets;await api('host');save();await refresh()})
}
function updateHostCounts(s){
 $('joinedCount').textContent=s.joined+' / '+s.size;
 $('readyCount').textContent=s.ready;
 $('submittedCount').textContent=s.submitted;
 if($('advance'))$('advance').disabled=$('advance').hasAttribute('aria-busy')||s.paused||(s.phase==='lobby'&&s.ready!==s.size);
}
function hostRoom(s){
 banner();view.innerHTML='<div class="monitor-heading"><h1>ルーム '+esc(session.code)+'</h1>'+dashboardButton+'</div><dl class="metrics"><div><dt>入室者</dt><dd id="joinedCount"></dd></div><div><dt>準備完了</dt><dd id="readyCount"></dd></div><div><dt>回答数</dt><dd id="submittedCount"></dd></div></dl><section class="panel"><h2>ラウンド管理</h2><p class="phase session-line">第 '+s.round+' / '+s.rounds+' 回 ｜ '+({lobby:'開始待ち',open:'回答受付中',feedback:'結果確認',done:'実験終了'})[s.phase]+(s.paused?'（一時停止）':'')+clockMarkup(s)+'</p>'+
 (s.phase==='lobby'?'<button type="button" id="copyJoin">参加リンクをコピー</button> <span role="status" id="copyStatus"></span><input id="joinLink" aria-label="参加リンク" readonly hidden>':'')+
 (s.phase==='lobby'&&session.tickets?'<details><summary id="ticketsLabel">個別参加券（各1回限り）</summary><textarea aria-labelledby="ticketsLabel" readonly rows="6">'+session.tickets.join('\n')+'</textarea></details>':'')+
 (s.phase==='open'?btn('missing','この回を締め切る'):s.phase==='done'?'':btn('advance',s.phase==='lobby'?'確認して開始':s.round===s.rounds?'実験終了':'次のラウンドへ'))+(['open','feedback'].includes(s.phase)?btn('pause',s.paused?'再開':'一時停止'):'')+ '</section><footer class="tools">'+btn('export','研究データ JSON')+btn('exit','戻る')+'</footer>';
 if($('missing'))$('missing').disabled=s.paused;
 if($('copyJoin')){
  const link=$('joinLink'),status=$('copyStatus'),url=new URL('/',location.origin);
  url.searchParams.set('room',session.code);
  link.value=url.href;
  let clearFeedback;
  $('copyJoin').onclick=async()=>{
   clearTimeout(clearFeedback);
   try{
    await navigator.clipboard.writeText(link.value);
    link.hidden=true;status.textContent='コピーしました';
    clearFeedback=setTimeout(()=>{status.textContent=''},2500);
   }catch{link.hidden=false;link.focus();link.select();status.textContent='リンクを手動でコピーしてください'}
  };
 }
 for(const id of ['advance','missing','pause'])if($(id))click(id,async()=>{if(id==='missing'&&!confirm('未回答は欠測となり、該当組の得点は未確定になります。締め切りますか？'))return;await api(id==='pause'?(s.paused?'resume':'pause'):'advance',{rev:s.rev,missing:id==='missing'});await refresh()});
 click('export',async()=>{const data=await api('export'),url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=mode+'-'+session.code+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)});
 click('exit',()=>{sessionStorage.removeItem(storeKey);location.reload()})
}
(async()=>{if(session.code&&session.key)await refresh();else if(teacher)hostSetup();else await consent()})().catch(e=>{err.textContent=e.message;sessionStorage.removeItem(storeKey)});
