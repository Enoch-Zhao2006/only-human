'use strict';
const $=id=>document.getElementById(id), app=$('app');
const names=['水豚','海豹','企鹅','狐狸','黑猫','兔子'], seats=[0,1,2,3,4,5];
const esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const face=(i,cls='')=>'<span class="face '+cls+'">'+animal(i)+'</span>';
const star='<svg class="star" viewBox="0 0 24 24" aria-hidden="true"><path d="M10 1h4v4h2v3h7v4h-2v2h-3v4h2v5h-4v-2h-3v-2h-2v2H8v2H4v-5h2v-4H3v-2H1V8h7V5h2z" fill="currentColor"/></svg>';
const ico=(p)=>'<svg width="20" height="20" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2" fill="none" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="'+p+'"/></svg>';
const copyIcon=ico("M9 8h11v13H9z M5 16H3V3h11v2");
let state=null,stamp='',timer,busy=false,until=0,polling=false,epoch=0,toastTimer;
let draft='',choice=null,favorite=null,disconnected=0,role='play',saved=null;
const args=new URLSearchParams(location.hash.slice(1));
const invite=args.get('invite');
try{saved=JSON.parse(sessionStorage.getItem('table-session'))}catch{}
if(args.has('seat'))saved={token:args.get('seat')};
if(invite)saved=null;
let joining;
function joinId(){
  if(!joining){
    try{joining=JSON.parse(sessionStorage.getItem('table-joining'))}catch{}
    if(joining?.invite!==invite||!/^[a-f0-9]{32}$/.test(joining?.id)){
      const bytes=crypto.getRandomValues(new Uint8Array(16));
      joining={invite,id:Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('')};
    }
    try{sessionStorage.setItem('table-joining',JSON.stringify(joining))}catch{}
  }
  return joining.id
}
function poster(){
  return `<section class="poster"><div class="logo-en">★　ONLY HUMAN　★</div><h1>全桌只有我<span>是真人</span></h1>
  <p>六个座位，两轮发言。你能骗过全桌吗？</p>${table()}</section>`
}
function closed(message){
  epoch++;saved=null;state=null;stamp='';clearTimeout(timer);$('net').textContent='';
  if($('dialog').open)$('dialog').close();
  try{sessionStorage.removeItem('table-session');sessionStorage.removeItem('table-joining');history.replaceState({},'',location.pathname)}catch{}
  $('leave').hidden=true;
  app.innerHTML=`<div class="front">${poster()}<section class="paper box center"><h2>这桌已散场</h2>
  <p class="description">${esc(message)}</p><p class="note">房主可以回到桌面窗口重新开房。朋友请打开最新的邀请链接。</p></section></div>`
}
function toast(msg){$('toast').textContent=msg;$('toast').classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.remove('show'),3400)}
function modal(body,confirmText,onYes){
  $('contents').innerHTML=body+(onYes?'<button id="yes" class="outline danger">'+confirmText+'</button>':'');
  if(onYes)$('yes').onclick=()=>{$('dialog').close();onYes()};
  $('close').textContent=onYes?'取消':'知道了';$('dialog').showModal();
}
$('close').onclick=()=>{$('dialog').close();$('contents').replaceChildren()};
$('help').onclick=()=>modal(`<h2>别让全桌认出你</h2>
<h3>① 随机入座</h3><p>一桌六个匿名头像。单人局里只有你是真人，双人局里还有一位朋友。先记住自己的头像。</p>
<h3>② 连聊两轮</h3><p>每轮有 90 秒，每人回答一句，所有人交卷后随机排序亮相。没交卷会显示「本轮沉默」。别把真名和隐私写进去。</p>
<h3>③ 投出最像真人的那位</h3><p>75 秒内每人一票，不能投自己。单人局把票引向对手，双人局还可以猜朋友是谁。票数最高者出局，同票随机抽一位。真人留在桌上就赢，双人分别计胜负。</p>
<h3>观众也有事做</h3><p>竞猜谁会出局，再给你心中的最佳演员送一星。观众不影响玩家票数。</p>
<p class="note">默认对手使用规则和预写台词。房主可在电脑上接入本地模型。投票理由是游戏短评。</p>`);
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
  saved={token:data.token,nextToken:data.nextToken};
  try{sessionStorage.setItem('table-session',JSON.stringify(saved));sessionStorage.removeItem('table-joining');history.replaceState({},'',location.pathname)}catch{}
}
function fail(e){
  if(e.game && /房间不存在|房间已关闭|座位已失效|邀请已失效|入口无效/.test(e.message))return closed(e.message);
  if(!e.game&&saved){
    disconnected ||= Date.now();
    $('net').textContent=Date.now()-disconnected>7500?'房主可能已停止共享，请确认邀请是否有效。正在重试…':'连接中断，正在重连…';
    return
  }
  toast(e.game?e.message:'连不上房主，请检查网络和桌面窗口')
}
async function act(op, extra={}){
  if(busy)return;
  busy=true;epoch++;app.setAttribute('aria-busy','true');
  try{
    const d=await api({token:saved?.token,op,serial:state?.serial,...extra});
    if(op==='leave'){closed('你已离开，旧座位已失效。');return}
    receive(d)
  }catch(e){
    if(e.game&&e.message.includes('座位已失效')&&saved?.nextToken){
      try{receive(await api({op:'state',token:saved.nextToken}));toast('房主已重开，已回到新一局')}
      catch(err){fail(err)}
    }else if(op==='join'&&!e.game&&$('enter')){
      $('enter').textContent='重新确认入座　→';
      toast('没收到房主的回音，请在这里重试，座位不会重复。')
    }else fail(e)
  }
  finally{busy=false;app.removeAttribute('aria-busy');schedule()}
}
function schedule(){ clearTimeout(timer); if(saved)timer=setTimeout(poll,1100) }
async function poll(){
  if(!saved)return;
  if(polling||busy){schedule();return}
  const v=epoch;polling=true;
  try{
    let d;
    try{d=await api({token:saved.token,op:'state'})}
    catch(e){
      if(epoch!==v||!saved?.nextToken||!e.game||!e.message.includes('座位已失效'))throw e;
      d=await api({token:saved.nextToken,op:'state'})
    }
    if(epoch===v)receive(d)
  }
  catch(e){if(epoch===v)fail(e)}
  finally{polling=false;schedule()}
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden && saved)poll()});
function receive(s){
  signin(s);disconnected=0;
  if((state?.serial!==s.serial||state?.links?.play!==s.links?.play) && $('dialog').open)$('dialog').close();
  $('net').textContent='';
  $('leave').hidden=!(s.host||(s.watch&&!s.sent)||s.stage==='lobby'||s.stage==='end');
  $('leave').textContent=s.host?'解散':'离开';
  if(state?.serial!==s.serial){draft='';choice=null;favorite=null;}
  state=s;
  until=Date.now()+s.remaining*1000;
  const key=[s.code,s.serial,s.sent,s.stage==='lobby'?[s.n,s.observers,s.online,s.links?.play,s.hostOnline,s.shareError,s.reachability]:s.sent?[s.busy,s.waiting,s.audienceWaiting,s.online]:''].join('-');
  if($('net')&&!s.hostOnline&&!s.host)$('net').textContent='房主暂时离线，倒计时继续';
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
  if($('ttl')&&state)$('ttl').textContent=Math.max(0,Math.ceil(state.ttl/60))+' 分钟内有效';
  if(!$('clock'))return;
  const left=Math.max(0,Math.ceil((until-Date.now())/1000));
  $('clock').textContent=left+'s';$('clock').classList.toggle('low',left<=10)
}
setInterval(clock,250);
function modelText(m){
  if(!m)return '规则模拟 · 无需联网推理';
  const tag=state?.total&&state.used<state.total?(state.used?'混合模式':'规则补位'):'本地模型';
  return tag+' · '+(m==='已启用'?'同一模型分饰多角':esc(m))
}
function table(){
  return `<div class="art" aria-hidden="true"><div class="rim"><div class="felt"></div></div>
    <div class="deck"><i></i><b>?</b></div>
    ${seats.map((i)=>'<div class="guest g'+i+'">'+face(i)+'</div>').join('')}
    <div class="bubble b1">我投黑猫！</div><div class="bubble b2">啊？</div>
    <span class="shine s1">${star}</span><span class="shine s2">${star}</span><span class="shine s3">${star}</span></div>`
}
async function invitation(){
  if(!invite)return closed('请从桌面窗口进入，或复制完整邀请到浏览器，保留 # 后的内容。');
  try{
    const v=await api({op:'preview',invite});
    app.innerHTML=`<div class="front">${poster()}<section class="paper box center ticket">
    <div class="cap">${star} 房间 ${esc(v.code)} ${star}</div>
    <div class="rowfaces">${seats.map(i=>face(i)).join('')}</div>
    <h2>${v.watch?'留了个前排给你！':'你的朋友在等你入座'}</h2>
    <p class="description">${v.watch?'猜谁会出局，再给最佳演员送颗星。':'两位真人混在四个电脑玩家中。<br>藏好自己的身份，试着认出朋友。'}</p>
    <button id="enter" class="primary">${v.watch?'进入观众席':'坐上牌桌'}　→</button>
    <p class="note" id="engine">${v.ai?'同一台本地模型分饰多角。房主电脑会处理公开发言，失败时由规则补位。':'规则模拟 · 不调用模型'}<br>请勿在对局中输入隐私信息。</p></section></div>`;
    $('enter').onclick=()=>act('join',{invite,joinId:joinId()})
  }catch(e){
    if(e.game)return closed(e.message);
    app.innerHTML='<div class="paper lobby center"><h2>暂时连不上房主</h2><p>请确认网络正常且房主仍在共享。可用系统浏览器重试，或请房主发新邀请。</p><button class="primary" id="retry">重试</button></div>';
    $('retry').onclick=invitation
  }
}
async function showQR(which){
  try{
    const data=await api({op:'qr',token:saved.token,role:which});
    modal(`<div class="center"><h2>${which==='play'?'玩家邀请':'观众邀请'}</h2><canvas id="qr" aria-label="邀请二维码"></canvas>
      <p class="note">使用手机相机扫码。只分享给信任的朋友。</p></div>`);
    const c=$('qr'),ctx=c.getContext('2d');
    c.width=c.height=data.matrix.length*8;
    ctx.fillStyle='#fff';ctx.fillRect(0,0,c.width,c.height);ctx.fillStyle='#151526';
    data.matrix.forEach((row,y)=>Array.from(row).forEach((x,i)=>{if(x==='1')ctx.fillRect(i*8,y*8,8,8)}))
  }catch(e){fail(e)}
}
async function copy(value){
  try{await navigator.clipboard.writeText(value);toast('已复制邀请链接');return}catch{}
  const el=document.createElement('textarea');el.value=value;document.body.appendChild(el);el.select();
  let ok=false;try{ok=document.execCommand('copy')}catch{}el.remove();
  if(ok)toast('已复制邀请链接');else modal('<h2>长按复制链接</h2><p class="url">'+esc(value)+'</p>')
}
function lobby(){
  const s=state,ready=s.n===s.mode&&s.online===s.mode;
  if(ready)role='watch';
  app.innerHTML=`<div class="front">${poster()}
  <section class="paper box center seating"><div class="cap">${star} ${s.mode===1?'单人潜伏':'双人暗战'} · ${s.host?'房主':s.watch?'观众':'玩家'} ${star}</div>
    <h2>${ready?(s.mode===1?'今天，只有你是真人':'人齐了，准备入座！'):s.n<s.mode?'还差一位朋友':'等待玩家重新连接'}</h2>
    <div class="counts">真人 ${s.n} / ${s.mode}　·　电脑 ${6-s.mode}　·　观众 ${s.observers}</div>
    ${s.links?.play?`<div class="tabs"><button id="player" class="${role==='play'?'on':''}">玩家邀请</button><button id="fan" class="${role==='watch'?'on':''}">观众邀请</button></div>
    <div class="invites"><button id="copy" class="outline">${copyIcon} 复制链接</button><button id="scan" class="outline">显示二维码</button></div>
    <p class="url" id="url">${esc(s.links[role])}</p><div class="renew"><small id="ttl"></small><button id="renew" class="link">更新邀请</button></div>
    <p class="note">${s.remote?esc(s.provider)+' · '+esc(s.reachability):'和朋友连同一 Wi-Fi。校园网隔离时，请试个人热点。'}</p>`:
    `<div class="brief">${s.mode===1?'<b>01　随机抽取一个秘密头像</b><b>02　回答两道校园难题</b><b>03　别让全桌把你投出去</b>':esc(s.shareError)||(s.watch?'观众的竞猜和演技星不会改变正式票数。':'记住自己的头像，别告诉朋友你是谁。')}</div>`}
    ${s.host?`<button class="primary" id="start" ${ready?'':'disabled'}>${ready?'随机入座，开始游戏':'等待玩家加入…'}</button>`:'<div class="wait">等待房主开局…</div>'}
    <p id="engine" class="note">房间 ${s.code}　·　${modelText(s.model)}</p>
  </section></div>`;
  if($('copy')){
    $('copy').onclick=()=>copy(state.links[role]);
    $('scan').onclick=()=>showQR(role);
    $('player').onclick=()=>{role='play';lobbyRole()};
    $('fan').onclick=()=>{role='watch';lobbyRole()};
    $('renew').onclick=()=>act('renew')
  }
  if($('start'))$('start').onclick=()=>act('start');
}
function lobbyRole(){
  $('player').className=role==='play'?'on':'';
  $('fan').className=role==='watch'?'on':'';
  $('url').textContent=state.links[role]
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
    input='<div class="wait">'+(vote?'选票已封好':'发言已封好')+'，'+(s.busy?'本地模型正在生成…':s.waiting?(s.online<s.n?'好友暂时离线，到时自动继续':'等另一位玩家交卷…'):'等观众竞猜…')+'</div>';
  }else if(!vote){
    input=s.watch?'<div class="wait">等待六位玩家亮出发言…</div>':
    `<form id="say"><textarea id="words" enterkeyhint="send" rows="2" maxlength="60" placeholder="说点什么，别露馅…" aria-label="本轮发言" required>${esc(draft)}</textarea>
    <div class="sendrow"><small id="limit">${draft.length} / 60</small><button class="primary" id="send">提交发言</button></div></form>`
  }else{
    input=`<p class="sub">${s.watch?'竞猜不影响实际投票。':'票数最高的那一位将出局。'}</p><div class="ballots">${seats.map(i=>`<button data-pick="${i}" aria-pressed="false" ${s.me===i?'disabled':''}>${face(i)}${myname(i)}</button>`).join('')}</div>`+
    (s.watch?`<h3>把演技星送给谁？</h3><div class="ballots stars">${seats.map(i=>`<button data-star="${i}" aria-pressed="false">${star} ${names[i]}</button>`).join('')}</div>`:
      '<input id="why" enterkeyhint="done" maxlength="45" placeholder="说说投他的理由（选填）" aria-label="投票理由">')+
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
  if($('jump')){
    $('jump').onclick=()=>$('log').scrollIntoView({behavior:'smooth'});
    $('log').querySelectorAll('.record .cap').forEach(el=>{
      el.insertAdjacentHTML('beforeend','<button class="outline return">↑ 返回'+(vote?'投票':'发言')+'</button>');
      el.lastChild.onclick=()=>window.scrollTo({top:0,behavior:'smooth'})
    });
    $('log').insertAdjacentHTML('beforeend','<button class="outline return bottom">↑ 返回'+(vote?'投票':'发言')+'</button>');
    $('log').lastChild.onclick=()=>window.scrollTo({top:0,behavior:'smooth'})
  }
  if($('say')){
    $('words').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('say').requestSubmit()}};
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
    <div class="scores">${seats.map(i=>`<div class="score ${r.humans.includes(i)?'human':''} ${i===out?'out':''}">${face(i)}<b>${myname(i)}</b><span>${identity(i)} · ${r.counts[i]} 票</span>${r.humans.includes(i)?'<small>'+(i===out?'出局':'潜伏成功')+'</small>':''}${r.predict[i]?'<small>竞猜 '+r.predict[i]+' 人</small>':''}${r.stars[i]?'<small>★ '+r.stars[i]+' 颗演技星</small>':''}</div>`).join('')}</div>
    ${s.host?'<button class="primary" id="again">回到房间，再来一局</button>':'<p class="note">等房主返回房间，即可再来一局。</p>'}
    </section><section class="paper explain"><h2>谁投了谁？</h2>
    ${seats.map(i=>`<div class="voter">${face(i)}<div><b>${myname(i)} ${r.votes[i][0]==null?'弃票':'投了 '+myname(r.votes[i][0])}</b> <small>${r.via[i]}</small><p>${esc(r.votes[i][1])}</p>${r.votes[i][0]==null?'':`<div class="quote">${s.history.map((h,j)=>'<div>第 '+(j+1)+' 轮　'+esc(h.lines[r.votes[i][0]])+'</div>').join('')}</div>`}</div></div>`).join('')}
    <div class="note">${sources}${s.model?'<br>'+s.phases.map((p,i)=>['首轮','追问','投票'][i]+' '+p.used+'/'+p.total).join('　'):''}</div></section><details><summary>回看两轮发言</summary>${transcript()}</details></div>`;
  if($('again'))$('again').onclick=()=>act('back')
}
function keepComposerVisible(){
  if(!matchMedia('(max-width:750px)').matches)return;
  const active=document.activeElement;
  if(!['words','why'].includes(active?.id))return;
  const target=$(active.id==='words'?'send':'vote');
  if(!target)return;
  const edge=window.visualViewport?visualViewport.height+visualViewport.offsetTop:innerHeight;
  const delta=target.getBoundingClientRect().bottom+14-edge;
  if(delta>0)window.scrollBy(0,delta)
}
window.visualViewport?.addEventListener('resize',keepComposerVisible);
document.addEventListener('focusin',()=>setTimeout(keepComposerVisible,260));
if(saved){
  app.innerHTML='<div class="paper lobby center">正在回到座位…</div>';
  poll()
}else invitation();
