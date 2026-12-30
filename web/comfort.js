'use strict'
const comfort=(()=>{
 const os=matchMedia('(prefers-color-scheme: dark)')
 const root=document.documentElement,layout=$('layout')
 const prefs={left:0,right:0,theme:'dark',ctrl:false}
 let initialized=false,account={},saving=Promise.resolve()
 function apply(){
  const dark=prefs.theme==='system'?os.matches:prefs.theme==='dark'
  root.dataset.theme=dark?'dark':'light'
  document.querySelector('meta[name=theme-color]').content=dark?'#121214':'#ffffff'
  for(const side of ['left','right']){
   if(prefs[side])layout.style.setProperty('--'+side,prefs[side]+'px')
   else layout.style.removeProperty('--'+side)
   const panel=document.querySelector(side==='left'?'nav':'aside')
   $(side+'Grip').setAttribute('aria-valuenow',panel.offsetWidth)
  }
  $('prompt').title=prefs.ctrl?'Ctrl + Enter 提交，Enter 换行':'Enter 提交，Shift + Enter 换行'
 }
 function persist(){
  const copy={...prefs}
  saving=saving.then(()=>api('desk-preferences',copy)).catch(()=>notify('偏好未能保存，本次窗口仍生效。'))
  return saving
 }
 function sync(){
  if(!initialized&&state.desk){
   initialized=true;Object.assign(prefs,state.desk.preferences||{});apply()
  }
  const name=state.desk?.profile?.name||account.email?.split('@')[0]||''
  $('menuName').textContent=$('nickname').textContent=name
  $('menuInitial').textContent=$('initial').textContent=Array.from(name)[0]?.toUpperCase()||'·'
  $('accountRole').textContent=account.role||'user'
 }
 function menu(open=$('accountMenu').hidden){
  $('accountMenu').hidden=!open
  $('identity').setAttribute('aria-expanded',String(open))
  if(open){
   $('identity').scrollIntoView({block:'nearest'})
   $('accountMenu').querySelector('button').focus({preventScroll:true})
  }
 }
 document.addEventListener('click',e=>{
  if(!e.target.closest('#identity')&&(!e.target.closest('#accountMenu')||e.target.closest('button')))menu(false)
 },true)
 document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&typeof input80!=='undefined'&&input80.active()){e.preventDefault();input80.clear();return}
  if(e.key==='Escape'&&!$('accountMenu').hidden){menu(false);$('identity').focus()}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!$('modal').open&&!$('layout').hidden){
   e.preventDefault()
   if(!$('studio').hidden&&$('contactQuery')){$('contactQuery').focus();$('contactQuery').select()}
   else if($('studio').hidden)action('find')
  }
 })
 function act(a,id){
  switch(a){
   case 'theme':
    return modal('个性化',(state.v7?.advisor?advisor.form():'')+'<h2>外观</h2><div class="swatches">'+[['light','白天'],['dark','夜晚'],['system','跟随系统']].map(([key,label])=>
     btn('u-choose','<i></i>'+label+(prefs.theme===key?' ✓':''),'swatch '+key+(prefs.theme===key?' selected':''),key)).join('')+'</div><p class="muted">点击立即应用，按账号保存在这台电脑上。</p>')
   case 'choose':{
    const fields=['mentor75','intern75','tone75']
    const draft=fields.map(k=>$(k)?.value),enabled=$('memory75')?.checked,share=$('share75')?.checked
    prefs.theme=id;apply();act('theme')
    if(state.v7?.advisor){fields.forEach((k,i)=>$(k).value=draft[i]);$('memory75').checked=enabled;$('share75').checked=share}
    return persist()
   }
   case 'general':
    return modal('通用设置',(typeof coach92==='undefined'?'':coach92.settings())+'<div class="row trialPref"><b>演练模式</b><div class="grow"></div><span>'+(offline?'开':'关')+'</span>'+
     '<button data-a="u-rehearse" class="trialSwitch" type="button" role="switch" aria-label="演练模式" aria-checked="'+!!offline+'"></button></div>'+
     (offline?'<small>'+esc(mainName())+'使用虚构样本。已授权的正式任务仍会运行。关闭后隐藏样本并暂停演练计划。</small><div class="row">'+btn('u-purge','清除演练记录','mini outline warn')+'</div>':'')+'<hr><h2>'+esc(mainName())+' · 提交方式</h2><div class="row">'+
     btn('u-enter','Enter',prefs.ctrl?'outline':'primary','enter')+btn('u-enter','Ctrl + Enter',prefs.ctrl?'primary':'outline','ctrl')+
     '</div><hr><h2>侧栏布局</h2><p>拖动分隔线调整宽度，双击恢复默认。选中分隔线可用方向键微调。</p>'+
     btn('u-reset','恢复两侧默认宽度')+'<p class="muted">Ctrl + K 搜索会话或筛选名单 · Esc 收起菜单</p><small>TalentScholar · 1.0.0-rc.4</small>')
   case 'purge':
    if(!offline||!confirm('清除本账号所有演练会话、结果、岗位、计划和模拟投递？正式记录及设置保留。清除前会在本机保留一份工作区备份，完成后重新加载页面。'))return
    return api('v7-reset-demo',{confirm:true}).then(()=>location.reload())
   case 'rehearse':{
    const enabled=!offline
    return api('v7-demo',{enabled}).then(async()=>{
     studio.leave();$('inside').innerHTML=''
     await refresh(true)
     switchTo('main');act('general')
     document.querySelector('[data-a="u-rehearse"]')?.focus?.()
    })
   }
   case 'enter':prefs.ctrl=id==='ctrl';apply();act('general');return persist()
   case 'reset':prefs.left=prefs.right=0;apply();$('modal').close();notify('已恢复默认宽度');return persist()
  }
 }
 function resize(side){
  const grip=$(side+'Grip'),left=side==='left',panel=document.querySelector(left?'nav':'aside')
  const dir=left?1:-1,min=left?192:260,max=left?420:780
  grip.title='拖动调整宽度 · 双击恢复默认'
  grip.setAttribute('aria-valuemin',min);grip.setAttribute('aria-valuemax',max)
  let drag
  function move(w){
   const available=left?innerWidth-680:innerWidth-document.querySelector('nav').offsetWidth-420
   const ceiling=innerWidth<=1090?(left?innerWidth-420:innerWidth-26):available
   prefs[side]=Math.max(min,Math.min(max,ceiling,Math.round(w)));apply()
  }
  grip.addEventListener('pointerdown',e=>{
   if(e.button!==0||drag)return
   grip.setPointerCapture(e.pointerId)
   drag={id:e.pointerId,x:e.clientX,width:panel.offsetWidth}
   layout.classList.add('dragging')
  })
  grip.addEventListener('pointermove',e=>{
   if(drag&&drag.id===e.pointerId)move(drag.width+dir*(e.clientX-drag.x))
  })
  function finish(e){
   if(!drag||drag.id!==e.pointerId)return
   drag=null;layout.classList.remove('dragging');persist()
  }
  for(const event of ['pointerup','pointercancel','lostpointercapture'])grip.addEventListener(event,finish)
  function reset(){prefs[side]=0;apply();persist()}
  grip.addEventListener('dblclick',reset)
  grip.addEventListener('keydown',e=>{
   if(e.key==='Enter'||e.key==='Home')return reset()
   if(!['ArrowLeft','ArrowRight'].includes(e.key))return
   e.preventDefault();move(panel.offsetWidth+(e.key==='ArrowLeft'?-1:1)*dir*(e.shiftKey?32:8));persist()
  })
 }
 resize('left');resize('right')
 os.addEventListener('change',apply)
 window.addEventListener('resize',apply)
 return {menu,act,sync,identify(value){account=value},submit:e=>!prefs.ctrl||e.ctrlKey||e.metaKey}
})()
