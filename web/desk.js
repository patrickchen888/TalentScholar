'use strict'
// Views share the existing authenticated transport and modal. No secrets in storage.
const studio=(()=>{
 let page='',archived=false,scope={},rows=[],selection=new Set(),roleId='',fresh=true,revision=0,review=null
 let jobChoices={},queueFilter='all',queuePage=1,queueSize=25,historyPage
 const D=()=>state.desk||{profile:{},roles:[],queue:[],counts:{},blocked:[]}
 const call=(a,d={})=>api('desk-'+a,d)
 const button=(a,t,id='',c='mini outline')=>btn('d-'+a,t,c,id)
 const active=()=>D().roles.filter(r=>!r.archived)
 const role=id=>D().roles.find(r=>r.id===id)
 const stamp=t=>new Date(t*1000).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'})
 const actions=acts=>'<div class="deskhead"><div class="row">'+acts+'</div></div>'
 const empty=t=>'<div class="deskempty">'+esc(t)+'</div>'
 const href=(url,label)=>/^https?:\/\//.test(url)?'<a rel="noopener noreferrer" target="_blank" href="'+esc(url)+'">'+esc(label)+' ↗</a>':''
 const mark=(s,k='')=>'<span class="pill '+k+'">'+esc(s)+'</span>'
 const labels={related:'同人已联系或暂缓',queued:'等待发送',paused:'已暂停',sending:'发送中',accepted:'服务器已接受',unknown:'结果未知',cancelled:'已取消',rejected:'已拒绝',simulated:'演练完成',blocked:'不再联系',replied:'收到回复',new:'未联系'}
 const badge=s=>mark(labels[s]||s,['replied','accepted','simulated'].includes(s)?'green':['rejected','unknown'].includes(s)?'amber':'')
 const opt=(r,k)=>'<option value="'+r.id+'" '+(r.id===k?'selected':'')+'>'+esc(r.label)+'</option>'
 function optionsFor(k,invitation=false){return '<option value="">选择在招岗位</option>'+active().filter(r=>!r.demo||(invitation?scope.trial:offline)).map(r=>opt(r,k)).join('')}
 function input(key,label,v='',max=100,n=0,placeholder=''){
  const attrs=' data-edit="'+key+'" maxlength="'+max+'" placeholder="'+esc(placeholder)+'"'
  return '<label class="entryfield">'+esc(label)+(n?'<textarea rows="'+n+'"'+attrs+'>'+esc(v)+'</textarea>':'<input'+attrs+' value="'+esc(v)+'">')+'</label>'
 }
 const collect=()=>Object.fromEntries([...$('panel').querySelectorAll('[data-edit]')].map(e=>[e.dataset.edit,e.value.trim()]))
 function person(){
  const p=D().profile
  modal('个人名片', '<small>仅在本机生成邀约时使用。除非你确认发送，否则这些字段不会交给外部服务。</small>'+
   input('name','署名 *',p.name,60,0,'你的名字')+input('specialty','专注方向 *',p.specialty,150,0,'大模型训练、推理系统与 AI Infra')+
   input('wechat','微信号 · 选填',p.wechat,90)+button('saveMe','保存名片','','primary'))
 }
 function editRole(r={}){
  modal(r.id?'编辑岗位':'录入岗位','<p class="tag">仅自己可见</p>'+input('label','内部名称 *',r.label,100,0,'客户代号 / 团队 / 岗位')+
   input('internal','内部信息 · 不进入搜索和邮件',r.internal,8000,3,'保密 JD、薪酬、交付要求等')+
   '<hr><p class="tag">公开检索</p>'+input('query','搜索方向 * · 提交会话时发送给检索服务',r.query,1200,3,'寻找做 KV Cache 管理和连续批处理的论文作者，优先关注推理吞吐优化。')+
   '<hr><p class="tag">允许写入邀约</p>'+input('publicTitle','对外岗位名 *',r.publicTitle,90,0,'大模型推理优化工程师')+
   '<div class="duo">'+input('area','技术方向 *',r.area,90,0,'推理服务')+input('city','工作地点',r.city,80)+'</div>'+
   input('publicOrg','可公开的公司描述 · 留空隐藏',r.publicOrg,80,0,'一家基础模型团队')+
   input('keywords','从论文匹配的技术词 · 逗号分隔',r.keywords,320,0,'KV Cache, PagedAttention, LLM Serving')+
   input('pitch','岗位亮点 * · 请写完整句子',r.pitch,900,3,'团队负责大规模在线推理，希望在固定时延下提升 GPU 利用率。')+
   '<div class="row">'+button('saveRole','保存岗位',r.id||'','primary')+btn('close','取消')+'</div>')
 }
 function renderRoles(){
  const data=D().roles.filter(r=>r.archived===archived)
  return '<div class="row deskbar">'+button('active','在招 '+active().length,'',archived?'mini':'mini tag')+button('archived','已归档 '+(D().roles.length-active().length),'',archived?'mini tag':'mini')+
    '<div class="grow"></div>'+button('newRole','＋ 新增岗位','','primary')+(offline?button('demo','体验完整流程'):'')+'</div>'+
    (data.length?'<section class="rolegrid">'+data.map(r=>'<section class="rolecard"><div class="row">'+mark(r.area,'green')+'<div class="grow"></div><small>'+stamp(r.updated)+'</small></div><h2>'+esc(r.label)+'</h2><small>'+esc([r.publicTitle,r.city].filter(Boolean).join(' · '))+'</small><p>'+esc(r.query)+'</p><div class="row">'+(archived?button('restore','恢复在招',r.id):button('launch','发起寻访 ↗',r.id,'mini primary')+button('editRole','编辑',r.id)+button('roleList','邮箱名单',r.id)+button('archive','归档',r.id,'mini muted'))+'</div></section>').join('')+'</section>':
     empty(archived?'没有已归档岗位。':offline?'录入第一个岗位，或点击「体验完整流程」使用虚构资料。':'点击「新增岗位」录入第一个岗位。'))
 }
 function jobRows(j){
  const map=new Map()
  j.people.forEach((p,n)=>{
    const hits=[...(p.lead?.hits||[])]
    if(p.notes.email)hits.unshift({email:p.notes.email,channel:'手工核实'})
    for(const h of hits){
     const email=h.email.trim().toLowerCase()
     if(!map.has(email))map.set(email,{p,n,h,email})
    }
  })
  return [...map.values()].map(row=>({...row,history:j.offline?'':D().history?.[row.email]}))
 }
 function report(j,audit=false){
  const local=jobRows(j),r=role(j.opening),b=j.batch||{},picked=jobChoices[j.id]||new Set()
  const ids=D().identities||{},seen=new Set(),primary=new Map(),conflicts=new Set()
  const existing=new Set(Object.values(ids).filter(x=>x.first<j.created).map(x=>x.person))
  for(const row of local){
   const x=!j.offline&&ids[row.email]
   row.person=x?.person||row.p.ref||row.n
   if(x?.conflict){conflicts.add(row.email);row.conflict=true;continue}
   seen.add(row.person)
   if(row.history||x?.held||!j.offline&&!row.h.strong&&row.p.notes.email?.trim().toLowerCase()!==row.email)continue
   if(j.scope80?.fresh&&existing.has(row.person))continue
   if(!primary.has(row.person))primary.set(row.person,row.email)
  }
  const freshCount=new Set(local.filter(x=>!x.conflict&&!existing.has(x.person)).map(x=>x.person)).size
  const added=new Set(local.filter(x=>!j.offline&&ids[x.email]?.first===j.created&&existing.has(x.person)&&!x.conflict).map(x=>x.person))
  const proof=x=>Number(!x.conflict&&!x.history&&!ids[x.email]?.held&&!!(x.h.strong||x.p.notes.email?.trim().toLowerCase()===x.email))
  local.sort((a,b)=>proof(b)-proof(a)||Number(!!a.history)-Number(!!b.history)||a.p.paper-b.p.paper||a.n-b.n)
  if(audit)return field80.groups(j,local,picked,existing,ids,true)
  return '<section class="leadbox"><div class="row"><b>'+local.length+' 个不重复邮箱</b>'+mark(j.offline?'离线演练':r?.label||'公开检索')+'<div class="grow"></div>'+
   (state.v7?.coach92?.dev&&!j.offline&&local.length&&b.state!=='running'?btn('r92-audit','前五复核','mini outline',j.id):'')+
   (j.offline||!j.people?.length?'':b.state==='running'?btn('stopLookup','停止补查','mini outline',j.id):btn('lookup','继续补查','mini outline',j.id))+'</div>'+
   (b.goal?'<p class="muted">可预选　'+primary.size+' / '+b.goal+' 人 · '+(primary.size<b.goal?'还差 '+(b.goal-primary.size)+' 人 · ':'')+'邮箱依据不代表个人贡献</p>':'')+
   (local.length?'<p class="muted">'+seen.size+' 人有邮箱 · 首次出现 '+freshCount+' 人 · 可预选 '+primary.size+' 人 · 归属冲突 '+conflicts.size+' 个地址'+(j.offline?'':' · 历史人选新增地址 '+added.size+' 人')+'</p>':'')+
   (b.state?'<small class="'+(b.state==='error'?'warn':'')+'">'+esc(b.message)+' · '+b.done+'/'+b.total+' 条署名 · '+b.calls+' 次网页搜索'+(b.pdfOffline?' · pypdf 解析 '+(b.textPDF||0)+' 篇，GROBID 未连接':b.pdfRequests?' · PDF 解析 '+(b.pdfParsed||0)+' / '+b.pdfRequests:'')+(b.paperHits||b.coauthorHits?' · 署名线索 '+((b.paperHits||0)+(b.coauthorHits||0)):'')+'</small>':'')+'</section>'+
   field80.groups(j,local,picked,existing,ids)+field80.review(j,local)+
   (!local.length&&b.state==='running'?'<p class="muted">正在核对公开来源，结果会逐条出现。</p>':'')+
   '<div class="row deskbar">'+button('jobList','查看名单与导出',j.id)+
    (local.length?button('jobAuto','按人预选并预览',j.id)+button('jobReview',j.offline?'模拟邀约':'为选中地址起草',j.id,'mini primary'):'')+
   '</div>'+field80.papers(j)
 }
 const wb=()=>typeof bench==='undefined'?null:bench
 let query='',limit=50,batch=null,importKey=''
 const matches=r=>(!wb()||wb().matches(r))&&(!query.trim()||[r.name,r.org,r.position,r.email,r.channel,r.title,r.tag,r.note].join(' ').toLowerCase().includes(query.trim().toLowerCase()))
 function filtered(){
  const items=rows.map((r,n)=>({r,n})).filter(x=>matches(x.r))
  if(wb()?.filters().view==='due')items.sort((a,b)=>a.r.due.localeCompare(b.r.due))
  return items
 }
 function renderContacts(){
  const tabs='<div class="contactScope82" role="group" aria-label="联系状态">'+
    button('fresh','未联系','',fresh?'mini tag':'mini')+button('all','全部','',fresh?'mini':'mini tag')+'</div>'+
    ((scope.role||scope.job||scope.trial)?button('contacts','全库'):'')+(batch&&!scope.trial&&scope.job!==batch.job?button('last','本次导入'):'')
  const controls=(scope.trial?'':button('import','导入 Excel / CSV','','primary')+button('batches','导入记录')+button('paper','论文取邮'))+button('export','导出 Excel','xlsx')+button('export','CSV','csv')
  return '<div class="row contactTop82"><input type="search" id="contactQuery" maxlength="150" aria-label="筛选邮箱名单" placeholder="姓名、公司、邮箱、标签或备注…" value="'+esc(query)+'"><div class="row contactTools82">'+controls+'</div></div>'+
   (wb()?.bar(scope.trial,tabs)||'<div class="row wbar">'+tabs+'</div>')+'<section id="hits">'+hits()+'</section>'+
   '<div class="row sticky">'+button('pick','批量勾选 · 最多 40')+button('clear','清空选择')+'<span id="selectedCount">已选 '+selection.size+'</span><div class="grow"></div>'+
   '<select aria-label="邀约岗位" id="inviteRole">'+optionsFor(roleId,true)+'</select>'+button('prepare',scope.trial?'模拟邀约':'生成邀约','','primary')+'</div>'
 }
 function hits(){
  const visible=filtered()
  const content=wb()?.display(visible,selection)
  if(content)return content
  return '<div class="row deskbar"><small>'+visible.length+' 个地址 · 导出当前筛选结果</small></div>'+
   (visible.length?'<div class="contactlist">'+visible.slice(0,limit).map(({r,n})=>'<div class="leadrow">'+
   '<input type="checkbox" data-select="'+n+'" aria-label="选择 '+esc(r.email)+'" '+(selection.has(r.email)?'checked ':'')+(r.conflict||r.state!=='new'?'disabled':'')+'>'+
   button('evidence','<b>'+esc(r.name||'未填姓名')+'</b><small>'+esc([r.org,r.position,r.tag,r.due].filter(Boolean).join(' · ')||r.title)+'</small>',n,'leadname')+
   '<div class="addrcell">'+esc(r.email)+'<small>'+esc(r.channel)+(r.papers?' · '+r.papers+' 篇':'')+'　'+href(r.url,'来源')+'</small></div>'+
   (r.conflict?mark('姓名冲突','amber'):r.state==='new'?mark(r.verified?'已核实':'待核对',r.verified?'green':''):badge(r.state))+
   button('copy','复制',n,'mini')+button('evidence','查看',n,'mini')+'</div>').join('')+'</div>':empty('没有匹配的地址。可清除筛选，切换到全部或导入名单。'))+
   (visible.length>limit?button('more','再展开 '+Math.min(50,visible.length-limit)+' 条 · 共 '+visible.length+' 条'):'')
 }
 function redrawHits(){
   wb()?.dispose()
   $('hits').innerHTML=hits()
   wb()?.mount(filtered(),selection,labels)
   $('selectedCount').textContent='已选 '+selection.size
 }
 document.addEventListener('input',e=>{
   if(e.target.id==='contactQuery'){
     query=e.target.value;limit=50;$('deskScroll').scrollTop=0
     // No invisible recipients on a new search.
     selection.clear();redrawHits()
   }
 })
 function importPanel(){
  importKey=''
  modal('导入邮箱名单','<p>选择 Excel 工作簿或 CSV 文件，最大 5 MB。只在本机读取，原文件保持不变。</p>'+
   '<label class="entryfield">名单文件<input type="file" id="listFile" accept=".xlsx,.csv"></label>'+
   '<label class="entryfield">关联邀约岗位 · 选填<select id="listRole"><option value="">暂不关联</option>'+active().filter(r=>!r.demo).map(r=>opt(r,roleId)).join('')+'</select></label>'+
   '<p class="muted">读取所有可见工作表，跳过公式。表中的岗位作为人选现职。缺失的姓名或现职留空，无有效邮箱的记录跳过。旧版 .xls 请先另存为 .xlsx。</p>'+
   button('inspect','识别并预览','','primary'))
 }
 async function inspect(){
  const input=$('listFile'),file=input.files?.[0],chosen=$('listRole').value
  if(!file||!/\.(csv|xlsx)$/i.test(file.name)||file.size>5242880)return notify('请选择 5 MB 以内的 .xlsx 或 .csv 文件。')
  const data=await new Promise((ok,fail)=>{
   const reader=new FileReader()
   reader.onload=()=>ok(reader.result.split(',')[1]);reader.onerror=()=>fail(new Error('文件读取失败'))
   reader.readAsDataURL(file)
  })
  if(input!==$('listFile')||!$('modal').open)return
  const p=await call('import-preview',{ext:file.name.split('.').pop(),file:data,role:chosen})
  if(input!==$('listFile')||!$('modal').open)return
  importKey=p.token
  const names={combined:'公司及职位',name:'姓名',first:'名',last:'姓',email:'邮箱',position:'现职',org:'公司'}
  modal('核对导入 · '+esc(p.total)+' 行','<b>'+esc(file.name)+'</b><p>新增 '+p.added+' 个邮箱，补全或关联 '+p.filled+' 个。'+esc(chosen?'关联岗位 · '+role(chosen)?.label:'不关联岗位')+'</p>'+
   '<small>无有效邮箱 '+p.skipped+' 行 · 表内重复 '+p.repeats+' 次 · 库内已有 '+p.duplicates+' 个 · 跳过姓名冲突 '+p.conflicts+' 个</small>'+
   '<div class="card">'+p.sheets.map(s=>'<small>'+esc(s.sheet)+' · '+s.rows+' 行　'+(s.fields.map(k=>names[k]).join(' / ')||'无已知字段')+'</small>').join('')+'</div>'+
   (p.token?'<p>待入库样例 · 前 '+p.sample.length+' 条</p><div class="samples">'+p.sample.map(r=>'<div><b>'+esc(r.name||'—')+'</b>　'+esc(r.email)+'<small>'+esc([r.org,r.position].filter(Boolean).join(' · ')||'—')+'</small></div>').join('')+'</div>':'<p>没有可写入的新信息。</p>')+
   '<div class="row sticky">'+button('import','重选文件')+(p.token?button('confirmImport','确认导入 '+(p.added+p.filled)+' 个地址','','primary'):'')+'</div><small>导入不会发送邮件，已有投递和不再联系记录保留。</small>')
 }
 function pick(){
   const keys=new Set()
   for(const r of rows)if(selection.has(r.email))r.signatures.forEach(k=>keys.add(k))
   const data=filtered()
   for(const {r} of (wb()?.ordered(data)||data).slice(0,wb()?.layout()==='grid'?data.length:limit)){
     if(selection.size>=40)break
     if(r.state!=='new'||r.conflict||['sent','talk','referred','hold','closed'].includes(r.stage)||r.signatures.some(k=>keys.has(k)))continue
     selection.add(r.email);r.signatures.forEach(k=>keys.add(k))
   }
   redrawHits();notify('已选 '+selection.size+' 个地址 · 自动勾选仅包含待核对、拟邀约，跳过冲突和同一署名的备用邮箱')
 }
 function showEvidence(n){
  const r=rows[n]
  modal('核对地址', '<h2>'+esc(r.name)+'</h2><p>'+esc(r.email)+'</p><small>'+esc([r.org,r.position].filter(Boolean).join(' · '))+'</small><p>'+esc(r.title)+'</p>'+
    href(r.paper,'原始论文')+'<div class="card"><b>'+esc(r.why)+'</b><p>'+esc(r.excerpt)+'</p>'+r.links.map(u=>'<p>'+href(u,u)+'</p>').join('')+'</div>'+
    (r.conflict?'<p class="warn">同一地址关联多个署名，已阻止加入发送队列。</p>':'')+
    (scope.trial?'':button('block',r.state==='blocked'?'解除不再联系':'不再联系该地址',n)))
 }
 function pager(position=''){
  const {page:n,pages,total}=historyPage
  const go=(label,index)=>button('historyPage',label,index,'mini outline')
  return '<div class="row historyPager"><small>共 '+total+' 条</small>'+
    '<select aria-label="每页记录数" id="historySize'+position+'">'+[25,50,100].map(s=>'<option value="'+s+'" '+(queueSize===s?'selected':'')+'>'+s+' 条 / 页</option>').join('')+'</select>'+
    '<div class="grow"></div>'+(n>2?go('首页',1):'')+(n>1?go('上一页',n-1):'')+
    '<span aria-live="polite">'+n+' / '+pages+'</span>'+(n<pages?go('下一页',n+1):'')+(n<pages-1?go('末页',pages):'')+'</div>'
 }
 function renderQueue(){
  const data=D(),c=data.counts,tasks=historyPage.rows
  return actions(btn('r-open','联络助理'+(state.v7?.relay90?.total?' · '+state.v7.relay90.total:''),'mini tag')+btn('mail','写单封邮件'))+
   '<section class="metricset">'+[['排队中',(c.queued||0)+(c.sending||0)],['已接受',c.accepted||0],['已暂停',c.paused||0],['有回复',data.replies||0]].map(([t,n])=>'<div><small>'+t+'</small><b>'+n+'</b></div>').join('')+'</section>'+
   '<div class="row deskbar">'+button('control','暂停全部','pause')+button('control','继续队列','resume')+button('control','取消待发','cancel')+'<div class="grow"></div>'+(data.watch?button('watch','关闭定时检查'):'')+btn('r-setup','值守设置')+(!state.v7?.relay90?.tasks.mail?btn('r-headers','只读检查回复'):'')+'</div>'+
   '<p class="warn">'+esc(data.queueError)+'</p><small>'+esc(data.syncNote)+'</small>'+
   '<div class="row deskbar">'+[['all','全部'],['busy','处理中'],['reply','有回复'],['unknown','需核查'],...(offline?[['simulated','演练']]:[])].map(([v,t])=>button('filter',t,v,v===queueFilter?'mini tag':'mini')).join('')+'<div class="grow"></div>'+'</div>'+pager()+
   (tasks.length?tasks.map(q=>'<div class="ticket"><div>'+(q.single&&!q.hasBody?'<b>单封邮件</b>　'+esc(q.to):button('view','<b>'+esc(q.name)+'</b>　'+esc(q.to),q.id,'mini'))+'<small>'+stamp(q.at)+'　'+esc(q.subject)+'</small></div><div class="grow"></div>'+(q.trial?mark('演练'):'')+(!q.trial?btn('r-timeline','联络记录','mini',q.id):'')+badge(q.reply?'replied':q.state)+(['queued','paused'].includes(q.state)?button('cancel','取消',q.id):'')+'</div>').join(''):empty('还没有对应的发送记录。'))+
   (tasks.length>8?pager('Bottom'):'')
 }
 function leave(){
  wb()?.dispose()
  page='';revision++
  $('layout').classList.remove('showdesk');$('studio').hidden=true
  document.querySelectorAll('nav .deskactive').forEach(e=>e.classList.remove('deskactive'))
 }
 async function open(k,reset=true,poll=false){
  if(reset)$('deskScroll').scrollTop=0
  page=k
  if(reset)$('layout').classList.remove('open')
  const v=++revision
  $('layout').classList.add('showdesk');$('studio').hidden=false
  $('deskTitle').textContent={roles:'岗位信息库',contacts:scope.trial?'演练名单':wb()?.filters().view==='due'?'到期跟进':'邮箱名单',queue:'触达中心',relay:'联络助理'}[page]
  document.querySelectorAll('nav [data-a^="d-"]').forEach(e=>e.classList.toggle('deskactive',e.dataset.a==='d-'+(k==='relay'?'queue':k)))
  if(page==='relay'){wb()?.dispose();return relay90.show()}
  if(page==='queue'){
    const x=await call('dispatch-page',{page:queuePage,size:queueSize,filter:queueFilter})
    if(v!==revision)return
    historyPage=x;queuePage=x.page
  }
  if(page==='contacts'){
    const x=await call('directory',{...scope,fresh})
    if(v!==revision)return
    if(poll&&JSON.stringify(rows)===JSON.stringify(x.rows)&&$('contactQuery'))return
    rows=x.rows
    for(const a of selection)if(!rows.some(r=>r.email===a&&!r.conflict&&r.state==='new'&&matches(r)))selection.delete(a)
  }
  const input=document.activeElement?.id==='contactQuery'?document.activeElement:null
  const caret=input?.selectionStart
  wb()?.dispose()
  $('inside').innerHTML=page==='roles'?renderRoles():page==='contacts'?renderContacts():renderQueue()
  if(page==='contacts')wb()?.mount(filtered(),selection,labels)
  if(input&&page==='contacts'){$('contactQuery').focus({preventScroll:true});$('contactQuery').setSelectionRange(caret,caret)}
 }
 function update(){
  const prev=$('opening').value
  $('opening').innerHTML=optionsFor(prev)
  const n=(D().counts.queued||0)+(D().counts.sending||0)
  $('dispatchCount').textContent=n?' · '+n:''
  if(page)open(page,false,true).catch(e=>notify(e.message))
 }
 async function listFor(s={},selected=[],onlyFresh=true){
  wb()?.reset();query='';limit=50;selection=new Set(selected)
  scope=s;fresh=onlyFresh;roleId=s.role||(s.job?.startsWith('import-')?'':getJob(s.job)?.opening||$('opening').value||'')
  return open('contacts')
 }
 function showPreview(p,stats=''){
  review=p
  modal((p.trial?'模拟发送':'核对邀约')+' · '+p.messages.length+' 封',
   (stats?'<p class="muted">'+esc(stats)+'</p>':'')+'<b>'+esc(p.role)+'</b><p>发件人　'+esc(p.sender||'未设置，请先配置发件邮箱')+'</p>'+
   '<small>'+(p.messages[0].checkpoint?'已恢复本机草稿，请重新核对当前发件邮箱。':'')+'逐封核对姓名、来源和正文。修改后需重新生成预览。每封邮件单独投递。</small>'+
   '<div class="row"><label>邀约方式<select id="cta7" '+(p.messages[0].checkpoint?'disabled':'')+'>'+[['wechat','加微信 · 名片无微信时改为发简介'],['intro','先发岗位简介'],['call','约十分钟电话']].map(([v,t])=>'<option value="'+v+'" '+(p.cta===v?'selected':'')+'>'+t+'</option>').join('')+'</select></label>'+(p.messages[0].checkpoint?'':button('restartDraft','重新生成全批'))+'</div>'+
   p.messages.map((m,i)=>'<section class="card review">'+(m.checkpoint?'':button('removeDraft','移除',String(i)))+'<b>'+esc(m.name)+'　'+esc(m.to)+'</b><div class="row">'+href(m.paper,'论文')+href(m.evidence,'邮箱出处')+'</div><small>'+esc(m.excerpt)+'</small>'+
    '<input aria-label="主题" maxlength="180" id="subject'+i+'" value="'+esc(m.subject)+'"><textarea aria-label="正文" maxlength="8000" rows="10" id="body'+i+'">'+esc(m.body)+'</textarea>'+
    '<label><input type="checkbox" id="check'+i+'"> 已核对地址归属和这封邮件的内容</label></section>').join('')+
   '<div class="row sticky"><label><input type="checkbox" id="batchApproved"> 已核对整批 '+p.messages.length+' 封及其地址</label>'+(p.trial?'':button('park','稍后核对'))+button('revise','更新预览')+(p.sender?button('approve',p.trial?'确认模拟 · 不发信':'确认发送这 '+p.messages.length+' 封','','primary'):'<small>请从「插件 → 邮箱」连接发件邮箱</small>')+'</div>')
 }
 async function prepare(edits,cta=edits&&review?.cta||'wechat',stats=''){
  if(offline&&!scope.trial)return notify('请先在通用设置中关闭演练模式，再为正式名单创建邀约。')
  if(!selection.size)return notify('请先勾选地址。')
  if(!role(roleId)||role(roleId).archived)return notify('请先选择一个在招岗位。')
  showPreview(await call('prepare',{cta,role:roleId,job:scope.job||'',trial:!!scope.trial,addresses:[...selection],edits:edits||{}}),stats)
 }
 function launch(id){
  const r=role(id)
  switchTo(crypto.randomUUID())
  $('opening').value=id;$('strategy').value='role';$('period').value='all'
  fill(r.query,'search')
 }
 async function act(a,id=''){
  if(a==='relist')return open('contacts',false)
  if(a==='paper'||a.startsWith('w-'))return bench.act(a==='paper'?a:a.slice(2),id,{
   rows,query,fresh,draw:redrawHits,reload:()=>open('contacts',false),
   imported(x){batch={job:x.job,role:x.role};return listFor(batch,[],false)},
   set(v){fresh=v.fresh;query=v.q??query;selection.clear();limit=50;return open('contacts')}
  })
  const r=role(id)
  switch(a){
   case 'return':leave();return draw(false)
   case 'roles':archived=false;return open('roles')
   case 'active':case 'archived':archived=a==='archived';return open('roles')
   case 'newRole':return editRole()
   case 'editRole':return editRole(r)
   case 'me':return person()
   case 'saveMe':await call('profile',collect());$('modal').close();await refresh();return notify('已保存名片')
   case 'saveRole':await call('opening',{...collect(),id});$('modal').close();archived=false;await refresh();return open('roles')
   case 'archive':case 'restore':
    if(a==='archive'&&!confirm('归档后会取消该岗位尚未发出的邀约，保留所有记录。继续吗？'))return
    await call('archive',{id,archive:a==='archive'});return refresh()
   case 'launch':
    if(r.demo&&!offline)return
    if(offline&&!r.demo)return notify('请先在通用设置中关闭演练模式。')
    return launch(id)
   case 'demo':{
    if(!offline)return
    if(D().counts.simulated){
     if(!confirm('重置演练进度并保留全部历史记录，继续吗？'))return
     await call('clear-demo')
    }
    const demo=active().find(x=>x.demo)||await call('opening',{demo:true,label:'演练 · 推理系统',area:'LLM 推理优化',publicTitle:'推理系统工程师',city:'北京',keywords:'KV Cache,推理调度,LLM Serving',pitch:'团队希望在有限显存下提高并发与吞吐，正在探索更高效的缓存管理。',query:'检索推理服务与 KV Cache 方向的论文和作者。'})
    await refresh();launch(demo.id);return send()
   }
   case 'today':
    scope={};query='';limit=50;roleId='';selection.clear();bench.reset()
    return act('w-view','due')
   case 'contacts':return listFor()
   case 'roleList':return listFor({role:id,trial:!!r.demo})
   case 'collect':{
    const k=id.split(':')[0], job=getJob(k), range=ids(id)
    const selected=jobRows({...job,people:job.people.filter(p=>range.has(p.paper))}).map(r=>r.email)
    if(!selected.length)return notify('所选论文中没有已找到的邮箱。')
    return listFor({job:k,trial:job.offline},selected)
   }
   case 'jobAuto':{
    const job=getJob(id)
    await listFor({job:id,trial:job.offline},[],false)
    roleId=roleId||$('opening').value
    const groups=new Set(),stats={重复或备用:0,已联系或暂缓:0,待复核:0,超出批次:0}
    const existing=new Set(Object.values(D().identities||{}).filter(x=>x.first<job.created).map(x=>x.person))
    for(const r of rows){
     if(job.scope80?.fresh&&existing.has(r.person)){stats.重复或备用++;continue}
     if(r.conflict||!job.offline&&!r.verified&&!r.strong){stats.待复核++;continue}
     if(r.state!=='new'||r.stopPerson){stats.已联系或暂缓++;continue}
     if(groups.has(r.person)){stats.重复或备用++;continue}
     if(selection.size>=40){stats.超出批次++;continue}
     selection.add(r.email);groups.add(r.person)
    }
    redrawHits()
    const info=Object.entries(stats).map(([k,v])=>k+' '+v).join(' · ')
    if(!selection.size)return notify('没有可自动预选的地址，请核对来源后手选。'+info)
    if(!roleId||role(roleId)?.archived)return notify('已预选 '+selection.size+' 个地址，请选择岗位。'+info)
    return prepare(undefined,undefined,info)
   }
   case 'jobList':case 'jobReview':{
    const set=a==='jobReview'?[...(jobChoices[id]||[])]:[]
    if(a==='jobReview'&&!set.length)return notify('请先勾选要邀请的邮箱。')
    await listFor({job:id,trial:getJob(id).offline},set)
    if(a==='jobReview'&&set.length!==selection.size)return notify('已排除冲突或已联系的地址，请核对后再生成。')
    if(a==='jobReview'&&set.length&&roleId&&!role(roleId)?.archived)return prepare()
    return
   }
   case 'batches':{
     const {batches}=await call('imports')
     return modal('最近导入 · 最多 30 批',batches.length?batches.map(b=>button('batch',esc(stamp(b.stamp))+'　'+b.count+' 个地址 · '+esc(role(b.role)?.label||'未关联岗位'),b.job+'|'+b.role,'taskrow file')).join(''):empty('还没有已确认的导入记录。'))
   }
   case 'batch':{
     const [job,role]=id.split('|')
     batch={job,role};$('modal').close();return listFor(batch,[],false)
   }
   case 'import':return importPanel()
   case 'inspect':return inspect()
   case 'confirmImport':{
     const x=await call('import-commit',{token:importKey})
     batch={job:x.job,role:x.role};importKey='';$('modal').close()
     await listFor(batch,[],false);return notify('已导入 '+x.count+' 个地址，尚未发送')
   }
   case 'last':return listFor(batch,[],false)
   case 'copy':await navigator.clipboard.writeText(rows[id].email);return notify('已复制邮箱')
   case 'more':limit+=50;return redrawHits()
   case 'pick':return pick()
   case 'clear':selection.clear();return open('contacts',false)
   case 'fresh':case 'all':fresh=a==='fresh';selection.clear();return open('contacts')
   case 'evidence':return wb()&&!scope.trial?wb().detail(rows[Number(id)]):showEvidence(Number(id))
   case 'block':{const c=rows[id];await call('block',{email:c.email,enabled:c.state!=='blocked'});$('modal').close();await refresh();return open('contacts',false)}
   case 'export':{
    const x=await call('directory-export',{...scope,...wb()?.filters(),fresh,q:query,format:id})
    return download('TalentScholar-'+(scope.trial?'演练-':'')+'唯一邮箱.'+id,Uint8Array.from(atob(x.content),c=>c.charCodeAt(0)),id==='csv'?'text/csv':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
   }
   case 'prepare':roleId=$('inviteRole').value;return prepare()
   case 'restartDraft':
    if(review.messages[0].checkpoint)return notify('请撤销暂存稿后重新生成。')
    if(confirm('将替换本次预览中所有手动修改，重新生成邮件。继续？'))return prepare(null,$('cta7').value)
    return
   case 'park':case 'revise':case 'approve':case 'removeDraft':{
    const edits={},checked=[]
    let dirty=false
    review.messages.forEach((m,i)=>{
     const subject=$('subject'+i).value,body=$('body'+i).value
     if(m.subject!==subject||m.body!==body)dirty=true
     edits[m.to]={subject,body}
     if($('batchApproved').checked||$('check'+i).checked)checked.push(m.to)
    })
    const restored=review.messages[0].checkpoint
    if(a==='park'||(restored&&a==='revise')){
     if($('cta7').value&&$('cta7').value!==review.cta)return notify('请先核对邀约方式。')
     const saved=await api('relay90',{op:'park',token:review.token,edits})
     if(a==='revise')return restore(await api('relay90',{op:'resume',id:saved.id,rev:review.messages[0].checkpointRev+1}))
     review=null;selection.clear();$('modal').close();await refresh();await relay90.act('open');return notify('邀约已暂存，恢复后需重新审批')
    }
    if(a==='removeDraft'&&restored)return notify('要更换收件人，请在联络助理撤销整份草稿后重新选择。')
    if(a==='removeDraft'){
     selection.delete(review.messages[+id].to)
     if(!selection.size){review=null;$('modal').close();return open('contacts',false)}
     return prepare(edits)
    }
    if(a==='revise')return prepare(edits)
    if($('cta7').value&&$('cta7').value!==review.cta)return notify('邀约方式已改变，请先重新生成全批。')
    if(dirty)return notify('内容有改动，请先更新预览。')
    if(checked.length!==review.messages.length)return notify('请逐封核对收件人和正文。')
    const x=await call('approve',{token:review.token,checked,consent:review.trial?'simulate':'send-reviewed'})
    review=null;jobChoices={};selection.clear();$('modal').close()
    queueFilter='all';queuePage=1;await refresh();await open('queue');return notify(x.count+' 封已入队')
   }
   case 'queue':queueFilter='all';queuePage=1;return open('queue')
   case 'view':{
    const m=await call('message',{id})
    return modal('投递记录','<p class="pre">'+esc(m.sender+' → '+m.to+'\n\n'+m.subject+'\n\n'+m.body)+'</p>')
   }
   case 'control':case 'cancel':
    if((a==='cancel'||id==='cancel')&&!confirm('取消尚未发出的邮件？已在途的邮件无法撤回。'))return
    await call('control',a==='cancel'?{id,op:'cancel'}:{op:id});return refresh()
   case 'historyPage':queuePage=Number(id);return open('queue')
   case 'filter':queuePage=1;queueFilter=id;return open('queue',false)
   case 'watch':
    if(!D().watch&&!confirm('使用当前发件账号的 IMAP 授权，每 5 分钟只读检查最近 200 封来信的发件人及回复关联邮件头。不会读取正文。退出登录或断开邮箱会停止。开启吗？'))return
    await call('watch',{enabled:!D().watch});return refresh()
   case 'inbox':await call('inbox');await refresh();return notify('正在只读核对最近来信的邮件头')
  }
 }
 document.addEventListener('change',e=>{
  const t=e.target
  if(['historySize','historySizeBottom'].includes(t.id)){
    queueSize=Number(t.value);queuePage=1;open('queue').catch(e=>notify(e.message))
  }
  if(t.id==='inviteRole')roleId=t.value
  if(t.dataset.jobpick){
   const k=t.dataset.jobpick, set=jobChoices[k]??=new Set()
   t.checked?set.add(t.value):set.delete(t.value)
  }
  if(t.dataset.select!==undefined){
   if(t.checked&&selection.size>=40){t.checked=false;return notify('单批最多选择 40 个邮箱。')}
   const addr=rows[t.dataset.select].email
   t.checked?selection.add(addr):selection.delete(addr)
   $('selectedCount').textContent='已选 '+selection.size
  }
 })
 function restore(p){
  roleId=p.roleId;selection=new Set(p.messages.map(m=>m.to));scope={};showPreview(p)
 }
 return {restore,relay:()=>open('relay'),onRelay:()=>page==='relay',update,act,report,leave,label:s=>labels[s]||s}
})()
