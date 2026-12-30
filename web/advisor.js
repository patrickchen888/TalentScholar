'use strict'
const advisor=(()=>{
 const v=()=>state.v7,p=()=>v().advisor,all=()=>v().threads
 const b=(a,t,id='',css='outline mini')=>btn('m-'+a,t,css,id)
 const val=k=>$(k).value.trim(), close=()=>$('modal').close()
 const call=(op,data={})=>api('v7-advisor',{...data,op})
 const when=t=>new Date(t*1000).toLocaleDateString('zh-CN')
 const title=t=>t==='main'?mainName():all()[t]?.title||'会话不可用'
 const inp=(id,label,value,n,ph='')=>'<label>'+label+'<input id="'+id+'" maxlength="'+n+'" autocomplete="off" value="'+esc(value)+'" placeholder="'+esc(ph)+'"></label>'
 let target='',saving=false,filter='',match='',draft=''
 function form(){
  const r=p()
  return '<h2>'+esc(mainName())+' · 带教关系</h2><div class="pair75">'+inp('mentor75','你的昵称',r.mentor,24,'例如 小林')+inp('intern75','实习生昵称',r.intern,24,'例如 Lumi')+'</div>'+
   '<label>风格与语气<select id="tone75">'+['专业可靠','亲切友善','高效务实'].map((k,i)=>'<option value="'+k+'" '+(k===r.tone?'selected':'')+'>'+k+' · '+['讲依据与取舍','先倾听再建议','先结论和行动'][i]+'</option>').join('')+'</select></label>'+
   '<label class="row"><input type="checkbox" id="memory75" '+(r.enabled?'checked':'')+'> 长期记忆与自动学习</label>'+
   '<label class="row"><input type="checkbox" id="share75" '+(r.share?'checked':'')+'> 允许跨供应商回忆</label>'+
   '<p class="muted">默认只引用同一供应商的历史。允许跨供应商后，其他供应商的对话摘录也可能发送给当前对话模型。</p>'+
   '<p class="muted">保存后，实习生昵称将显示在侧栏和会话标题。清空可恢复默认名称。开启记忆后，带教偏好及相关历史摘录会交给所选模型。暂停后保留本机记录与当前会话近期上下文。</p>'+
   '<div class="row">'+b('profile','保存','', 'primary')+b('lessons','管理带教记录 · '+r.lessons.length)+'</div><hr>'
 }
 function welcome(){
  return '<section class="welcome frame"><div class="kicker">'+esc(mainName())+'　/　猎头顾问</div><h1>'+esc(p().mentor?p().mentor+'，':'')+'今天从哪里开始？</h1>'+
   '<p>我是'+esc(p().intern||'你的猎头实习生')+'。可以一起拆岗位、练电话，也可以把寻访任务分给搜索员。</p>'+
   (!state.configured?'<div class="row">'+btn('settings','配置 DeepSeek','primary mini')+btn('u-general','先试演练模式')+'</div><p class="muted">先配置密钥即可在线使用。需要发信时，再到插件连接邮箱。</p>':'')+
   '<div class="row">'+b('talk','陪我练一次候选人电话')+b('teach','教你一条偏好')+b('delegate','新建搜索任务')+'</div></section>'
 }
 function progress(t){
  const j=getJob(v().marks[t]?.assignment75)
  if(!j)return ''
  return j.batch?.state==='running'?'补查 '+j.batch.done+'/'+j.batch.total:statuses[j.state]+(j.papers?.length?' · '+j.papers.length+' 条来源':'')
 }
 function bar(){
  const box=$('coach75')
  box.hidden=offline
  if(!offline&&thread!=='main'){
   box.innerHTML=all()[thread]&&!all()[thread].archived?btn('r-compose','会话交接','mini outline')+btn('r-open','联络助理','mini outline'):''
   box.hidden=!box.innerHTML
   return
  }
  if(box.hidden)return
  if(!p().enabled||!all()[target])target=''
  const recent=Object.keys(all()).find(t=>v().marks[t]?.assignment75&&!all()[t].archived)
  box.innerHTML=b('lessons','带教 · '+(p().enabled?p().lessons.length:'已暂停'))+b('manage','会话管理')+btn('r-compose','会话交接','mini outline')+btn('r-open','联络助理'+(v().relay90?.total?' · '+v().relay90.total:''),'mini outline')+b('delegate','派给搜索员','','mini assign75')+
    (target?b('unfocus','本轮引用 · '+esc(title(target))+' ×','','mini clip assign75'):recent?b('read','搜索员 · '+esc(title(recent))+'　'+esc(progress(recent)),recent,'mini muted clip'):'')
 }
 function links(j){
  const refs=(j.refs75||[]).filter(r=>r.thread==='main'||all()[r.thread])
  const facts=j.review91&&refs.length?'<p class="muted">本机记录 · '+esc(title(refs[0].thread))+' 最新引用轮次 · '+esc(j.review91)+'</p>':''
  return facts+(p().enabled&&j.suggest75&&!p().lessons.some(r=>r.key===j.suggest75.key&&r.value===j.suggest75.value)?b('suggest','建议记住 · '+esc(j.suggest75.key),j.id,'mini outline'):'')+
   (j.assignment75?'<section class="card"><b>待确认的搜索任务</b><p class="pre">'+esc(j.assignment75)+'</p>'+b('assign','核对并派单',j.id,'primary mini')+'</section>':'')+
   '<div class="row refs75">'+(j.coached75?b('lessons','已学习 · '+esc(j.coached75),'','mini assign75'):'')+
   (refs.length?'<small>参考</small>'+refs.map((r,i)=>b('source',(i+1)+' · '+esc(title(r.thread)),r.id,'mini muted clip')).join(''):'')+
   (j.state==='done'?b('correct','带教反馈',j.id,'mini muted')+b('from','派给搜索员',j.id,'mini muted'):'')+'</div>'
 }
 function lessons(){
  modal('带教记录', (typeof coach92==='undefined'?'':coach92.entry())+'<p>手动带教优先。同一主题再次保存会更新内容。移除规则会保留原对话。</p>'+
    '<div class="row">'+(p().enabled?b('teach','新增偏好','','primary'): '<small>自动学习与回忆已暂停</small>')+btn('u-theme','个性化')+'</div>'+
    (p().lessons.map(r=>'<section class="card"><div class="row"><b>'+esc(r.key)+'</b><small>'+when(r.at)+' · '+(r.auto?'交流中学习':'手动带教')+'</small></div><p class="pre">'+esc(r.value)+'</p>'+
    (p().enabled?b('edit','修正',r.key):'')+b('forget','忘记',r.key,'mini warn')+'</section>').join('')||'<p class="muted">试试在「'+esc(mainName())+'」输入「记住：评估习惯＝先确认本人贡献，再看团队成绩」。</p>'))
 }
 function teach(key='',value='',source=''){
  if(!p().enabled)return notify('请先在个性化中开启长期记忆。')
  modal('教给实习生',(source?'<p class="muted">针对刚才的回答，告诉我以后应该怎样做。</p><blockquote>'+esc(source.slice(0,160))+'</blockquote>':'')+
   inp('key75','带教主题',key,32,'例如 评估习惯')+'<label>以后如何处理<textarea id="value75" rows="4" maxlength="320" placeholder="例如，先说关键证据，再列出待核实项">'+esc(value)+'</textarea></label>'+
   '<p class="muted">同名主题会更新。偏好会供「'+esc(mainName())+'」所选模型使用，请勿填写客户资料或联系方式。</p>'+b('save','保存带教','','primary'))
 }
 function sessions(query=''){
  filter=query
  const rows=Object.entries(all()).filter(([k,t])=>t.title.toLowerCase().includes(filter.toLowerCase()))
  modal('会话管理','<div class="row">'+b('read',esc(mainName())+'历史','main')+b('delegate','派给搜索员','','primary')+'</div>'+
    '<div class="row">'+inp('filter75','按会话标题查找',filter,48)+b('filter','查找')+'</div>'+
    (rows.map(([k,t])=>'<section class="card"><div class="row"><b>'+esc(t.title)+'</b><small>'+when(t.updated)+(t.archived?' · 已归档':'')+(v().marks[k]?.assignment75?' · 搜索员 '+esc(progress(k)):'')+'</small></div><div class="row">'+
      b('read','阅读',k)+(t.archived?b('restore','恢复',k):b('open','进入',k)+b('archive','归档',k))+b('rename','改名',k)+b('delete','删除',k,'mini warn')+'</div></section>').join('')||'<p class="muted">没有匹配的短会话。</p>'))
 }
 async function read(t,page=0,q=''){
  match=q
  const out=await call('read',{thread:t,page,match})
  modal(title(t),'<div class="row">'+b('manage','全部会话')+(t!=='main'&&all()[t]&&!all()[t].archived?b('open','进入会话',t):'')+
    (t!=='main'&&p().enabled&&out.items.length?b('cite','交给顾问复盘',t,'primary mini'):'')+'</div>'+
    '<div class="row">'+inp('match75','检索完整对话',match,80)+b('match','查找',t)+'</div>'+
    (out.items.map(j=>'<section class="card"><small>'+when(j.created)+' · '+esc(name(j.chat))+' · '+esc(statuses[j.state])+'</small><p class="pre"><b>'+esc(j.text)+'</b></p><div class="pre">'+esc(j.answer||j.error||'')+'</div></section>').join('')||'<p>没有匹配的正式记录。</p>')+
    '<div class="row">'+(page?b('page','上一页',t+':'+(page-1)):'')+'第 '+(page+1)+' 页'+(out.more?b('page','下一页',t+':'+(page+1)):'')+'</div>')
 }
 function delegate(text=''){
  if(offline||thread!=='main')return notify('请关闭演练并从「'+mainName()+'」派单。')
  draft=val('prompt')
  const strategy=val('strategy')||'fuzzy', role=strategy==='role'&&state.desk.roles.find(r=>r.id===val('opening'))
  const cap=Number(val('contactLimit'))||0
  modal('派给搜索员',inp('jobTitle75','新会话标题',text.slice(0,28),48,'留空时使用任务开头')+
   '<label>独立执行的公开需求<textarea rows="5" id="task75" maxlength="3000" placeholder="例如，找 8 位做 KV Cache 调度的研究者，保留论文证据">'+esc(text)+'</textarea></label>'+
   '<p class="muted">'+esc([role?role.label:strategy==='boolean'?'布尔搜索':'模糊搜索',name(slots()[0]),name(slots()[1]),val('period')==='all'?'全部时间':val('period'),cap?'补查 '+cap+' 条署名':'仅查论文'].join(' · '))+'</p>'+
   '<div class="row">'+b('prepare','让顾问按上下文拟单')+'</div>'+
   '<p>沿用当前检索配置。只发送上述公开任务与关联岗位的公开方向，可能产生调用费用。不会发送邮件。</p>'+b('run','创建会话并搜索','','primary'))
 }
 function command(text){
  let m=text.match(/^(?:请|帮我|请帮我)?(?:新建|创建|开)(?:一个|个)?(?:新|短)?(?:会话|对话)(?:来|去)?[，,：:\s]*(.*)$/s)||text.match(/^(?:请|帮我|请帮我)?(?:让|派给|安排|交给|派)(?:一个|个)?搜索员(?:来|去)?[，,：:\s]*(.*)$/s)
  if(m){delegate(m[1]);return true}
  m=text.match(/^(?:请|帮我)?(?:记住|记一下|纠正偏好|更新偏好)[：:\s]*(.+)$/s)
  if(m){
   const parts=m[1].match(/^([^=＝:：\n]{1,32})[=＝:：](.+)$/s)
   teach(parts?parts[1]:m[1].slice(0,12),parts?parts[2]:m[1]);return true
  }
  m=text.match(/^忘记[：:\s]*(.+)$/)
  if(m&&p().lessons.some(r=>r.key===m[1]))return act('forget',m[1])
  m=text.match(/^(?:请|帮我)?(管理|查看|打开|读取|归档|恢复|重命名|删除)(?:所有|全部|短期|短|新)?(?:会话|对话)[：:\s]*(.*)$/)
  if(m){
   const ids=Object.keys(all()).filter(t=>title(t)===m[2])
   if(ids.length===1)return act(({归档:'archive',恢复:'restore',重命名:'rename',删除:'delete'})[m[1]]||'read',ids[0])
   sessions(m[2]);return true
  }
 }
 async function act(a,id=''){
  if(saving)return
  switch(a){
   case 'talk':return fill('陪我练一次候选人电话。你来扮演一位暂时不看机会的推理工程师，结束时再给我反馈。','chat')
   case 'lessons':return lessons()
   case 'teach':return teach()
   case 'correct':return teach('','',getJob(id)?.answer)
   case 'edit':teach(id,p().lessons.find(r=>r.key===id)?.value);if($('key75'))$('key75').readOnly=true;return
   case 'manage':return sessions()
   case 'filter':return sessions(val('filter75'))
   case 'read':return read(id)
   case 'source':{
    const src=await call('source',{id})
    return modal(title(src.thread),'<small>'+when(src.created)+' · '+esc(name(src.chat))+'</small><p class="pre"><b>'+esc(src.text)+'</b></p><p class="pre">'+esc(src.answer)+'</p>'+b('read','查看完整会话',src.thread))
   }
   case 'suggest':{
    const r=getJob(id).suggest75
    return teach(r.key,r.value)
   }
   case 'assign':return delegate(getJob(id).assignment75)
   case 'match':return read(id,0,val('match75'))
   case 'page':return read(id.split(':')[0],Number(id.split(':')[1]),match)
   case 'open':close();switchTo(id);return refresh(true)
   case 'cite':
    target=id;close();bar();$('strategy').value='fuzzy'
    return fill(val('prompt')||'请复盘「'+title(id)+'」，总结已经做了什么、还缺哪些证据，以及建议的下一步。','chat')
   case 'unfocus':target='';return bar()
   case 'prepare':{
    const text=val('task75')
    close();$('strategy').value='fuzzy'
    return fill(('请根据刚才的讨论整理一份交给搜索员的独立检索任务，先给我核对。'+text).slice(0,3000),'chat')
   }
   case 'from':return delegate(getJob(id)?.text||'')
   case 'delegate':return delegate(val('prompt'))
  }
  saving=true
  try{
   if(a==='profile'){
    await call('profile',{mentor:val('mentor75'),intern:val('intern75'),tone:val('tone75'),enabled:$('memory75').checked,share:$('share75').checked})
    close();await refresh(true);return notify(mainName()+'个性化已保存')
   }
   if(a==='save'||a==='forget'){
    if(a==='forget'&&!confirm('忘记「'+id+'」这条偏好？原对话会保留。'))return
    if(a==='save')await call('teach',{key:val('key75'),value:val('value75')})
    else await call('forget',{key:id})
    if(/^(?:请|帮我)?(?:记住|记一下|纠正偏好|更新偏好|忘记)/.test(val('prompt')))$('prompt').value=''
    await refresh();return lessons()
   }
   if(['archive','delete','restore','rename'].includes(a)){
    const t=title(id),newTitle=a==='rename'?prompt('新会话标题',t):''
    if(a==='rename'&&!newTitle)return
    if(a!=='rename'&&!confirm(({archive:'归档并暂停相关计划',delete:'删除会话并暂停相关计划，无法在此恢复',restore:'恢复会话，计划仍保持暂停'})[a]+' · '+t+'？'))return
    await api('v7-thread',{thread:id,op:a,title:newTitle})
    await refresh();return sessions(filter)
   }
   if(a==='run'){
    if(!state.configured){$('prompt').value=val('task75');return settings()}
    const text=val('task75'),strategy=val('strategy')||'fuzzy'
    if(!text)return notify('请填写公开寻访任务。')
    const request={...pro.spec(),thread:'main',text,strategy,opening:strategy==='role'?val('opening'):'',
     chat:slots()[0],exec:slots()[1],period:val('period'),journal:false,deep:$('deep').checked,contactLimit:+val('contactLimit')||0}
    const job=await call('delegate',{request,title:val('jobTitle75')||text.slice(0,28),confirm:true})
    close();pro.reset()
    if(draft===val('prompt')&&(draft===text||/会话|搜索员/.test(draft)))$('prompt').value=''
    await refresh(true);return notify('搜索员已接单 · '+title(job.thread))
   }
  }finally{saving=false}
 }
 return {form,welcome,links,bar,command,act,focus:()=>target,unfocus:()=>{target=''}}
})()
