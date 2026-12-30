'use strict'
// Private, account-scoped follow-up. Never build data actions from server-supplied HTML.
const bench=(()=>{
 const stages={new:'待核对',ready:'拟邀约',sent:'已触达',talk:'沟通中',wechat:'微信已加',call:'已约电话',referred:'已推荐',hold:'暂缓',closed:'已结案'}
 const layouts={grid:'表格',board:'看板',list:'列表'}
 const views={due:'到期跟进',reply:'已回复',attention:'需核查',papers:'论文取邮'}
 let grid=null,sort=[],columns=[],layout='grid',stage='',view='',trial=false,saved='',current=null,drag='',proof=null
 let slice=35,scroll=0
 const call=(a,d={})=>api('desk-'+a,d)
 const button=(a,label,id='',c='mini outline')=>btn('w-'+a,label,c,id)
 const opts=(obj,selected)=>Object.entries(obj).map(([k,v])=>'<option value="'+esc(k)+'" '+(k===selected?'selected':'')+'>'+esc(v)+'</option>').join('')
 const isDue=r=>r.due&&r.due<=state.desk.today&&r.stage!=='closed'&&r.state!=='blocked'
 const isFresh=r=>!r.conflict&&r.state==='new'
 const asDate=t=>new Date(t*1000).toLocaleString('zh-CN')
 const check=(r,n,set)=>'<input type="checkbox" aria-label="选择 '+esc(r.email)+'" data-select="'+n+'" '+(isFresh(r)?'':'disabled ')+(set.has(r.email)?'checked':'')+'>'
 function reset(){
  view=stage=saved='';slice=35;scroll=0;sort=[]
  layout='grid'
 }
 function filters(){return {view,stage}}
 function matches(r){
  if(stage&&stage!==r.stage)return false
  if(view==='due')return isDue(r)
  if(view==='reply')return r.state==='replied'
  if(view==='attention')return r.conflict||['unknown','rejected'].includes(r.state)
  if(view==='papers')return !!r.hasPaperSource
  return true
 }
 function bar(isTrial,tabs=''){
  trial=!!isTrial
  if(trial)layout='list'
  const custom=state.desk.views||[]
  return trial?'':'<div class="row wbar"><div class="segment">'+Object.entries(layouts).map(([k,v])=>button('layout',v,k,k===layout?'mini on':'mini')).join('')+'</div>'+
   '<select id="wStage" aria-label="跟进阶段"><option value="">所有阶段</option>'+opts(stages,stage)+'</select>'+
   '<select id="wView" aria-label="快捷筛选"><option value="">快捷筛选</option>'+opts(views,view)+'</select>'+tabs+
   '<div class="grow"></div>'+(custom.length?'<select id="wSaved" aria-label="我的视图"><option value="">我的视图</option>'+custom.map((v,i)=>'<option value="'+i+'" '+(v.name===saved?'selected':'')+'>'+esc(v.name)+'</option>').join('')+'</select>':'')+
   (layout==='grid'?button('reset','复位列','','mini muted'):'')+button('save','保存视图')+(saved?button('remove','删除视图'):'')+'</div>'
 }
 function display(items,set){
  if(trial||layout==='list'||!items.length)return ''
  if(layout==='grid'&&window.ScholarGrid)return '<div id="grid"></div>'
  if(layout!=='board')return ''
  return '<small>'+items.length+' 个地址 · 拖动卡片后核对并保存阶段，跟进信息仅自己可见。</small><section class="lanes">'+Object.entries(stages).filter(([k])=>!stage||k===stage).map(([k,v])=>{
   const group=items.filter(x=>x.r.stage===k).sort((a,b)=>(a.r.due||'9999').localeCompare(b.r.due||'9999'))
   return '<section class="lane st-'+k+'" data-lane="'+k+'"><h3><i></i>'+v+' <small>'+group.length+'</small></h3>'+
    group.slice(0,slice).map(({r,n})=>'<div draggable="true" data-drag="'+n+'" class="personTile"><div class="row">'+check(r,n,set)+button('detail','<b>'+esc(r.name||'未填姓名')+'</b>',n,'tileName')+'</div><small>'+esc([r.org,r.position].filter(Boolean).join(' · ')||r.channel)+'</small><p>'+esc(r.email)+'</p>'+
    (r.tag?'<span class="pill">'+esc(r.tag)+'</span>':'')+(r.due?'<small class="'+(isDue(r)?'warn':'')+'">跟进　'+esc(r.due)+'</small>':'')+
    (r.conflict?'<small class="warn">姓名冲突</small>':r.state==='blocked'?'<small class="warn">不再联系</small>':'')+'</div>').join('')+
    (group.length>slice?button('expand','展开更多'):'')+'</section>'
  }).join('')+'</section>'
 }
 function dispose(){
  if(!grid)return
  const old=grid;grid=null
  if(old.initialized){
   scroll=old.element.querySelector('.tabulator-tableholder')?.scrollTop||0
   columns=old.getColumns().map(c=>[c.getField(),c.getWidth()])
   sort=old.getSorters().map(s=>({column:s.field,dir:s.dir}))
   old.destroy()
  }else old.on('tableBuilt',()=>old.destroy())
 }
 function mount(items,set,labels){
  const host=$('grid')
  if(!host||layout!=='grid'||trial||!window.ScholarGrid||!items.length)return
  const field=(title,key,width,formatter)=>({title,field:key,width,minWidth:78,sorter:'string',
   formatter:formatter||((c)=>esc(c.getValue()||'—'))})
  const defs=[
    {title:'',field:'_choose',headerSort:false,width:42,minWidth:42,resizable:false,formatter:c=>check(c.getData(),c.getData()._n,set)},
    field('姓名','name',130,c=>button('detail',esc(c.getValue()||'未填姓名'),c.getData()._n,'gridName')),
    field('邮箱 · 点击复制','email',225,c=>btn('d-copy',esc(c.getValue()),'gridMail',c.getData()._n)),
    field('进度','stageLabel',102,c=>button('detail',esc(c.getValue()),c.getData()._n,'stageBtn st-'+c.getData().stage)),
    field('下次跟进','due',118,c=>button('detail',esc(c.getValue()||'＋ 安排'),c.getData()._n,isDue(c.getData())?'mini warn':'mini')),
    field('公司 / 机构','org',156),field('职位','position',144),
    field('状态','_state',115),field('标签','tag',115),field('出处','channel',129),field('代表作','title',240)]
  const map=new Map(columns.map(([f,w],i)=>[f,{w,i}]))
  if(map.size){
   defs.sort((a,b)=>(map.get(a.field)?.i??100)-(map.get(b.field)?.i??100))
   for(const c of defs)if(map.get(c.field)?.w)c.width=map.get(c.field).w
  }
  try{
   const table=grid=new window.ScholarGrid(host,{index:'email',height:'100%',layout:'fitData',rowHeight:43,
    movableColumns:true,initialSort:sort,columns:defs,
    data:items.map(({r,n})=>({...r,_n:n,_state:r.conflict?'姓名冲突':labels[r.state]||r.state}))})
   table.on('tableBuilt',()=>{if(table===grid&&scroll)host.querySelector('.tabulator-tableholder').scrollTop=scroll})
  }catch(err){layout='list';grid=null;notify('表格载入失败，已切回列表');action('d-relist')}
 }
 function ordered(items){
  if(!grid?.initialized)return items
  const byEmail=new Map(items.map(x=>[x.r.email,x]))
  return grid.getData('active').map(x=>byEmail.get(x.email)).filter(Boolean)
 }
 async function detail(r,target){
  if(!r)return
  const data=await call('crm-history',{email:r.email})
  current=r
  const link=u=>/^https?:\/\//i.test(u)?'<p><a target="_blank" rel="noopener noreferrer" href="'+esc(u)+'">'+esc(u)+' ↗</a></p>':''
  modal('跟进人选','<div class="row"><h2>'+esc(r.name||'未填姓名')+'</h2><span class="pill">'+esc(r.stageLabel)+'</span></div><p>'+esc(r.email)+'</p><small>'+esc([r.org,r.position,r.channel].filter(Boolean).join(' · '))+'</small>'+
   (r.alternates?.length?'<p>同人邮箱　'+esc(r.alternates.join(' · '))+'</p>':'')+btn('z-person','管理同人邮箱','outline mini',r.email)+
   (r.conflict?'<p class="warn">此邮箱关联多个姓名，已限制邀约。</p>':'')+
   (r.state==='blocked'?'<p class="warn">该地址已标记不再联系。</p>':'')+
   '<div class="duo"><label>跟进阶段<select id="wChosen">'+opts({auto:'随投递与回复更新',...stages},target||r.chosen)+'</select></label><label>下次跟进<input id="wDate" type="date" value="'+esc(r.due)+'"></label></div>'+
   '<label>标签<input id="wTag" maxlength="60" value="'+esc(r.tag)+'" placeholder="如 推理引擎 / 北美"></label>'+
   '<label>跟进备注<textarea id="wNote" maxlength="1200" rows="3" placeholder="记录沟通结论与下一步">'+esc(r.note)+'</textarea></label>'+
   '<div class="row">'+button('edit','保存跟进','','primary')+button('later','明天','1')+button('later','一周后','7')+button('later','清除提醒','0')+'</div>'+
   '<small>备注仅保存在本机，不写入邮件或导出表。结案会清除提醒，停止触达请设置不再联系。</small>'+
   '<details class="evidence"><summary>查看来源及核验信息</summary><p>'+esc(r.title)+'</p><p>'+esc(r.why)+'</p><p>'+esc(r.excerpt)+'</p>'+
   [...new Set([r.paper,...r.links])].map(link).join('')+button('block',r.state==='blocked'?'解除不再联系':'不再联系该地址')+'</details>'+
   '<h2>活动记录</h2><small>投递记录按创建时间排列，显示当前状态。</small>'+
   data.events.map(e=>'<div class="wEvent"><small>'+esc(asDate(e.at))+'　'+esc(e.state?studio.label(e.state):'跟进变更')+'</small><div class="pre">'+esc(e.text)+'</div></div>').join('')+
   '<div class="wEvent"><small>'+esc(asDate(r.created))+'</small>'+esc(r.channel)+' · 记录来源</div>')
 }
 function paper(ref=''){
  proof=null
  const [key,i]=ref.split(':'),job=getJob(key),work=job?.results?.[i]
  const enabled=!!state.desk.pdfMode
  modal('论文取邮','<div class="row"><span class="pill '+(enabled?'green':'')+'">'+(enabled?'深搜 PDF 已启用':'深搜 PDF 已关闭')+'</span>'+button('probe','检测本机 GROBID')+button('mode',enabled?'关闭 PDF 深搜':'启用 PDF 深搜')+'</div>'+
    '<p class="muted">粘贴署名和 TEI 文件可直接用。文字型 PDF 可使用 pypdf。开启后，深搜每批最多下载 16 篇白名单公开 PDF 交给本机服务，可能增加耗时。</p>'+
    '<label>提取方式<select id="paperKind">'+opts({paste:'粘贴论文署名区',local:'PDF 首页 · 本地 pypdf',pdf:'上传论文 PDF · 本机 GROBID',tei:'上传 GROBID TEI XML'},'paste')+'</select></label>'+
    '<section id="paperText"><label>论文标题<input id="paperTitle" maxlength="350" value="'+esc(work?.title||'')+'"></label>'+
    '<label>署名作者 · 每人一行<textarea id="paperNames" rows="3">'+esc(work?.authors.join('\n')||'')+'</textarea></label>'+
    '<label>原文中的邮箱区<textarea id="paperEmails" rows="3" maxlength="30000" placeholder="{ada.demo,ben.sample}@lab.edu"></textarea></label>'+
    '<label>原文网址 · 选填<input id="paperUrl" value="'+esc(work?.url||'')+'"></label></section>'+
    '<section id="paperUpload" hidden><input type="file" id="paperFile" accept=".pdf,.tei,.xml"><small>PDF ≤ 12 MB，TEI ≤ 1.5 MB。只选择获准使用的公开论文。</small></section>'+
    '<label>关联邀约岗位<select id="paperRole"><option value="">暂不关联</option>'+state.desk.roles.filter(v=>!v.demo&&!v.archived).map(v=>'<option value="'+esc(v.id)+'" '+(v.id===job?.opening?'selected':'')+'>'+esc(v.label)+'</option>').join('')+'</select></label>'+
    '<div class="row">'+button('extract','提取并预览','','primary')+btn('close','取消')+'</div><small>仅处理已列出的地址，不推测不存在的邮箱。请逐条核验作者归属。</small>')
 }
 async function extract(){
  const el=$('paperKind'),kind=el.value,d={kind,role:$('paperRole').value}
  if(kind==='paste')Object.assign(d,{authors:$('paperNames').value,title:$('paperTitle').value,text:$('paperEmails').value,url:$('paperUrl').value})
  else{
   const file=$('paperFile').files?.[0]
   if(!file||file.size>(kind!=='tei'?12582912:1500000))return notify('请选择符合大小限制的文件。')
   d.file=await new Promise((ok,fail)=>{
    const reader=new FileReader()
    reader.onload=()=>ok(reader.result.split(',')[1]);reader.onerror=()=>fail(new Error('文件读取失败'))
    reader.readAsDataURL(file)
   })
  }
  if(el!==$('paperKind')||!$('modal').open)return
  notify('正在本机解析，请稍候…')
  if(kind==='local'){
   const x=await api('v7-pdf-text',d)
   el.value='paste';el.dispatchEvent(new Event('change',{bubbles:true}))
   $('paperEmails').value=x.text
   return notify('已提取首页。请核对标题、作者并保留署名区后再次预览。')
  }
  const p=await call('paper-preview',d)
  if(el!==$('paperKind')||!$('modal').open)return
  proof=p
  modal('核对论文署名','<h2>'+esc(p.sample[0]?.title||'本次没有新增记录')+'</h2><p>新增 '+p.added+' · 补全或追加出处 '+p.filled+' · 已有 '+p.duplicates+' · 跳过冲突 '+p.conflicts+'</p>'+
    p.sample.map((r,i)=>'<label class="paperPick"><input type="checkbox" id="proof'+i+'"><span><b>'+esc(r.name)+'</b>　'+esc(r.email)+'<small>'+esc(r.org)+'　'+esc(r.why)+'</small></span></label>').join('')+
    '<div class="row sticky">'+(p.token?button('commit','仅导入已勾选的署名','','primary'):'')+btn('close','取消')+'</div>')
 }
 async function act(a,id,ctx){
  switch(a){
   case 'paper':return paper(id)
   case 'probe':await call('paper-check');return notify('本机 GROBID 已就绪')
   case 'mode':{
    const enabled=!state.desk.pdfMode
    await call('paper-mode',{enabled});state.desk.pdfMode=enabled
    const b=$('panel').querySelector('[data-a="w-mode"]')
    if(b){b.textContent=enabled?'关闭 PDF 深搜':'启用 PDF 深搜';b.parentNode.querySelector('.pill').textContent=enabled?'深搜 PDF 已启用':'深搜 PDF 已关闭'}
    return notify('本账号的 PDF 深搜偏好已保存')
   }
   case 'extract':return extract()
   case 'commit':{
    const addresses=proof.sample.filter((_,i)=>$('proof'+i).checked).map(x=>x.email)
    if(!addresses.length)return notify('请先核对并勾选署名。')
    const result=await call('import-commit',{token:proof.token,addresses})
    proof=null;$('modal').close();return ctx.imported(result)
   }
   case 'layout':layout=id;saved='';return ctx.set({fresh:id==='board'?false:ctx.fresh})
   case 'reset':dispose();sort=[];columns=[];scroll=0;return ctx.draw()
   case 'expand':slice+=35;return ctx.draw()
   case 'detail':return detail(ctx.rows[+id])
   case 'later':{
    const date=new Date(state.desk.today+'T00:00:00Z');date.setUTCDate(date.getUTCDate()+Number(id))
    $('wDate').value=id==='0'?'':date.toISOString().slice(0,10);return
   }
   case 'edit':
    await call('crm-edit',{email:current.email,rev:current.rev,chosen:$('wChosen').value,due:$('wDate').value,tag:$('wTag').value,note:$('wNote').value})
    $('modal').close();await refresh();await ctx.reload();return notify('已保存跟进')
   case 'block':
    if(!confirm(current.state==='blocked'?'确认解除不再联系？':'设置不再联系并取消此地址未发送的队列？'))return
    await call('block',{email:current.email,enabled:current.state!=='blocked'})
    $('modal').close();await refresh();return ctx.reload()
   case 'save':
    return modal('保存名单视图','<p>保存当前关键词、阶段、快捷筛选和布局。下次可在其他名单中复用。</p><input maxlength="32" id="viewName" value="'+esc(saved)+'" placeholder="例如 本周待跟进">'+button('saveNow','保存视图','','primary'))
   case 'saveNow':case 'remove':{
    const name=a==='remove'?saved:$('viewName').value.trim()
    if((a==='remove'||state.desk.views.some(v=>v.name===name))&&!confirm(a==='remove'?'删除此视图？名单不受影响。':'覆盖同名视图？'))return
    const result=await call('crm-view',{name,delete:a==='remove',layout,stage,view,q:ctx.query,fresh:ctx.fresh})
    state.desk.views=result.views;saved=a==='remove'?'':name;$('modal').close();return ctx.reload()
   }
   case 'stage':stage=id;saved='';return ctx.set({fresh:false})
   case 'view':view=id;saved='';return ctx.set({fresh:false})
   case 'saved':{
    if(!id){reset();return ctx.set({fresh:false,q:''})}
    const s=state.desk.views[+id]
    if(!s)return
    stage=s.stage;view=s.view;layout=s.layout;saved=s.name
    return ctx.set(s)
   }
   case 'drop':{
    const [n,k]=id.split(':')
    return detail(ctx.rows[+n],k)
   }
  }
 }
 document.addEventListener('change',e=>{
  const t=e.target
  if(t.id==='paperKind'){$('paperText').hidden=t.value!=='paste';$('paperUpload').hidden=t.value==='paste'}
  const a={wStage:'stage',wView:'view',wSaved:'saved'}[t.id]
  if(a)action('w-'+a,t.value).catch(e=>notify(e.message))
 })
 document.addEventListener('dragstart',e=>{
  const tile=e.target.closest('[data-drag]')
  if(tile){drag=tile.dataset.drag;e.dataTransfer.setData('text/plain','TalentScholar');e.dataTransfer.effectAllowed='move'}
 })
 document.addEventListener('dragover',e=>{if(drag&&e.target.closest('[data-lane]'))e.preventDefault()})
 document.addEventListener('drop',e=>{
  const lane=e.target.closest('[data-lane]')
  if(lane&&drag){e.preventDefault();action('w-drop',drag+':'+lane.dataset.lane).catch(e=>notify(e.message))}
  drag=''
 })
 document.addEventListener('dragend',()=>{drag=''})
 return {layout:()=>layout,bar,display,filters,reset,matches,mount,ordered,dispose,act,detail}
})()

