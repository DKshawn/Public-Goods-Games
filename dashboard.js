// The live roster and the round archive share the same anonymous seat representation.
export function createTeacherDashboard(loadRound,escape){
 const byId=id=>document.getElementById(id);
 const dialog=byId('dashboard'),roster=byId('groupMonitor');
 const liveGroup=byId('liveGroup'),groupSelect=byId('dashboardGroup'),roundSelect=byId('dashboardRound');
 const results=byId('dashboardResults');
 const archive=new Map(),rendered=new WeakMap();
 let live=null,counts=null,revision=0;
 const statuses={active:'提出済み',pending:'未回答',missing:'欠測',withdrawn:'参加中止'};

 function render(element,html){
  if(rendered.get(element)===html)return;
  element.innerHTML=html;
  rendered.set(element,html);
 }
 function options(select,labels){
  const chosen=select.value;
  render(select,labels.map(([value,label])=>`<option value="${value}">${label}</option>`).join(''));
  if(labels.some(([value])=>String(value)===chosen))select.value=chosen;
 }
 function table(headers,rows){
  return '<table><thead><tr>'+headers.map(h=>`<th scope="col">${h}</th>`).join('')+'</tr></thead><tbody>'+
   rows.map(([first,...cells])=>`<tr><th scope="row">${first}</th>${cells.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')+'</tbody></table>';
 }
 function seatsTable(seats){
  return table(['匿名ID','状態','拠出（点）','得点'],seats.map(p=>[escape(p.label),statuses[p.status],p.amount??'—',p.score??'—']));
 }
 function renderRoster(){
  if(live?.groups.length)render(byId('liveMembers'),seatsTable(live.groups[Number(liveGroup.value)-1]));
 }
 function metrics(pairs){
  render(byId('dashboardStats'),pairs.map(([k,v])=>`<div><dt>${k}</dt><dd>${v}</dd></div>`).join(''));
 }
 function renderDashboard(){
  if(!dialog.open||!live)return;
  if(!live.round){
   metrics([['入室者',counts.joined],['準備完了',counts.ready],['回答数',0]]);
   render(results,'<p>結果は各ラウンドの終了後に表示されます。</p>');
   return;
  }
  const snapshot=roundSelect.value==='live'?live:archive.get(Number(roundSelect.value));
  if(!snapshot){
   render(byId('dashboardStats'),'');
   return;
  }
  const all=groupSelect.value==='all';
  const groups=all?snapshot.groups:[snapshot.groups[Number(groupSelect.value)-1]];
  const rows=groups.map((group,i)=>{
   const submitted=group.filter(p=>p.amount!==null);
   const complete=submitted.length===group.length;
   const total=complete?submitted.reduce((sum,p)=>sum+p.amount,0):null;
   return [i+1,submitted.length+' / '+group.length,total??'—',complete?total/group.length:'—'];
  });
  const members=groups.flat();
  metrics([['回答数',members.filter(p=>p.amount!==null).length+' / '+members.length],
   [snapshot.settled?'欠測':'未回答',members.filter(p=>p.status===(snapshot.settled?'missing':'pending')).length],
   ['全員回答の組',groups.filter(g=>g.every(p=>p.amount!==null)).length+' / '+groups.length]]);
  render(results,all?table(['グループ','回答数','拠出合計（点）','平均（点）'],rows):seatsTable(groups[0]));
 }
 async function selectRound(){
  const version=++revision,n=Number(roundSelect.value);
  if(n && !archive.has(n)){
   render(byId('dashboardStats'),'');
   render(results,'<p>読み込み中…</p>');
   try{
    const snapshot=await loadRound(n);
    if(version!==revision)return;
    archive.set(n,snapshot);
   }catch{
    if(version===revision){
     render(results,'<button type="button">もう一度試す</button>');
     results.querySelector('button').onclick=selectRound;
    }
    return;
   }
  }
  renderDashboard();
 }
 function update(liveRound,roomCounts){
  live=liveRound;counts=roomCounts;
  const groups=live.groups.map((_,i)=>[i+1,i+1]);
  options(liveGroup,groups);
  roster.hidden=!groups.length;
  renderRoster();
  options(groupSelect,[['all','すべて'],...groups]);
  const latestClosed=live.settled?live.round:Math.max(0,live.round-1);
  const rounds=Array.from({length:latestClosed},(_,i)=>[latestClosed-i,'第 '+(latestClosed-i)+' 回']);
  options(roundSelect,[['live',live.round?'最新（第 '+live.round+' 回）':'開始待ち'],...rounds]);
  groupSelect.disabled=roundSelect.disabled=!groups.length;
  const trigger=byId('showDashboard');
  if(trigger){
   trigger.hidden=false;
   trigger.onclick=()=>{dialog.showModal();void selectRound()};
  }
  renderDashboard();
 }
 function hide(){
  revision++;live=null;counts=null;archive.clear();
  if(dialog.open)dialog.close();
  roster.hidden=true;
  for(const element of [liveGroup,groupSelect,roundSelect,byId('liveMembers'),byId('dashboardStats'),results])render(element,'');
 }
 liveGroup.onchange=renderRoster;
 groupSelect.onchange=renderDashboard;
 roundSelect.onchange=selectRound;
 dialog.onclose=()=>{revision++;byId('showDashboard')?.focus({preventScroll:true})};
 return {update,hide};
}
