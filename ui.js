'use strict';
const $=id=>document.getElementById(id), app=$('app');
const names=['水豚','海豹','企鹅','狐狸','黑猫','兔子'], seats=[0,1,2,3,4,5];
const esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const face=(i,cls='')=>'<span class="face '+cls+'">'+animal(i)+'</span>';
const star='<svg class="star" viewBox="0 0 24 24" aria-hidden="true"><path d="M10 1h4v6h3v3h6v4h-6v3h-3v6h-4v-6H7v-3H1v-4h6V7h3z" fill="currentColor"/></svg>';
const ico=(p)=>'<svg width="20" height="20" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2" fill="none" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="'+p+'"/></svg>';
const copyIcon=ico("M9 8h11v13H9z M5 16H3V3h11v2");
let state=null,stamp='',mode=1,asWatch=false,model='',tab='create',timer,busy=false,until=0,polling=false,epoch=0,toastTimer;
let invite=(new URLSearchParams(location.search).get('room')||'').trim().toUpperCase().slice(0,6);
let draft='',choice=null,favorite=null,reason='',addrIndex=0;
let saved=null;
try { saved=JSON.parse(sessionStorage.getItem('table-session')); }catch{}
function toast(msg){$('toast').textContent=msg;$('toast').classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.remove('show'),3400)}
function modal(body,confirmText,onYes){
  $('contents').innerHTML=body+(onYes?'<button id="yes" class="outline danger">'+confirmText+'</button>':'');
  if(onYes)$('yes').onclick=()=>{$('dialog').close();onYes()};
  $('close').textContent=onYes?'取消':'知道了';$('dialog').showModal();
}
$('close').onclick=()=>$('dialog').close();
$('help').onclick=()=>modal(`<h2>别让全桌认出你</h2>
<h3>① 随机入座</h3><p>一桌六个匿名头像。单人局里只有你是真人，双人局里还有一位朋友。先记住自己的头像。</p>
<h3>② 连聊两轮</h3><p>每轮有 90 秒，每人回答一句，所有人交卷后随机排序亮相。没交卷会显示「本轮沉默」。别把真名和隐私写进去。</p>
<h3>③ 投出最像真人的那位</h3><p>75 秒内每人一票，不能投自己。单人局把票引向对手，双人局还可以猜朋友是谁。票数最高者出局，同票随机抽一位。真人留在桌上就赢，双人分别计胜负。</p>
<h3>观众也有事做</h3><p>竞猜谁会出局，再给你心中的最佳演员送一星。观众不影响玩家票数。</p>
<p class="note">默认对手使用规则和预写台词。房主可在电脑上接入本地模型。投票理由是游戏短评。</p>`);
function reset(){
  epoch++;saved=null;state=null;stamp='';clearTimeout(timer);$('net').textContent='';
  try{sessionStorage.removeItem('table-session');history.replaceState({},'',location.pathname)}catch{}
  $('leave').hidden=true; invite='';mode=1;asWatch=false;addrIndex=0;home('create')
}
$('leave').onclick=()=>{
  const host=state?.host;
  modal('<h2>'+(host?'解散本桌？':'离开本桌？')+'</h2><p>'+(host?'所有玩家都会退出。服务器会清除房间里的发言。':'离开后，这个座位将被释放。')+'</p>',host?'确认解散':'确认离开',()=>act('leave'))
};
async function api(body){
  const ctrl=new AbortController(),to=setTimeout(()=>ctrl.abort(),7000);
  try{
    const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal:ctrl.signal});
    const data=await r.json();
    if(!r.ok||data.error){const err=new Error(data.error||'连接出错');err.game=true;throw err}
    return data;
  }finally{clearTimeout(to)}
}
function signin(data){
  saved={code:data.code,token:data.token};
  try{sessionStorage.setItem('table-session',JSON.stringify(saved));history.replaceState({},'',location.pathname)}catch{}
}
function fail(e){
  if(e.game && /房间不存在|座位已失效/.test(e.message)&&saved){reset();if($('dialog').open)$('dialog').close()}
  if(!e.game&&saved){$('net').textContent='正在重连…';return}
  toast(e.game?e.message:'连不上房主，请检查网络和启动窗口')
}
async function act(op, extra={}){
  if(busy)return;
  busy=true;epoch++;app.setAttribute('aria-busy','true');
  try{
    const d=await api({...(saved||{}),op,serial:state?.serial,...extra});
    if(op==='leave'){reset();return}
    signin(d);receive(d)
  }catch(e){fail(e)}
  finally{busy=false;app.removeAttribute('aria-busy');schedule()}
}
function schedule(){ clearTimeout(timer); if(saved)timer=setTimeout(poll,1100) }
async function poll(){
  if(!saved)return;
  if(polling||busy){schedule();return}
  const v=epoch;polling=true;
  try{const d=await api({...saved,op:'state'});if(epoch===v)receive(d)}
  catch(e){if(epoch===v)fail(e)}
  finally{polling=false;schedule()}
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden && saved)poll()});
function receive(s){
  $('net').textContent='';
  $('leave').hidden=!(s.host||s.watch||s.stage==='lobby'||s.stage==='end');
  $('leave').textContent=s.host?'解散':'离开';
  if(state?.serial!==s.serial){draft='';reason='';choice=null;favorite=null;}
  state=s;
  until=Date.now()+s.remaining*1000;
  const key=[s.code,s.serial,s.sent,s.stage==='lobby'?[s.n,s.observers,s.online]:s.sent?s.busy:''].join('-');
  if(key!==stamp){
    stamp=key;
    if(s.stage==='lobby')lobby();
    else if(s.stage==='end')outcome();
    else play();
    window.scrollTo(0,0)
  }
  clock()
}
function clock(){
  if(!$('clock'))return;
  const left=Math.max(0,Math.ceil((until-Date.now())/1000));
  $('clock').textContent=left+'s';$('clock').classList.toggle('low',left<=10)
}
setInterval(clock,250);
function modelText(m){return m?'本地模型 · '+esc(m):'规则模拟 · 无需模型'}
function table(){
  return `<div class="art" aria-hidden="true"><div class="rim"><div class="felt"></div></div>
    <div class="deck"><i></i><b>?</b></div>
    ${seats.map((i)=>'<div class="guest g'+i+'">'+face(i)+'</div>').join('')}
    <div class="bubble b1">我投黑猫！</div><div class="bubble b2">啊？</div>
    <span class="shine s1">${star}</span><span class="shine s2">${star}</span><span class="shine s3">${star}</span></div>`
}
function home(which){
  tab=which;
  app.innerHTML=`<div class="front"><section class="poster"><h1>全桌只有我<span>是真人</span></h1>
  <p>六个座位，两轮发言。你能骗过全桌吗？</p>${table()}</section>
  <section class="paper box"><div class="tabs"><button id="createTab" class="${tab==='create'?'on':''}">创建房间</button><button id="joinTab" class="${tab==='join'?'on':''}">加入房间</button></div>
  <div id="options"></div><div id="engine" class="note center">${modelText(model)}</div></section></div>`;
  $('createTab').onclick=()=>home('create');$('joinTab').onclick=()=>home('join');options()
}
function options(){
  const create=tab==='create';
  const opts=create?[
    ['单人潜伏','你和 5 个电脑玩家，活到最后就赢。'],
    ['双人暗战','你和朋友各自伪装，互猜身份。']
  ]:[['坐上牌桌','和房主一起玩双人暗战。'],['围观竞猜','猜出局者，给最佳演员送星。']];
  const selected=create?mode-1:+asWatch;
  $('options').innerHTML=`<form id="entry">${create?'<h2>今天怎么玩？</h2>':'<label class="keylabel" for="code">六位房间码</label><input id="code" maxlength="6" autocomplete="off" autocapitalize="characters" placeholder="输入房间码" required value="'+esc(invite)+'">'}
    <div class="picks">${opts.map(([h,t],i)=>`<button type="button" id="opt${i}" class="pick ${selected===i?'sel':''}" aria-pressed="${selected===i}"><span class="opticon">${i===0?face(0):create?face(4):face(5)}</span><span><b>${h}</b><small>${t}</small></span><i></i></button>`).join('')}</div>
    <button class="primary" id="enter">${create?'开一桌':asWatch?'进入观众席':'加入游戏'}</button></form>`;
  [0,1].forEach(i=>$('opt'+i).onclick=()=>{if(create)mode=i+1;else asWatch=!!i;options();$('opt'+i).focus()});
  if(!create)$('code').oninput=e=>{invite=e.target.value.toUpperCase();e.target.value=invite};
  $('entry').onsubmit=e=>{e.preventDefault();if(create)act('create',{mode});else{invite=$('code').value.trim().toUpperCase();if(invite.length!==6)return toast('请输入六位房间码');act('join',{code:invite,watch:asWatch})}}
}
function shareUrl(){
  const onHost=['localhost','127.0.0.1','[::1]'].includes(location.hostname);
  const base=onHost&&state.addresses.length ? state.addresses[addrIndex]||state.addresses[0] : location.origin;
  return base+'/?room='+state.code+(state.mode===1||state.n===2?'&view=1':'')
}
async function copy(value){
  try{await navigator.clipboard.writeText(value);toast('已复制邀请链接');return}catch{}
  const el=document.createElement('textarea');el.value=value;document.body.appendChild(el);el.select();
  let ok=false;try{ok=document.execCommand('copy')}catch{}el.remove();
  if(ok)toast('已复制邀请链接');else modal('<h2>长按复制链接</h2><p class="url">'+esc(value)+'</p>')
}
function lobby(){
  const s=state,ready=s.n===s.mode&&s.online===s.mode;
  const localOnly=shareUrl().includes('://127.0.0.1')||shareUrl().includes('://localhost');
  app.innerHTML=`<section class="paper lobby center"><div class="cap">${star} ${s.mode===1?'单人潜伏':'双人暗战'} · ${s.host?'房主':s.watch?'观众':'玩家'} ${star}</div>
    <h2>${ready?'人齐了，准备入座！':s.n<s.mode?'还差一位朋友':'等待玩家重新连接'}</h2>
    <div class="rowfaces">${seats.map(i=>face(i)).join('')}</div>
    <div class="counts">真人 ${s.n} / ${s.mode}　·　电脑 ${6-s.mode}　·　观众 ${s.observers}</div>
    <div class="roomtag"><small>房间码</small><strong>${s.code}</strong><button id="copy" class="outline">${copyIcon} 复制邀请</button></div>
    <p class="url" id="url">${esc(shareUrl())}</p>
    ${s.host&&s.addresses.length>1?'<button id="nextip" class="link">切换网卡地址</button>':''}
    <p class="note">${localOnly?'当前链接仅限本机。局域网联机请用 LAN 启动脚本。':s.host?(s.mode===2&&!ready?'让朋友用同一局域网里的手机打开邀请链接，选择「坐上牌桌」。':'可邀请朋友进观众席，竞猜谁会被投出局。'):'开局后头像随机分配，别告诉朋友你是谁。'}</p>
    ${s.host?'<button class="primary" id="start" '+(ready?'':'disabled')+'>'+(ready?'随机入座，开始游戏':'等待玩家加入…')+'</button>':'<div class="wait">等待房主开局…</div>'}
    <div class="note">${modelText(s.model)}</div></section>`;
  $('copy').onclick=()=>copy(shareUrl());
  if($('nextip'))$('nextip').onclick=()=>{addrIndex=(addrIndex+1)%s.addresses.length;lobby()};
  if($('start'))$('start').onclick=()=>act('start');
}
const myname=(i)=>names[i]+(state.me===i?'（我）':'');
function transcript(){
  return state.history.map((r,j)=>`<section class="paper record"><div class="cap">第 ${j+1} 轮 · 发言记录</div><h3>${esc(r.prompt)}</h3>
  <div class="lines">${r.order.map(i=>`<div class="line ${state.me===i?'mine':''}">${face(i)}<div><b>${myname(i)}</b><p>${esc(r.lines[i])}</p></div></div>`).join('')}</div></section>`).join('')
}
function play(){
  const s=state, vote=s.stage==='vote', step=vote?3:s.history.length+1;
  const descriptor=vote?(s.watch?'谁会被投出局？':s.mode===2?'你觉得谁是你的朋友？':'投谁，才能把嫌疑引开？'):s.prompt;
  let input;
  if(s.sent){
    input='<div class="wait">'+(vote?'选票已封好':'发言已封好')+'，'+(s.busy?'正在等本地模型…':'等大家交卷…')+'</div>';
  }else if(!vote){
    input=s.watch?'<div class="wait">等待六位玩家亮出发言…</div>':
    `<form id="say"><textarea id="words" rows="2" maxlength="60" placeholder="说点什么，别露馅…" aria-label="本轮发言" required>${esc(draft)}</textarea>
    <div class="sendrow"><small id="limit">${draft.length} / 60</small><button class="primary" id="send">提交发言</button></div></form>`
  }else{
    input=`<p class="sub">${s.watch?'竞猜不影响实际投票。':'票数最高的那一位将出局。'}</p><div class="ballots">${seats.map(i=>`<button data-pick="${i}" aria-pressed="false" ${s.me===i?'disabled':''}>${face(i)}${myname(i)}</button>`).join('')}</div>`+
    (s.watch?`<h3>把演技星送给谁？</h3><div class="ballots stars">${seats.map(i=>`<button data-star="${i}" aria-pressed="false">${star} ${names[i]}</button>`).join('')}</div>`:
      '<input id="why" maxlength="45" placeholder="说说投他的理由（选填）" aria-label="投票理由">')+
    '<button class="primary" id="vote" disabled>'+(s.watch?'提交竞猜':'确认投票')+'</button>';
  }
  app.innerHTML=`<div class="stage ${s.history.length?'withlog':''}">
  <section class="paper desk"><div class="hud"><span class="cap">房间 ${s.code}</span><span id="clock"></span></div>
  <div class="who">${s.watch?star:face(s.me)}<div><small>${s.watch?'观众席':'你的秘密身份'}</small><b>${s.watch?'围观竞猜':names[s.me]}</b></div>
  <div class="steps">${[1,2,3].map(i=>'<i class="'+(step===i?'now':step>i?'done':'')+'"></i>').join('')}</div></div>
  <div class="round">${vote?(s.watch?'观众竞猜':'最终投票'):'第 '+step+' / 2 轮'}</div><h2>${esc(descriptor)}</h2>
  ${step===2?'<p class="sub">第 1 轮已亮牌，可以接着大家的话聊。</p>':''}
  ${input}
  ${s.history.length?'<button class="link jump" id="jump">查看前面发言</button>':''}
  <div class="note smallnote">${modelText(s.model)}</div></section>
  ${s.history.length?'<div class="log" id="log">'+transcript()+'</div>':''}
  </div>`;
  if($('jump'))$('jump').onclick=()=>$('log').scrollIntoView({behavior:'smooth'});
  if($('say')){
    $('words').oninput=e=>{draft=e.target.value;$('limit').textContent=draft.length+' / 60'};
    $('say').onsubmit=e=>{e.preventDefault();draft=$('words').value;if(!draft.trim())return toast('先写一句话吧');act('submit',{text:draft})}
  }
  if($('vote')){
    function select(attr,isStar){
      const els=Array.from(app.querySelectorAll('[data-'+attr+']'));
      els.forEach(el=>{el.onclick=()=>{
        if(isStar)favorite=Number(el.dataset.star);else choice=Number(el.dataset.pick);
        els.forEach(x=>x.setAttribute('aria-pressed',x===el?'true':'false'));
        $('vote').disabled=choice===null||(s.watch&&favorite===null)
      }})
    }
    select('pick',false);select('star',true);
    $('vote').onclick=()=>act('submit',{target:choice,star:favorite,why:$('why')?.value||''})
  }
}
function outcome(){
  const s=state,r=s.result,out=r.out,me=s.me,picked=s.watch?s.guess:r.votes[me][0];
  const winner=s.watch?(picked==null?'身份揭晓':picked===out?'竞猜命中！':'猜错啦！'):out===me?'你被认出来了！':'你成功潜伏了！';
  const friend=r.humans.find(i=>i!==me);
  const extra=s.mode===2&&!s.watch?'你的朋友是'+names[friend]+'，'+(picked===friend?'你猜对了！':picked==null?'你没有投票。':'你投给了'+names[picked]+'。'):'';
  const tie=r.ties.length>1?'（'+r.ties.map(i=>names[i]).join('、')+'同票，随机抽签）':'';
  const identity=i=>r.humans.includes(i)?'真人':'电脑';
  const sources=s.model?'本地模型完成 '+s.used+' / '+s.total+' 次电脑发言与投票'+(s.used<s.total?'，其余使用规则模拟。':'。'):'本局电脑发言和投票均为规则模拟。';
  app.innerHTML=`<div class="report"><section class="paper center verdict">
    <div class="cap">${star} 第 ${s.game} 局 · 身份揭晓 ${star}</div>
    <h2>${winner}</h2><p><b>${myname(out)}</b> 以 ${r.counts[out]} 票出局，身份是${identity(out)}。${tie}</p>
    ${extra?'<p>'+extra+'</p>':''}
    <div class="scores">${seats.map(i=>`<div class="score ${r.humans.includes(i)?'human':''} ${i===out?'out':''}">${face(i)}<b>${myname(i)}</b><span>${identity(i)} · ${r.counts[i]} 票</span>${r.stars[i]?'<small>★ '+r.stars[i]+' 颗演技星</small>':''}</div>`).join('')}</div>
    ${s.host?'<button class="primary" id="again">回到房间，再来一局</button>':'<p class="note">等房主返回房间，即可再来一局。</p>'}
    </section><section class="paper explain"><h2>谁投了谁？</h2>
    ${seats.map(i=>`<div class="voter">${face(i)}<div><b>${myname(i)} ${r.votes[i][0]==null?'弃票':'投了 '+myname(r.votes[i][0])}</b> <small>${r.via[i]}</small><p>${esc(r.votes[i][1])}</p></div></div>`).join('')}
    <div class="note">${sources}</div></section><details><summary>回看两轮发言</summary>${transcript()}</details></div>`;
  if($('again'))$('again').onclick=()=>act('back')
}
async function init(){
  if(saved&&(!invite||invite===saved.code)){app.innerHTML='<div class="paper lobby center">正在回到座位…</div>';await poll();return}
  saved=null;
  asWatch=new URLSearchParams(location.search).get('view')==='1';
  home(invite?'join':'create');
  try{const res=await api({op:'info'});model=res.model;if($('engine'))$('engine').innerHTML=modelText(model)}
  catch{if($('engine'))$('engine').textContent='尚未连接房主，请检查启动窗口。'}
}
init();
