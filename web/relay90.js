'use strict'
// Local work tray. Message text is never inserted into the prompt or executed.
const relay90=(()=>{
 let tab='open',page=1,seq=0,items=[],memo
 const v=()=>state.v7.relay90
 const b=(a,t,id='',css='mini outline')=>btn('r-'+a,t,css,id)
 const call=(op,data={})=>api('relay90',{op,...data})
 const label=k=>k==='main'?mainName():state.v7.threads[k]?.title||'原会话已移除'
 const when=t=>t?new Date(t*1000).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}):''
 const tag=(s,live=false)=>'<span class="flag90'+(live?' green90':'')+'">'+esc(s)+'</span>'
 const options=except=>['main',...Object.keys(state.v7.threads).filter(k=>!state.v7.threads[k].archived)].filter(k=>k!==except)
    .map(k=>'<option value="'+esc(k)+'">'+esc(label(k))+'</option>').join('')
 function status(k){
  const t=v().tasks[k],name=k==='mail'?'邮箱':'飞书'
  return tag(name+' · '+(t?(t.running?'检查中':(t.watch?'值守中':'已排队')):'未值守'),!!t)
 }
 function row(r){
  if(tab==='sessions')return '<article class="item90"><div><div class="row"><b>'+esc(label(r.source))+'</b>'+tag(statuses[r.job]||'空闲',['queued','running'].includes(r.job))+(r.pending?tag(r.pending+' 待办',true):'')+'</div><small>'+when(r.at)+'　'+esc(r.progress)+'</small></div>'+b('jump','进入会话',r.source)+'</article>'
  if(tab==='runs'){
   const type={plan:'定时',manual:'手动',catchup:'离线补查',mail:'邮箱',fs:'飞书'}[r.kind]
   return '<article class="item90"><div>'+tag((r.trial?'演练 · ':'')+type)+' <b>'+esc(r.title)+'</b>'+
    '<small>'+when(r.at)+(r.kind==='catchup'?'　原定 '+when(r.due):'')+'　'+esc(r.text)+(r.job?' · '+esc(statuses[r.job]||r.job):'')+'</small></div>'+
    (r.ref?btn('z-go','查看任务','mini outline',r.source+':'+r.ref):'')+'</article>'
  }
  const draft=r.kind==='draft',active=tab==='open',kind={report:'回执',note:'交接',draft:'待审稿',mail:'回信',fs:'飞书'}[r.kind]
  let actions=''
  if(active&&draft)actions=b('restore','继续核对',r.id,'mini primary')+b('discard','撤销',r.id)
  if(active&&!draft)actions=b('detail','处理',r.id,'mini outline')
  if(['mail','fs'].includes(r.kind)&&r.text&&r.text!=='摘录已清除')actions+=b('erase','清除摘录',r.id,'mini muted')
  if(r.kind==='mail')actions+=b('timeline','联络记录',r.ref)
  if(r.kind==='report'&&(r.source==='main'||state.v7.threads[r.source]))actions+=btn('z-go','查看结果','mini outline',r.source+':'+r.ref)
  if(!draft&&r.target&&(r.target==='main'||state.v7.threads[r.target]))actions+=b('jump','进入会话',r.target,'mini')
  return '<article class="item90"><div><div class="row">'+tag(kind,active)+'<b>'+esc(r.title)+'</b><small>'+when(r.at)+'</small></div>'+
   (r.who?'<small>'+esc(r.who)+'</small>':'')+
   '<p class="pre">'+esc(r.text||'仅匹配到邮件头，请到收件箱核对原文。')+'</p>'+
   '<small>'+(r.source===r.target?'关联 '+esc(label(r.target)):esc(label(r.source))+' → '+esc(label(r.target)))+
   (r.note?'　'+esc(r.note):'')+(r.due?'　跟进 '+esc(r.due):'')+'</small></div><div class="row">'+actions+'</div></article>'
 }
 async function show(x=tab,n=1){
  const id=++seq
  tab=x;page=n
  const r=await call('page',{tab,page})
  if(id!==seq||!studio.onRelay())return
  if(page>r.pages)return show(tab,r.pages)
  items=r.rows
  const s=v()
  $('inside').innerHTML='<section class="relay90"><div class="row top90">'+btn('d-queue','发送记录','mini outline')+
   '<div class="grow"></div>'+b('compose','会话交接')+b('setup','值守设置','','mini primary')+'</div>'+
   '<div class="row band90">'+status('mail')+status('fs')+'<span class="grow"></span><small>'+esc(s.last||'')+'</small></div>'+
   '<div class="row tabs90">'+[['open','待处理 · '+s.total],['done','已处理'],['sessions','会话总览'],['runs','运行记录']].map(([k,t])=>b('tab',t,k,'mini '+(tab===k?'green90':''))).join('')+
   '<span class="grow"></span>'+b('refresh','刷新','','mini')+'</div>'+
   (items.length?items.map(row).join(''):'<div class="deskempty">'+({open:'暂无待处理事项。可以从邀约预览暂存草稿，或在值守设置里检查回信。',done:'还没有已处理的事项。',runs:'首次运行定时任务或检查消息后，记录会显示在这里。'})[tab]+'</div>')+
   (r.pages>1?'<div class="row pager90">'+(page>1?b('page','上一页',page-1):'')+'<small>'+page+' / '+r.pages+'</small>'+(page<r.pages?b('page','下一页',page+1):'')+'</div>':'')+'</section>'
 }
 function setup(){
  const f=state.v7.feishu
  const panel=k=>{
   const t=v().tasks[k],mail=k==='mail',title=mail?'邮箱回信':'飞书群聊'
   const ready=mail?state.sender:f.name&&f.im
   return '<section class="card"><div class="row"><b>'+title+'</b>'+status(k)+'</div>'+
    (t?'<p>'+esc(t.chat||(t.body?'邮件头与匹配回信摘录':'仅邮件头'))+'</p><small>'+(t.running?'正在只读检查':('下次检查 '+when(t.next)))+'</small>'+b('stop','停止',k):
     !ready?'<p class="muted">'+(mail?'请先连接发件邮箱。':'请在连接时勾选群聊只读权限。已连接时需断开后重新授权。')+'</p>'+btn(mail?'z-mail':'z-fs','前往设置'):
     (mail?'<p>'+esc(state.sender)+'</p><small>首次检查最近 200 封邮件头，随后增量检查。</small><label class="row"><input type="checkbox" id="body90">提取已匹配回信的最新正文</label><small>仅对匹配的回信读取前 64 KiB，本机保存最多 360 字。首次启用摘录会重新检查最近 200 封。</small>':
      '<label>群聊 ID<input id="chat90" placeholder="oc_…" autocomplete="off"></label><small>首次读取指定群近 24 小时消息，随后增量检查，仅保留 @本人的摘录。</small>')+
      '<div class="row">'+b('scan','检查一次',k)+b('watch','开启值守',k,'mini primary')+'</div>')+'</section>'
  }
  modal('联络助理 · 值守设置','<div class="prefs90"><p>北京时间 09–19 点每 3 分钟检查，其余时段每小时一次。仅本次登录有效。消息留在本机，需你处理。</p>'+panel('mail')+panel('fs')+'</div>')
 }
 async function timeline(id){
  memo=await call('timeline',{id})
  modal('联络记录','<div class="prefs90"><b>'+esc(memo.email)+'</b><small>'+esc(memo.addresses.slice(1).join(' · '))+'</small>'+
   '<label>该地址的内部备注<textarea id="memo90" maxlength="800" rows="3">'+esc(memo.memo.note)+'</textarea></label>'+b('memo','保存备注',id)+
   memo.items.map(x=>'<section class="card">'+tag(studio.label(x.state))+'　'+esc(x.who)+'<small>'+when(x.at)+(x.source?'　'+esc(label(x.source)):'')+'</small><p>'+esc(x.text)+'</p><small>'+esc(x.note)+'</small></section>').join('')+'</div>')
 }
 async function act(a,id){
  const r=items.find(x=>x.id===id),rev=r?.rev
  if(['open','runs'].includes(a)){tab=a;page=1;$('modal').close();return studio.relay()}
  if(a==='jump'){$('modal').close();switchTo(id);return refresh(true)}
  if(a==='tab')return show(id)
  if(a==='refresh'){await refresh();return show(tab,page)}
  if(a==='page')return show(tab,Number(id))
  if(a==='setup')return setup()
  if(a==='timeline')return timeline(id)
  if(a==='memo'){await call('memo',{id,rev:memo.memo.rev,note:$('memo90').value});$('modal').close();return notify('内部备注已保存')}
  if(a==='restore')return studio.restore(await call('resume',{id,rev}))
  if(a==='compose'){
   const src=state.v7.threads[thread]&&!state.v7.threads[thread].archived?thread:'main',opts=options(src)
   if(!opts)return notify('先在新会话执行一次正式任务，就能交接。')
   return modal('会话交接','<div class="prefs90"><small>来自 '+esc(label(src))+' · 仅在本机传递</small><label>交给<select id="route90">'+opts+'</select></label><textarea id="note90" rows="5" maxlength="800" placeholder="进展、疑问或需要核对的事项"></textarea>'+b('post','提交交接',src,'primary')+'</div>')
  }
  if(a==='detail'){
   if(!r)return notify('请刷新待处理列表。')
   const opts=options(r.target)
   return modal('处理事项','<div class="prefs90"><b>'+esc(r.who||r.title)+'</b><p class="pre">'+esc(r.text||'仅匹配到邮件头，请到收件箱核对原文。')+'</p>'+
    (opts?'<div class="row"><select id="route90">'+opts+'</select>'+b('route','转交会话',id)+'</div>':'')+
    (r.kind==='mail'?'<small>请核对原文后决定。跟进阶段将同步到邮箱名单。</small><label>跟进方式<select id="stage90"><option value="">仅标记已处理</option><option value="talk">沟通中</option><option value="hold">同人暂缓</option><option value="closed">结案</option><option value="block">不再联系</option></select></label><label>下次跟进<input type="date" id="due90" value="'+esc(r.crmDue)+'"></label>':'')+
    '<textarea id="note90" maxlength="800" rows="3" placeholder="处理备注，选填"></textarea>'+b('done','完成处理',id,'primary')+'</div>')
  }
  if(a==='headers'){
   await call('scan',{channel:'mail',confirm:true,body:false})
   await refresh();return act('open')
  }
  if(a==='scan'||a==='watch'){
   const body=id==='mail'&&$('body90').checked,chat=id==='fs'?$('chat90').value.trim():''
   if(!confirm((a==='watch'?'开启本次登录期间的定时检查':'只读检查一次')+'，'+(id==='fs'?'读取指定飞书群，保存 @我的摘录':body?'匹配邮件头，并读取和保存相关回信摘录':'仅匹配邮件头')+'？'))return
   await call(a,{channel:id,confirm:true,body,chat})
  }else if(a==='stop')await call(a,{channel:id})
  else if(a==='erase'){if(!confirm('清除本机这条正文摘录？保留处理备注和关联记录，原始邮件或飞书消息不受影响。'))return;await call('erase',{id,rev,confirm:true})}
  else if(a==='post')await call('handoff',{source:id,target:$('route90').value,note:$('note90').value})
  else if(a==='discard'){if(!confirm('撤销这份待审邀约？'))return;await call('done',{id,rev})}
  else if(a==='route')await call('route',{id,rev,target:$('route90').value})
  else if(a==='done'){
   const stage=$('stage90')?.value||'',due=$('due90')?.value||''
   if(!stage&&due!==(r.crmDue||''))return notify('要修改提醒，请同时选择跟进方式。')
   if(stage==='block'&&!confirm('确认将 '+r.who+' 标为不再联系？已关联的其他地址也会被拦截。'))return
   await call('done',{id,rev,confirm:stage==='block',note:$('note90').value,crmRev:r.crmRev,stage,due})
  }else return
  $('modal').close();await refresh()
  if(studio.onRelay())return show(tab,page)
  return act('open')
 }
 return {act,show:()=>show(tab,page)}
})()
