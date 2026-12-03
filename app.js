'use strict';
const $=id=>document.getElementById(id), view=$('view'), err=$('error');
const teacher=location.pathname==='/teacher', demo=location.pathname==='/demo';
const storeKey='pg-v1'+location.pathname, session=JSON.parse(sessionStorage.getItem(storeKey)||'{}');
let mode=session.mode||(demo?'demo':'practice'), last='', choices=null, timer=null;
const save=()=>sessionStorage.setItem(storeKey,JSON.stringify(session));
const esc=v=>String(v??'未設定').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const btn=(id,label)=>'<button id="'+id+'">'+label+'</button>';
const field=(id,title,type='text')=>'<label>'+title+' <input id="'+id+'" type="'+type+'"></label>';
const select=(id,title,options)=>'<label>'+title+' <select id="'+id+'">'+options.map(([v,l])=>'<option value="'+v+'">'+l+'</option>').join('')+'</select></label>';
const scoreSelect=(id,title)=>select(id,title,[['','選択してください'],...Array.from({length:21},(_,n)=>[n,n])]);
function click(id,fn){
 const button=$(id);
 button.onclick=async()=>{
  err.textContent='';
  const original=button.textContent;
  button.disabled=true;
  button.setAttribute('aria-busy','true');
  button.textContent='処理中…';
  try{await fn()}catch(e){err.textContent=e.message;err.scrollIntoView({block:'nearest'})}
  finally{button.disabled=button.id==='enter' && !$('agree')?.checked;button.removeAttribute('aria-busy');button.textContent=original}
 };
}
const activeLink=document.querySelector('nav a[href="'+location.pathname+'"]');
if(activeLink)activeLink.setAttribute('aria-current','page');
function metrics(items){
 return '<dl class="metrics">'+items.map(([k,v])=>'<div><dt>'+k+'</dt><dd>'+esc(v)+'</dd></div>').join('')+'</dl>';
}
const terms={responsible:'研究責任者',ethics:'倫理審査',payment:'報酬・換算',contact:'問い合わせ',retention:'保管・利用期間',withdrawal:'撤回後の記録の取扱い'};

async function api(op,data={}){
 const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+(session.key||'')},body:JSON.stringify({mode,code:session.code,op,...data})});
 const j=await r.json();if(!r.ok)throw Error(j.error);return j;
}
function end(message){clearTimeout(timer);sessionStorage.removeItem(storeKey);view.innerHTML='<h1>'+message+'</h1><a href="/">参加者トップへ</a>'}
function banner(){document.body.dataset.mode=mode; $('mode').textContent=({demo:'デモ ｜ 架空のメンバーと練習',practice:'模擬ルーム ｜ 合成セッション専用',formal:'正式ルーム'})[mode]}
async function consent(){
 banner();
 view.innerHTML='<section class="panel" role="status">説明文書を読み込んでいます…</section>';
 const a=await api('info');
 view.innerHTML=`
 <section class="hero"><div><h1>${demo?'デモで体験する':'研究参加のご案内'}</h1>
 <p>${demo?'架空のメンバーと、拠出の選択から結果の確認まで体験できます。':'本研究は、グループの構成と公共財への拠出の関係を調べます。参加は任意です。'}</p>
 <div class="facts"><span>1組 <b>5</b> 人</span><span>各回 <b>20</b> 点</span><span>標準 <b>24</b> 回</span></div></div>
 <div class="coins" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></div></section>
 <div class="columns"><section class="panel reading"><h2>研究の説明</h2>
 <h3>進め方</h3><p>理解問題と事前課題の後、各回の拠出を選びます。途中でグループのメンバーが変わる場合があります。</p>
 <h3>負担と中止</h3><p>意思決定に疲労や心理的負担を感じることがあります。いつでも参加を中止できます。参加しないことで不利益はありません。</p>
 <h3>記録と取扱い</h3><p>同意後、匿名の参加番号に回答、所要時間、組構成、得点を記録します。各回終了後、同じ組に匿名の拠出額が表示されます。</p>
 <details><summary>責任者・倫理審査・報酬・連絡先</summary><dl class="terms">${Object.entries(terms).map(([k,v])=>'<div><dt>'+v+'</dt><dd>'+esc(a[k]||'承認・設定待ち')+'</dd></div>').join('')}</dl></details>
 <small>説明文書 ja-draft-1</small></section>
 <section class="panel entry"><h2>${demo?'デモへの参加':'ルームに参加'}</h2>
 ${!demo?select('kind','ルーム区分',[['practice','模擬'],['formal','正式']])+field('room','ルームコード')+field('ticket','個別参加券'): '<p>研究目的はグループ構成と拠出の関係を調べることです。このデモは合成セッション専用です。</p>'}
 <label class="check"><input type="checkbox" id="agree">説明を読み、${demo?'デモの利用':'参加'}に同意します</label>
 ${btn('enter','同意して進む')}${btn('no','同意せず終了')}</section></div>`;
 if(!demo){$('kind').value=mode;$('kind').onchange=()=>{mode=$('kind').value;consent().catch(e=>{view.textContent='説明文書を読み込めませんでした。';err.textContent=e.message})}}
 $('enter').disabled=true;$('agree').onchange=()=>{$('enter').disabled=!$('agree').checked};click('no',()=>end('参加を終了しました'));
 click('enter',async()=>{if(!$('agree').checked)return;let ticket;if(demo){const created=await api('demo',{agree:true});session.code=created.code;ticket=created.tickets[0]}else{session.code=$('room').value.trim().toUpperCase();ticket=$('ticket').value.trim()}
 const j=await api('join',{agree:true,ticket});Object.assign(session,{key:j.token,mode});save();await refresh()});
}
function amountPicker(){
 choices=null;
 $('picker').innerHTML=Array.from({length:21},(_,v)=>'<button aria-pressed="false" value="'+v+'">'+v+'</button>').join('');
 $('send').disabled=true;
 $('picker').onclick=e=>{if(e.target.tagName!=='BUTTON')return;choices=Number(e.target.value);for(const b of $('picker').children)b.setAttribute('aria-pressed',Number(b.value)===choices);$('send').disabled=false};
}
function feedback(s){const f=s.feedback;if(!f)return '';const val=v=>v??'未確定';
 return '<section class="results"><h2>第'+s.previous+'回の結果</h2><p>組の合計 '+val(f.total)+' ／ 平均 '+val(f.mean)+'<br>あなたの拠出 '+val(f.own)+' ／ あなたの得点 '+val(f.score)+'</p><table><tr><th>その回の匿名ID</th><th>拠出</th></tr>'+Object.entries(f.members).map(([id,v])=>'<tr><td>'+esc(id)+'</td><td>'+(v??'欠測')+'</td></tr>').join('')+'</table></section>'}
async function refresh(){
 clearTimeout(timer);const s=await api(teacher?'host':'state');
 if(JSON.stringify(s)!==last){last=JSON.stringify(s);if(teacher)hostRoom(s);else student(s)}
 timer=setTimeout(()=>refresh().catch(e=>{err.textContent=e.message;timer=setTimeout(refresh,2500)}),1800);
}
function student(s){
 banner();let body='';
 if(!s.ready){body='<h1>ルールの確認</h1><p>各回の得点＝20 − 自分の拠出 ＋ 組全員の拠出合計 × 0.4。点は繰り越しません。他の人の選択は締切後に表示します。</p>'+field('q1','全員が0点のとき、あなたの得点は？','number')+field('q2','あなたが0点、他の4人が合計20点のときは？','number')+(s.single?scoreSelect('pre','単発の選択：今1回だけなら何点拠出しますか？'):'')+(s.conditional?'<fieldset><legend>他の4人の平均に応じた、あなたの拠出</legend>'+Array.from({length:11},(_,i)=>scoreSelect('c'+i,'平均 '+2*i+' 点')).join('')+'</fieldset>':'')+btn('ready','回答を確定')}
 else{body='<h1>'+(s.phase==='lobby'?'開始をお待ちください':s.phase==='done'?'実験が終了しました':'第 '+s.round+' / '+s.rounds+' 回')+'</h1>'+(s.paused?'<p>一時停止中です。</p>':'')+(s.round===9?'<p>メンバーを再編成しました。</p>':'');
 if(s.phase==='open'&&!s.paused)body+=s.submitted?'<p>送信済みです。締切までお待ちください。</p>':'<h2>何点拠出しますか？</h2><div class="grid" role="group" aria-label="拠出点" id="picker"></div>'+btn('send','選択を確定');
 if(demo&&s.phase!=='done'&&(s.phase!=='open'||s.submitted))body+=btn('next','デモを進める');body+=feedback(s)}
 view.innerHTML='<section class="panel task">'+body+'<footer>'+btn('leave','参加を中止')+'</footer></section>';
 if($('ready'))click('ready',async()=>{const number=id=>$(id).value===''?null:Number($(id).value);await api('ready',{quiz:[number('q1'),number('q2')],pre:s.single?number('pre'):null,curve:s.conditional?Array.from({length:11},(_,i)=>number('c'+i)):null});await refresh()});
 if($('picker')){amountPicker();click('send',async()=>{await api('vote',{round:s.round,value:choices});await refresh()})}
 if($('next'))click('next',async()=>{await api('demoNext',{rev:s.rev});await refresh()});
 click('leave',async()=>{if(confirm('参加を中止しますか？')){await api('leave');end('参加を終了しました')}})
}
function hostSetup(){
 banner();view.innerHTML='<h1>教員コンソール</h1><div class="columns"><section class="panel"><h2>実験ルームを作成</h2><div class="form-grid">'+field('key','教員キー','password')+select('kind','区分',[['practice','合成セッション'],['formal','正式（承認必須）']])+select('size','定員',[150,30,60,90,120].map(v=>[v,v]))+select('rounds','ラウンド数',Array.from({length:24},(_,i)=>[24-i,24-i]))+select('arms','割付（暫定）',['ABC','AAA','BBB','CCC'].map(v=>[v,v]))+select('window','層別集計期間（暫定）',[[6,'R1–6'],[8,'R1–8']])+'</div><h3>事前測定</h3><label><input type="checkbox" id="single" checked> 単発拠出</label><label><input type="checkbox" id="conditional" checked> 条件付き拠出表</label><p><a href="/settings" target="_blank">暫定設定・決定待ち事項</a></p>'+btn('create','作成')+'</section><section class="panel entry"><h2>既存ルームに戻る</h2><p>設定した教員キーと区分を使って再入室します。</p>'+field('existing','既存ルームコード')+btn('reopen','再入室')+'</section></div>';
 const auth=()=>{mode=$('kind').value;Object.assign(session,{mode,key:$('key').value})};
 click('create',async()=>{auth();const j=await api('create',{size:+$('size').value,rounds:+$('rounds').value,arms:$('arms').value,window:+$('window').value,single:$('single').checked,conditional:$('conditional').checked});Object.assign(session,j);save();await refresh()});
 click('reopen',async()=>{auth();session.code=$('existing').value.trim().toUpperCase();delete session.tickets;await api('host');save();await refresh()})
}
function hostRoom(s){
 banner();view.innerHTML='<h1>ルーム '+esc(session.code)+'</h1>'+metrics([['参加者',s.joined+' / '+s.size],['準備完了',s.ready],['提出済み',s.submitted]])+'<section class="panel"><h2>ラウンド管理</h2><p class="phase">第 '+s.round+' / '+s.rounds+' 回 ｜ '+({lobby:'待機',open:'受付中',feedback:'結果表示',done:'終了'})[s.phase]+(s.paused?'（一時停止）':'')+'</p>'+
 (s.phase==='lobby'&&session.tickets?'<details><summary>個別参加券（各1回限り）</summary><textarea readonly rows="6">'+session.tickets.join('\n')+'</textarea></details>':'')+
 (s.phase!=='done'?btn('advance',({lobby:'開始',open:'締切・結果を表示',feedback:'次へ'})[s.phase]):'')+(s.phase==='open'?btn('missing','未回答を欠測として締切'):'')+(['open','feedback'].includes(s.phase)?btn('pause',s.paused?'再開':'一時停止'):'')+ '</section><footer class="tools">'+btn('export','匿名データを保存')+btn('exit','管理画面を閉じる')+'</footer>';
 if($('advance'))$('advance').disabled=s.paused||(s.phase==='lobby'&&s.ready!==s.size)||(s.phase==='open'&&s.submitted!==s.size);
 if($('missing'))$('missing').disabled=s.paused;
 for(const id of ['advance','missing','pause'])if($(id))click(id,async()=>{if(id==='missing'&&!confirm('未回答は欠測となり、該当組の得点は未確定になります。締め切りますか？'))return;await api(id==='pause'?(s.paused?'resume':'pause'):'advance',{rev:s.rev,missing:id==='missing'});await refresh()});
 click('export',async()=>{const data=await api('export'),url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=mode+'-'+session.code+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)});
 click('exit',()=>{sessionStorage.removeItem(storeKey);location.reload()})
}
(async()=>{if(session.code&&session.key)await refresh();else if(teacher)hostSetup();else await consent()})().catch(e=>{err.textContent=e.message;sessionStorage.removeItem(storeKey)});
