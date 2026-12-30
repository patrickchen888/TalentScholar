'use strict';
// Only Start.cmd supplies this one-time fragment. No geometry or identifier goes online.
if(typeof location!=='undefined' && /^#ts-window-[0-9a-f]{16}$/.test(location.hash)){
 const before=document.title
 document.title='TalentScholar · '+location.hash.slice(11)
 try{history.replaceState(null,'',location.pathname+location.search)}catch{}
 setTimeout(()=>{document.title=before},1800)
}
const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name=session]').content;
const icons={
 pencil:'M14 5l5 5M4 20l5-1 12-12-5-5L4 14zM12 20h9',
 archive:'M3 4h18v4H3z M5 8v12h14V8 M10 12h4',
 trash:'M3 6h18 M9 6V3h6v3 M5 6l1 15h12l1-15 M10 10v7 M14 10v7',
 dial:'M3 18a10 10 0 1 1 18 0 M12 14l5-6 M11 14a1 1 0 1 0 2 0 1 1 0 1 0-2 0',
 calendar:"M4 5h16v16H4zM4 10h16M8 3v4m8-4v4M9 15l2 2 4-4",
 install:'M4 5h16v11H4zM9 20h6M12 7v6m-3-3 3 3 3-3',
 key:'M14 14a6 6 0 1 0-4-4l-8 8v4h4v-3h3v-3h3zM16 7h.1',
 sun:'M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
 person:'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21v-2c0-7 16-7 16 0v2z',
 exit:'M10 4H4v16h6m-1-8h12m-4-4 4 4-4 4',
 plus:'M12 4v16M4 12h16',home:'M3 10 12 3l9 7v10H3ZM10 20v-7h4v7',
 mail:'M2 5h20v14H2ZM2 6l10 8L22 6',plug:'M8 3v5m8-5v5M6 8h12v4a6 6 0 0 1-12 0zM12 18v4',
 settings:'M10 2h4l1 3 3-1 3 4-2 3v2l2 3-3 4-3-1-1 3h-4l-1-3-3 1-3-4 2-3v-2L3 8l3-4 3 1z M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
 list:'M4 6h3v3H4zm0 10h3v3H4zM11 7h10m-10 10h10',send:'M12 20V4m-7 7 7-7 7 7',
 chat:'M4 19 3 21l1-5a8 8 0 1 1 4 3z',search:'M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0m-2 6 5 5'}
const icon=k=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[k]+'"/></svg>'
document.querySelectorAll('[data-icon]').forEach(e=>e.innerHTML=icon(e.dataset.icon))
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const btn=(a,t,c='outline mini',id='')=>'<button class="'+c+'" data-a="'+a+'" data-id="'+esc(id)+'">'+t+'</button>'
const name=x=>x?.startsWith('gpt-')?x.replace('gpt-','GPT-').replace('-mini',' mini'):x?.startsWith('grok')?x.replace('grok','Grok '):x==='pro'?'DS Pro':'DS Flash'
const statuses={queued:'排队中',running:'运行中',done:'完成',failed:'失败',cancelled:'已停止',interrupted:'已中断'}
const busy=j=>j&&['queued','running'].includes(j.state)
const tm=t=>new Date(t*1000).toLocaleTimeString('zh-CN',{hour12:false})
let state={jobs:[],mails:[]},thread='main',focused='',offline=false,mode='auto',submitting=false,pending='',msgTimer,version=0
const drafts=new Map(), examples=['找一批发表过大模型推理优化论文的作者，保留出处','搜索公开的 vLLM 推理调度技术文章','写一封邀请交流 AI Infra 的简短邮件']
const list=()=>state.jobs.filter(j=>j.thread===thread)
const slots=()=>[$('chat').value,$('exec').value]
if(innerWidth<=1090)$('layout').classList.add('noaside')
for(let key of ['chat','exec']){
 $(''+key).innerHTML='<option value="pro">DS Pro</option><option value="flash">DS Flash</option>'
 $(key).value=key==='chat'?'pro':'flash'
 $(key).onchange=()=>{trace()}
}
async function api(action,data={}){
 const r=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-TS-Session':token,'X-TS-Auth':authToken},body:JSON.stringify(data)})
 const d=await r.json()
 if(r.status===401||r.status===403){sessionStorage.removeItem('talentscholar.active');if(authToken)location.reload()}
 if(!r.ok)throw Error(d.error||'本地服务不可用')
 return d
}
function notify(t){
 if($('modal').open&&$('note')){$('note').textContent=t;$('note').scrollIntoView({block:'nearest'});return}
 clearTimeout(msgTimer);$('toast').textContent=t;msgTimer=setTimeout(()=>$('toast').textContent='',4700)
}
function modal(title,html){
 if(typeof pro!=='undefined')pro.dismiss()
 $('modalTitle').textContent=title
 $('panel').innerHTML=html+'<p class="warn" role="status" id="note"></p>'
 if(!$('modal').open)$('modal').showModal()
 $('modal').scrollTop=0
}
$('modal').onclose=()=>{if(!$('modal').open){$('panel').replaceChildren();pending=''}}
function options(){
 const boolean=$('strategy').value==='boolean'
 const use=boolean||['search','auto'].includes($('mode').value)
 $('opening').hidden=$('strategy').value!=='role'
 $('mode').hidden=boolean
 $('prompt').placeholder=boolean?'例如 ("LLM serving" OR vLLM) AND scheduling NOT survey':$('opening').hidden?thread==='main'&&!offline?'和顾问聊聊、直接搜索，或输入「新建会话帮我找…」':'描述要找的人或研究方向，也可以继续上轮对话…':'选择在招岗位，可在这里补充要求…'
 $('contactLimit').hidden=offline||!use
 $('deepWrap').hidden=$('contactLimit').hidden||!Number($('contactLimit').value)
 $('period').hidden=!use
}
$('mode').onchange=$('strategy').onchange=$('deep').onchange=$('contactLimit').onchange=options
function settings(){
 if(state.v7)return pro.keys()
 modal('API及密钥','<h2>DeepSeek 官方 API</h2><div class="row"><span class="tag">对话 · '+name(slots()[0])+'</span><span class="tag">执行 · '+name(slots()[1])+'</span></div>'+
 '<p class="muted">每个账号独立设置。保存后在同一本机用户下重新登录会自动恢复在线模式。测试两个角色会产生少量费用。</p>'+
 '<input type="password" autocomplete="off" id="secret" placeholder="'+(state.configured?'已配置。留空保持原密钥':'粘贴 DeepSeek API Key')+'">'+
 (state.canRemember?'<label><input id="remember" type="checkbox" checked> 在这台电脑加密记住新填的 Key</label><small>'+esc(state.vaultError||(state.remembered?'当前 Key 已保存':state.saved?'正在临时使用新 Key，原有已保存配置仍保留':'使用本机凭据加密保存。'))+'</small>':'<small>当前环境仅支持本次会话使用。</small>')+
 '<div class="row">'+btn('saveKey','启用在线模式','primary')+btn('probe','测试两个角色')+(state.configured||state.saved?btn('forget','删除已保存及当前密钥'):'')+'</div>'+
 '<p class="muted">在线模式将公开需求及当前会话最多 3 轮在线上下文传给 DeepSeek。请勿输入真实联系人、客户需求或密钥。清除密钥不会撤销已提交任务。</p>'+
 '<hr><h2>发件邮箱 · 可选</h2><p class="muted">推荐在「插件」连接邮箱并验证收发。保存时不联网，发送时才验证。仅在本次登录有效。更换或断开邮箱会取消待发队列。</p>'+
 (state.sender?'<p class="ok">'+esc(state.sender)+'</p>':'')+
 '<select id="service"><option value="qq">QQ 邮箱</option><option value="163">网易 163</option><option value="gmail">Gmail</option></select>'+
 '<input id="sender" type="email" placeholder="发件地址" autocomplete="off"><input type="password" id="appPass" placeholder="SMTP 授权码" autocomplete="off">'+
 '<div class="row">'+btn('smtp','保存邮箱设置')+(state.sender?btn('disconnect','断开邮箱'):'')+'</div>')
}
function connection(){
 if(state.v7)return pro.plugins()
 modal('工具与连接','<p>已注册的工具由本机程序调用。模型只能提出检索请求和撰写草稿。</p>'+
 [['联合论文检索','综合 arXiv 和 Crossref，按题名合并。'],['Crossref','按 DOI 和论文元数据查找作者，最多 15 条。仅期刊不代表顶刊。'],
 ['arXiv','检索预印本元数据，最多 15 条。预览 PDF 时浏览器会连接 arXiv。'],
 ['DeepSeek Search','用同一把 Key 查询公开网页，最多 10 条。不会自动打开结果页。'],
 ['SMTP / EML','导出邮件或在预览中逐封审批。发件账号 '+(state.sender?'已配置':'未连接')+'。'],
 ['飞书 · 预留','预留消息验签、事件去重及结果回传接口。'],
 ['MCP / A2A · 预留','协议桥接未启用。模型无权自行添加工具或运行脚本。']].map(([n,t])=>'<div class="card"><b>'+n+'</b><small>'+t+'</small></div>').join('')+'<small>从左下角头像进入「API及密钥」</small>')
}
function home(){
 if(state.v7?.advisor&&thread==='main'&&!offline)return advisor.welcome()
 return '<section class="welcome frame"><div class="kicker">TALENT RESEARCH</div><h1>想找哪个方向的研究者？</h1>'+
 '<p>'+(offline?'当前使用虚构样本。关闭演练模式后可进行在线检索。':'输入公开的技术方向。助手会保留原始出处，方便你逐条核对。')+'</p>'+
 examples.map((v,i)=>'<div>'+btn('example',icon(i===2?'mail':'search')+v,'outline',i)+'</div>').join('')+
 '<div class="row">'+(offline?'<small>结束演练请前往「通用设置」</small>'+btn('d-demo','体验离线流程','mini'):'<small>自动检索论文索引和已启用的公开网页。</small>')+'</div></section>'
}
const seen=new Set(), picked=new Map(), expanded=new Set(), scopes=new Map()
let topic='', queue=[], qi=0
const getJob=id=>state.jobs.find(j=>j.id===id)
function shortTitle(j){
 if(!j)return '新会话'
 const s=j.text.replace(/\s+/g,' ').trim()
 const parts=[]
 if(/本周|这周/.test(s))parts.push('本周')
 for(const [rx,t] of [[/ai\s*infra/i,'AI Infra'],[/kv\s*cache/i,'KV Cache'],[/训推|训练.*推理|推理.*训练/,'训推'],[/分布式训练/,'分布式训练'],[/推理加速|推理优化/,'推理优化'],[/调度/,'调度'],[/多模态/,'多模态'],[/强化学习/,'强化学习'],[/后训练/,'后训练'],[/顶刊/,'顶刊'],[/顶会/,'顶会']]){
  if(rx.test(s)&&parts.length<3)parts.push(t)
 }
 let text=parts.some(t=>t!=='本周'&&t!=='顶刊'&&t!=='顶会')?parts.join(' '):s.replace(/^(请|帮我|给我|我想|查找|搜索|找一批|找一下|搜集|一下|最近|整理|关于|一批|请你)+/,'').split(/[，。；！？,;!?\n]/)[0]||s
 if(j.mode==='draft'||j.intent==='draft')text='邀约 · '+text
 return [...text].length>16?[...text].slice(0,15).join('')+'…':text
}
function ids(key){
 if(!picked.has(key))picked.set(key,new Set())
 return picked.get(key)
}
const kindLabel=(j,k)=>k==='people'?'候选人线索':j.source==='web'&&!j.offline?'网页来源':'论文'
const leadFilters=new Map()
function leadLabel(p){
 if(p.notes.email)return '已核实'
 return ({match:'待核实',review:'待辨认',none:'未找到',skipped:'已跳过',error:'查询失败'})[p.lead?.status]||'待查询'
}
function leadStatus(j){
 if(!j.people.length||j.offline)return ''
 const b=j.batch||{},active=b.state==='running'
 const email=j.people.filter(p=>p.row[4]).length
 const review=j.people.filter(p=>p.lead?.status==='review'&&!p.notes.email).length
 const searched=j.people.filter(p=>p.lead?.status).length
 const filter=leadFilters.get(j.id)||'all'
 const chip=(k,label)=>btn('leadFilter',label,'mini '+(filter===k?'active':''),j.id+':'+k)
 const progress=b.state?'<div class="row"><small class="'+(b.state==='error'?'warn':'')+'">'+esc(b.message)+' · 本批 '+b.done+'/'+b.total+' · 网页请求 '+b.calls+'</small></div>':''
 return '<section class="leadbox"><div class="row"><b>公开工作邮箱</b><small>有查询记录 '+searched+'/'+j.people.length+' 条署名</small><div class="grow"></div>'+
 (active?btn('stopLookup','停止补查','mini outline',j.id):btn('lookup','查下一批','mini primary',j.id))+'</div>'+progress+
 '<div class="row filters">'+chip('all','全部')+chip('mail','有地址 '+email)+chip('review','待辨认 '+review)+chip('ready','已核实 '+j.people.filter(p=>p.notes.email).length)+
 '<small>点击姓名核对来源</small></div></section>'
}
function checkSources(p,r){
 const pos=p.ref.split('.')[1],oid=r?.orcids?.[pos],aid=r?.authorIds?.[pos]
 const direct=(/^(?:\d{4}-){3}\d{3}[\dX]$/.test(oid)?'<a target="_blank" rel="noopener noreferrer" href="https://orcid.org/'+oid+'">ORCID ↗</a>':'')+
 (/^A\d+$/.test(aid)?'<a target="_blank" rel="noopener noreferrer" href="https://openalex.org/'+aid+'">OpenAlex ↗</a>':'')
 const name=encodeURIComponent('"'+p.row[0]+'"')
 return '<p class="row">'+direct+'<a target="_blank" rel="noopener noreferrer" href="https://github.com/search?type=users&amp;q='+name+'">GitHub 搜索 ↗</a><a target="_blank" rel="noopener noreferrer" href="https://scholar.google.com/scholar?q='+name+'">Google Scholar ↗</a><a target="_blank" rel="noopener noreferrer" href="https://www.google.com/search?q='+name+'+research+homepage">个人主页 ↗</a><a target="_blank" rel="noopener noreferrer" href="https://www.google.com/search?q='+name+'+site%3Alinkedin.com%2Fin">公开档案 ↗</a></p>'
}
function evidencePanel(p,id){
 const lead=p.lead||{}
 const links=lead.pointers?.length?'<details><summary>可手工复核的网页引用 · 未确认归属</summary>'+lead.pointers.map(([u,t])=>'<p><a target="_blank" rel="noopener noreferrer" href="'+esc(u)+'">'+esc(t)+' ↗</a></p>').join('')+'</details>':''
 if(!lead.hits?.length)return links+'<p class="muted">公开邮箱 · '+leadLabel(p)+'</p>'
 return links+'<h2>公开邮箱线索</h2><small>请打开出处核对本人身份和用途。未验证可投递性。</small>'+lead.hits.map((h,i)=>
  '<div class="evidence"><b>'+esc(h.email)+'</b><small>'+esc(h.part)+' · '+esc(h.why)+'</small>'+
  '<p>'+esc(h.excerpt)+'</p><a href="'+esc(h.url)+'" target="_blank" rel="noopener noreferrer">'+esc(h.title)+' ↗</a><div class="row">'+
  btn('adopt','已核对，填入邮箱','mini outline',id+':'+i)+'</div></div>').join('')
}
async function findEmails(j,refs=null){
 if(!j||j.offline)return notify('请选择已完成的在线论文结果。')
 if(!state.configured||offline)return notify('请先在左下角头像 → API及密钥中启用在线模式。')
 const limit=Number($('contactLimit').value)||8
 if(refs&&refs.length>limit)return notify('本批最多 '+limit+' 条，请减少勾选或调整下方查询数量。')
 const response=await api('find-emails',{id:j.id,refs,limit,deep:!!$('deep').checked})
 await refresh()
 notify('已启动 '+response.count+' 条公开邮箱查询')
}
function lookupDialog(j,refs=null){
 if(!j)return notify('请先检索论文并获得作者署名。')
 if(offline||!state.configured)return settings()
 if(j.batch?.state==='running')return notify('本批正在查询，请稍候。')
 const n=Number($('contactLimit').value)||8
 if(refs&&refs.length>n)return notify('本批最多 '+n+' 条，请减少勾选或调整查询数量。')
 modal('补查公开工作邮箱','<b>'+esc(shortTitle(j))+'</b><p>将按原任务搜索渠道提交公开的论文署名、题名和来源机构，最多 '+(refs?refs.length:n)+' 条。本轮补查请求上限 '+(j.budget||64)+' 次。不提交手工备注、已填联系方式或客户要求。</p><small>全面深搜会继续补充其他地址。未勾选时从相关论文中依次选取待查作者。</small><div class="row">'+btn('confirmLookup','开始补查','primary',j.id)+btn('close','取消')+'</div>')
 pendingRefs=refs
}
let pendingRefs=null,firstLoad=true
function isFollowup(text){
 return text.length<=65&&/(邮箱|邮件地址|e-?mail)/i.test(text)&&/(怎么|没有|并无|没[有找搜查]|补|地址呢|邮箱呢|这些|他们|刚才|上一|上述|继续|都没|找不到|未找到|未搜到|为空|全空|一个都|再查)/.test(text)&&!/(发邮件|写信|起草|发一封|新论文|另找|换|最新|再来|重新找|别重复|公司)/.test(text)
}

function indices(j,k){
 const range=scopes.get(j.id)
 const f=leadFilters.get(j.id)
 return j[k].map((_,i)=>i).filter(i=>{
  if(k!=='people')return true
  const p=j.people[i]
  if(range&&!range.has(p.paper))return false
  if(f==='mail')return !!p.row[4]
  if(f==='review')return p.lead?.status==='review'&&!p.notes.email
  if(f==='ready')return !!p.notes.email
  return true
 })
}
const tick=(key,i,on,label)=>'<input type="checkbox" aria-label="'+esc(label)+'" data-pick="'+key+'" value="'+i+'" '+(on?'checked':'')+'>'
function table(j,k){
 const key=j.id+':'+k, arr=indices(j,k), sel=ids(key), person=k==='people', open=expanded.has(key)
 if(!arr.length)return person&&j.people.length?'<p class="muted">当前筛选暂无署名。'+btn('resetFilters','恢复全部','mini outline',j.id)+'</p>':''
 if(person&&j.batch?.state!=='running'){
  const rank=i=>j.people[i].notes.email?0:j.people[i].row[4]?1:j.people[i].lead?.hits?.length?2:3
  arr.sort((a,b)=>rank(a)-rank(b))
 }
 const show=open?arr:arr.slice(0,5), unit=person?' 条':' 篇'
 const head=person?['姓名','机构 · 职位','地区','邮箱','状态']:['标题','作者','发表','被引','相关度']
 const count=person?arr.filter(i=>j.people[i].row[4]).length:0
 const line=i=>{
  const r=person?j.people[i].row:j.papers[i], ref=key+':'+i, src=j.results[i]
  const fields=person?[r[0]+' 〉',[r[1],r[2]].filter(Boolean).join(' · '),r[3],r[4]||(j.people[i].lead?.hits?.[0]?.email||''),leadLabel(j.people[i])]:
   [r[0],src.authors.slice(0,3).join(', ')+(src.authors.length>3?' 等 '+src.authors.length+' 人':''),[r[3],r[4]].filter(Boolean).join(' · '),r[5],r[6]]
  return '<tr class="'+(sel.has(i)?'marked':'')+'"><td>'+tick(key,i,sel.has(i),'选择 '+r[0])+'</td><td>'+btn('detail','<b class="clip">'+esc(fields[0])+'</b>'+(!person?'<small>'+esc(r[1])+'</small>':''),'line',ref)+'</td>'+
   fields.slice(1).map((v,n)=>person&&n===2?'<td>'+btn('detail',esc(v||'—'),'mailcell',ref)+'</td>':'<td title="'+esc(v)+'"><span>'+esc(v===''?'—':v)+'</span></td>').join('')+'</tr>'
 }
 const extra=person?(!j.offline?btn('lookupPicked','查选中邮箱','mini outline',key):'')+btn('greet','打招呼','mini outline',key)+btn('invite','给选中的人写邮件','mini primary',key):btn('d-collect','查看所选论文邮箱','mini primary',key)
 return '<section class="result '+k+'" id="tbl'+j.id+k+'"><div class="bar">'+icon(person?'chat':'list')+'<b>'+kindLabel(j,k)+' · '+arr.length+unit+'</b><div class="grow"></div>'+
 (person?'<small>有邮箱 '+count+'</small>'+(scopes.has(j.id)?btn('clearScope','显示全部作者','mini',j.id):''):btn('files','文件','mini outline',j.id)+btn('d-jobList','唯一邮箱导出','mini outline',j.id))+'</div>'+
 '<div class="tablewrap"><table><thead><tr><th>'+tick(key,'all',arr.every(i=>sel.has(i)),'全选'+kindLabel(j,k))+'</th>'+head.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+show.map(line).join('')+'</tbody></table></div>'+
 '<div class="bar"><small>已选 '+sel.size+unit+'</small>'+(arr.length>5?btn('expand',open?'收起':'展开全部 '+arr.length+unit,'mini outline',key):'')+'<div class="grow"></div>'+btn('saveTable','导出表格','mini outline',key)+
 (person||j.people.length?extra.replaceAll('<button ',sel.size?'<button ':'<button disabled '):'')+'</div></section>'
}
function redrawTable(j,k){
 const el=$('tbl'+j.id+k)
 if(el)el.outerHTML=table(j,k)
}
document.addEventListener('change',e=>{
 const key=e.target.dataset.pick
 if(!key)return
 const [id,k]=key.split(':'),j=getJob(id),sel=ids(key),el=e.target
 const idx=el.value==='all'?indices(j,k):[Number(el.value)]
 for(const i of idx)el.checked?sel.add(i):sel.delete(i)
 const wrap=el.closest('.tablewrap'),left=wrap.scrollLeft
 redrawTable(j,k);$('tbl'+id+k).querySelector('.tablewrap').scrollLeft=left
})
function report(j){
 if(!j.papers?.length)return ''
 if(typeof studio!=='undefined'&&j.people.length)return studio.report(j)
 return leadStatus(j)+'<small>按论文逐条保留原署名 · 同名未合并 · 机构为发表时信息，待核实</small>'+table(j,'people')+table(j,'papers')
}
function diagnostics(j){
 const d=j.diagnostics||{},b=j.batch||{}
 const channels=['alex','arxiv','crossref','epmc','web','github'].filter(k=>d.channels?.[k]).map(k=>{
  const v=d.channels[k]
  return k+' '+Number(v.count)+(v.failed?'（失败 '+Number(v.failed)+'）':'')
 })
 const people=new Set(),identities=state.desk?.identities||{}
 for(const p of j.people||[]){
   for(const h of p.lead?.hits||[]){
     const who=identities[h.email.trim().toLowerCase()]
     if(!who?.conflict)people.add(who?.person||p.ref)
   }
 }
 const count=k=>j.results.filter(r=>r.pickedBy===k).length
 const pdf=b.pdfMode==='disabled'?'未启用':b.pdfMode==='shallow'?'未开全面深搜':b.pdfMode==='enabled'&&!b.pdfRequests?(b.state==='running'?'尚未请求':'未请求到可用链接'):(b.pdfParsed||0)+'/'+(b.pdfRequests||0)
 const emails=new Set((j.people||[]).flatMap(p=>(p.lead?.hits||[]).map(h=>h.email.trim().toLowerCase())))
 return ['TalentScholar 1.0.0-rc.4 · '+({boolean:'布尔',role:'岗位',fuzzy:'模糊'}[j.strategy]||'搜索'),
   channels.join(' / '),'原始 '+Number(d.raw)+' · 去重及日期过滤 '+Number(d.unique)+' · 规则处理后 '+Number(d.filtered)+' · 保留 '+j.results.length,
   j.results.some(r=>r.pickedBy)?'模型选中 '+count('model')+' · 本地补入 '+count('local')+' · 项目 '+count('project')+' · 条件核对 '+count('rule'):'入选 '+j.results.filter(r=>r.reason).length,
   '署名 '+(b.done||0)+'/'+(b.total||0)+' · 网页补查 '+(b.calls||0)+' · PDF '+pdf+' · 主页复核 '+(b.profilesRead||0),
   '不重复邮箱 '+emails.size+' · 有邮箱人选（排除冲突） '+people.size+(b.goal?' · 达标线索 '+(b.ready||0)+'/'+b.goal:''),
   '补查状态 '+({paused:'达到上限',running:'进行中',done:'完成',error:'异常',stopped:'停止'}[b.state]||'未开始')+(b.warning?' · 有渠道异常':'')].join('\n')
}
function job(j){
 const err=['failed','interrupted'].includes(j.state)
 return '<div class="job hue'+(parseInt(j.id[0],16)%3)+'" id="j'+j.id+'"><div class="bubble pre">'+(state.v7?.advisor&&j.thread==='main'&&!j.offline&&state.v7.advisor.mentor?'<small class="by75">'+esc(state.v7.advisor.mentor)+'</small>':'')+(j.material81?'<small class="by75">'+j.material81+' 份材料 · '+(j.images81?j.images81+' 张图片':'文字解读')+'</small>':'')+esc(j.text)+'</div><section class="report">'+
 '<div class="row"><b class="agent">● '+esc(state.v7?.advisor&&j.thread==='main'&&!j.offline?(state.v7.advisor.intern||'猎头实习生')+' · '+shortTitle(j):shortTitle(j))+'</b><small>'+(j.offline?'离线演练':j.local75?'本地摘录':j.material81?name(j.chat):name(j.chat)+' / '+name(j.exec))+' · '+tm(j.created)+'</small>'+
 btn('inspect',(j.batch?.state==='running'?'正在补查':statuses[j.state])+' 〉','mini '+(err?'warn':'muted'),j.id)+'</div>'+
 (j.query?'<small>检索词　'+esc(j.query)+'</small>':'')+
 (j.diagnostics&&!busy(j)?btn('diagnose','复制诊断','mini muted',j.id):'')+
 (busy(j)?btn('cancel','停止后续步骤','outline mini',j.id):'')+
 (j.material81&&(err||j.state==='cancelled')?'<small>请重新添加附件后再试</small>':err||j.state==='cancelled'?btn('retry','载入原需求','outline mini',j.id):'')+
 (typeof field80==='undefined'?'':field80.stage(j))+report(j)+(typeof field80!=='undefined'&&j.intent==='chat'&&j.answer?field80.prose(j.answer):'<p class="pre '+(err?'warn':'')+'">'+esc(j.answer||j.error||j.events.at(-1)[1])+'</p>')+
 (state.v7?.advisor&&j.thread==='main'&&!j.offline&&!busy(j)?advisor.links(j):'')+
 (j.official?.length?'<details><summary>官网线索 · 待核对论文署名</summary>'+j.official.map(x=>'<p><a href="'+esc(x.url)+'" target="_blank" rel="noopener noreferrer">'+esc(x.org+' · '+x.title)+'</a></p>').join('')+'</details>':'')+
 (j.draft?'<div class="card"><b>'+esc(j.draft.subject)+'</b><p class="pre">'+esc(j.draft.body)+'</p>'+btn('edit','编辑邮件','primary',j.id)+'</div>':'')+'</section></div>'
}
const original=r=>/^https?:\/\//.test(r.url)?'<a href="'+esc(r.url)+'" rel="noopener noreferrer" target="_blank">打开原链接 ↗</a>':offline?'虚构样本':'暂无原链接'
function pdfUrl(r){
 const m=r.url.match(/^https:\/\/(?:arxiv\.org\/(?:abs|pdf)\/|doi\.org\/10\.48550\/arxiv\.)(\d{4}\.\d{4,5}(?:v\d+)?)(?:\.pdf)?$/i)
 return m?'https://arxiv.org/pdf/'+m[1]:''
}
function sideChat(prefill=''){
 $('layout').classList.remove('noaside');$('layout').classList.add('wide')
 $('railTitle').textContent='侧边聊天'
 $('detail').hidden=false;$('trace').hidden=true
 $('detail').innerHTML=btn('tasks','‹ 返回任务','mini outline')+
 '<p>本会话的独立问答</p>'+
 '<section id="sideFeed"></section><textarea id="sideText" rows="5" maxlength="3000" placeholder="输入公开问题…">'+esc(prefill)+'</textarea>'+
 '<div class="row">'+btn('sideSend','提问','primary')+btn('sideEnd','回到主窗口','outline')+'</div>'
 renderSide()
 $('sideText').focus()
}
function renderSide(){
 if(!$('sideFeed'))return
 const side=state.jobs.filter(j=>j.thread==='side_'+thread)
 $('sideFeed').innerHTML=side.reverse().map(j=>'<div class="card"><b class="pre">'+esc(j.text)+'</b><p class="pre">'+esc(j.answer||j.error||statuses[j.state])+'</p></div>').join('')
 $('detail').scrollTop=$('detail').scrollHeight
}
function closeDetail(){
 $('detail').hidden=true;$('detail').replaceChildren();$('trace').hidden=false;$('railTitle').textContent='任务';$('layout').classList.remove('wide')
}
function showDetail(ref){
 const [id,k,n]=ref.split(':'),j=getJob(id),p=k==='people'?j.people[n]:null,i=p?p.paper:Number(n),r=j.results[i],row=j.papers[i]
 $('layout').classList.remove('noaside');$('layout').classList.add('wide')
 $('railTitle').textContent=p?'人选详情':'来源详情'
 $('trace').hidden=true;$('detail').hidden=false
 const author=p?(typeof field80==='undefined'?'<h2>'+esc(p.row[0])+'</h2>':field80.profile(j,p,r))+'<div id="clues">'+evidencePanel(p,ref)+'</div>'+(j.offline?'':btn('lookupOne','补查此人','mini outline',ref)+checkSources(p,r))+'<hr><small>以下补充资料仅保存在本机，不会交给模型。</small>'+
 [['company','机构 / 公司',p.row[1]],['position','职位'],['region','地区'],['email','已核实邮箱'],['bio','简介'],['language','中文沟通依据（本人自述或公开链接）'],['remark','备注']].map(([key,label,val])=>'<label>'+label+'<input maxlength="800" data-field="'+key+'" autocomplete="off" value="'+esc(val??p.notes[key]??'')+'"></label>').join('')+
 '<div class="row">'+btn('annotate','保存资料','primary',ref)+btn('single','保存并写邮件','outline',ref)+'</div><hr>':''
 $('detail').innerHTML=btn('tasks','‹ 返回任务','mini outline')+btn('files','话题文件','mini',id)+author+'<h2>'+esc(r.title)+'</h2><small>'+esc([row[3],r.date,row[5]!==''?'被引 '+row[5]:''].filter(Boolean).join(' · '))+'</small><p>'+esc(r.reason||r.note)+'</p>'+
 '<div class="row">'+original(r)+(pdfUrl(r)?btn('pdf','预览 PDF','mini outline',id+':'+i):'')+(j.offline?'':btn('d-paper','提取署名邮箱','mini outline',id+':'+i))+btn('discuss','讨论此文','mini outline',id+':'+i)+btn('write','按标题起草邀约','mini outline',id+':'+i)+'</div><div id="viewer"></div>'+
 '<hr><b>原始署名 · '+r.authors.length+'</b><p>'+j.people.map((item,index)=>item.paper===i?btn('detail',esc(item.row[0]),'mini outline',id+':people:'+index):'').join(' ')+'</p>'
 $('detail').scrollTop=0
 if(p)$('clues').dataset.ref=ref
}
function outreach(greeting=false){
 const o=queue[qi], row=o.row
 const note=row[0]+' 您好！关注到您署名的《'+row[10]+'》，想就相关研究和您交流十分钟。近期方便吗？'
 if(greeting)return modal('打招呼 · '+(qi+1)+' / '+queue.length,'<textarea id="greeting" rows="6">'+esc(note)+'</textarea><div class="row">'+btn('copy','复制文案','primary')+(qi+1<queue.length?btn('nextGreeting','下一位'):'')+'</div><small>仅复制到本机剪贴板，不会替你发送。</small>')
 edit({to:o.notes.email||'',subject:('研究交流邀请 · '+row[10]).slice(0,150),body:note},true)
}
async function saveFile(key,fmt){
 const [id,k]=key.split(':'),j=getJob(id)
 const selected=ids(key)
 const rows=k==='both'?[]:selected.size?[...selected]:indices(j,k)
 const r=await api('export',{id,kind:k,ids:rows,format:fmt})
 download('TalentScholar-'+(j.offline?'虚构样本-':'')+(k==='both'?'完整结果':kindLabel(j,k))+'-'+id.slice(0,8)+'.'+fmt,Uint8Array.from(atob(r.content),x=>x.charCodeAt(0)),fmt==='csv'?'text/csv;charset=utf-8':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
 $('modal').close()
}
function topics(jobs){
 $('topics').innerHTML=jobs.length?'<div class="row">'+(topic?btn('allJobs','返回全部','mini outline'):'')+
 jobs.slice(0,3).map(j=>btn('topic','● '+esc(shortTitle(j)),'mini chip hue'+(parseInt(j.id[0],16)%3)+(topic===j.id?' chosen':''),j.id)).join('')+'<div class="grow"></div>'+btn('topicList','话题 '+jobs.length,'mini')+btn('latest','↓ 最新','mini')+'</div>':''
}
function findJobs(local){
 const rows=local?list():state.jobs
 modal(local?'当前话题':'搜索全部会话','<input id="query" placeholder="搜索需求、论文或作者"><div id="matches"></div>')
 $('query').oninput=()=>{
  const q=$('query').value.trim().toLowerCase()
  $('matches').innerHTML=rows.filter(j=>[j.text,j.answer,...j.results.flatMap(x=>[x.title,...x.authors])].join(' ').toLowerCase().includes(q)).map(j=>btn(local?'topic':'go','<span class="clip">'+esc(shortTitle(j))+'　'+esc(j.text.slice(0,60))+'</span><small>'+statuses[j.state]+'</small>','taskrow',j.id)).join('')||'<small>未找到相关内容</small>'
 }
 $('query').oninput();$('query').focus()
}
function trace(){
 const j=state.jobs.find(x=>x.id===focused)||list()[0]
 $('trace').innerHTML='<div class="pair"><small>当前配置</small><span class="tag">'+(offline?'离线样本':'官方 API')+'</span></div><div class="frame">'+
 '<div class="pair">对话模型 <b>'+name(slots()[0])+'</b></div><div class="pair">执行模型 <b>'+name(slots()[1])+'</b></div></div>'+
 (j&&typeof field80!=='undefined'?field80.stage(j,true):'')+
 (j?'<div class="pair"><b>'+statuses[j.state]+'</b><small>'+j.tokens+' tokens</small></div><p class="muted">'+esc(j.text.slice(0,90))+'</p>'+
 j.events.map(([at,t])=>'<div class="event"><small>'+tm(at)+'</small>'+esc(t)+'</div>').join('')+
 '<small>任务 '+j.id.slice(0,10)+' · '+(j.offline?'样本':j.source)+'</small>':'<div class="card"><b>等待第一条需求</b><p class="muted">提交后可在这里查看角色调用、检索词、来源数量和模型用量。</p></div>')+
 '<div class="caption">近期任务 · '+state.jobs.filter(busy).length+' 进行中</div>'+
 state.jobs.slice(0,20).map(x=>btn('go','<span class="clip">'+esc(shortTitle(x))+'</span><small>'+(x.batch?.state==='running'?'正在补查':statuses[x.state])+'</small>','taskrow',x.id)).join('')
}
function nearBottom(){
 const el=$('scroll')
 return el.scrollHeight-el.scrollTop-el.clientHeight<100
}
function toggleJump(){$('jumpLatest').hidden=nearBottom()||!$('studio').hidden}
$('scroll').addEventListener('scroll',toggleJump,{passive:true})
window.addEventListener('resize',toggleJump)
function mainName(){return state.v7?.advisor?.intern?.trim()||'主会话'}
function draw(stick=true){
 if($('mainName90'))$('mainName90').textContent=mainName()
 if($('relayCount90'))$('relayCount90').textContent=state.v7?.relay90?.total?' · '+state.v7.relay90.total+' 待办':''
 const jobs=list(),old=$('scroll').scrollTop
 const expandedPapers=new Set([...document.querySelectorAll('#feed .job details[open]')].map(d=>d.closest('.job').id))
 const sessions=new Map()
 for(const j of state.jobs)if(j.thread!=='main'&&!j.thread.startsWith('side_'))sessions.set(j.thread,shortTitle(j))
 if(!state.v7)$('sessions').innerHTML=Array.from(sessions,([id,t])=>btn('thread',icon('chat')+'<span class="clip">'+esc(t)+'</span>',id===thread?'active':'',id)).join('')
 $('title').textContent=thread==='main'?mainName():sessions.get(thread)||'新会话'
 if(state.v7)pro.sidebar()
 if(!state.v7)$('title').title=jobs.at(-1)?.text||''
 if(topic&&!jobs.some(j=>j.id===topic))topic=''
 topics(jobs)
 $('filesBtn').hidden=!jobs.some(j=>j.papers?.length)
 if(typeof comfort!=='undefined')comfort.sync()
 $('keyflag').textContent=state.configured?'已配置':'未配置'
 $('modeTag').textContent=offline?'◌ 演练模式':state.configured?'● 在线':'待配置'
 $('modeTag').className=offline?'warn':'ok'
 $('feed').innerHTML=jobs.length?jobs.filter(j=>!topic||j.id===topic).reverse().map(job).join(''):home()
 for(const d of document.querySelectorAll('#feed .job details'))if(expandedPapers.has(d.closest('.job').id))d.open=true
 $('send').disabled=submitting||list().some(busy)
 $('scroll').scrollTop=stick?$('scroll').scrollHeight:old
 if(state.v7)pro.decorate()
 if(state.v7?.advisor)advisor.bar()
 trace();options();renderSide();toggleJump();if(typeof studio!=='undefined')studio.update()
}
async function refresh(stick=false){
 const v=++version
 const next=await api('state',{focus:thread})
 if(v!==version)return
 if(next.v7){
  offline=!!next.v7.rehearsal
  if(!offline)next.jobs=next.jobs.filter(j=>!j.offline)
 }
 const changed=JSON.stringify(next)!==JSON.stringify(state)
 state=next
 if(typeof input80!=='undefined')input80.sync()
 if(state.v7&&firstLoad)pro.init()
 if(firstLoad){firstLoad=false;if(!state.v7)offline=!state.remembered;if(state.vaultError)notify(state.vaultError)}
 if(!state.v7&&!state.configured)offline=true
 if(changed||stick){
  const finished=next.jobs.find(j=>j.thread===thread&&j.papers?.length&&!seen.has(j.id))
  for(const j of next.jobs)if(j.papers?.length)seen.add(j.id)
  const follow=stick||nearBottom()
  draw(stick)
  if($('clues')?.dataset.ref){
   const [job,,i]=$('clues').dataset.ref.split(':')
   const p=getJob(job)?.people[i]
   if(p)$('clues').innerHTML=evidencePanel(p,$('clues').dataset.ref)
  }
  if((finished?.contactLimit||finished?.offline)&&!finished?.batch?.state)setTimeout(()=>refresh().catch(e=>notify(e.message)),600)
  if(follow&&finished&&finished.id===list()[0]?.id&&focused===finished.id)$('j'+finished.id)?.scrollIntoView({block:'start'})
 }
}
function switchTo(id){
 if(typeof input80!=='undefined'&&input80.active())input80.clear()
 if(typeof studio!=='undefined')studio.leave()
 topic='';closeDetail()
 if($('overflow81')){$('overflow81').value='';$('overflow81').hidden=true}
 drafts.set(thread,$('prompt').value);thread=id;if(typeof composer81!=='undefined')composer81.render();focused='';$('mode').value='auto'
 $('prompt').value=drafts.get(id)||''
 $('layout').classList.remove('open')
 if(innerWidth<=1090)$('layout').classList.add('noaside')
 draw()
 $('opening').value=list()[0]?.opening||''
 $('strategy').value=list()[0]?.strategy||($('opening').value?'role':'fuzzy')
 options()
}
function fill(t,kind){
 $('prompt').value=t;$('mode').value=kind;options();$('prompt').focus()
}
async function send(){
 if(typeof input80!=='undefined'&&input80.active())return notify('请先结束听写，核对草稿后再发送。')
 if(submitting||list().some(busy))return
 if(typeof composer81!=='undefined'&&composer81.has())return composer81.send()
 if(state.v7?.advisor&&!offline&&thread==='main'&&$('strategy').value!=='boolean'){
   const cmd=advisor.command($('prompt').value.trim())
   if(cmd)return cmd
 }
 if(state.v7&&!offline&&!state.configured)return settings()
 const strategy=$('strategy').value||'fuzzy'
 const opening=strategy==='role'?$('opening').value:''
 if(strategy==='role'&&!opening)return notify('请先选择在招岗位，或改用模糊搜索。')
 const text=$('prompt').value.trim()||(opening&&state.desk.roles.find(r=>r.id===opening)?.query)
 if(!text)return notify('请输入一个公开需求。')
 if(strategy!=='boolean'&&state.v7&&/^(?:请|帮我|请帮我)?(?:每个工作日|工作日|每天|每周|定时)/.test(text)&&$('mode').value==='auto'){
   pro.plans('',text)
   const kind=text.includes('每天')?'daily':text.includes('每周')?'week':'weekday'
   document.querySelector('#period7 input[value="'+kind+'"]').checked=true
   const m=text.match(/(\d{1,2})(?:点|[:：])([0-5]?\d)?/)
   if(m&&+m[1]<24)$('clock').value=String(+m[1]+(/下午|晚上/.test(text)&&+m[1]<12?12:0)).padStart(2,'0')+':'+(m[2]||'0').padStart(2,'0')
   const w=text.match(/每周([一二三四五六日天])/)
   if(w)$('dow').value=String(Math.min(6,'一二三四五六日天'.indexOf(w[1])))
   $('clock').dispatchEvent(new Event('change',{bubbles:true}))
   return notify('已生成计划草案，请核对周期、时间、模型与费用后添加。')
 }
 if(strategy==='fuzzy'&&!offline&&['auto','search'].includes($('mode').value)&&isFollowup(text)){
   const last=list().find(j=>!j.offline&&j.people?.length&&(!topic||topic===j.id))
   if(last){$('prompt').value='';$('j'+last.id)?.scrollIntoView();return lookupDialog(last)}
 }
 submitting=true;$('send').disabled=true
 const target=thread
 try{
 const result=await api('submit',{...(state.v7?pro.spec():{}),focus75:state.v7?.advisor&&thread==='main'&&!offline&&strategy!=='boolean'?advisor.focus():'',text,thread,offline,chat:slots()[0],exec:slots()[1],
   strategy,opening,deep:!!$('deep').checked,contactLimit:$('contactLimit').hidden?0:Number($('contactLimit').value),source:'all',mode:strategy==='boolean'?'search':$('mode').value,period:$('period').value,journal:false})
 if(state.v7)pro.reset()
 if(target==='main'&&state.v7?.advisor)advisor.unfocus()
 if(target===thread){topic='';focused=result.id;$('prompt').value=''}else drafts.delete(target)
 await refresh(true)
 }finally{submitting=false;$('send').disabled=list().some(busy)}
}
function download(file,data,type){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data],{type}))
 a.download=file;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
let editor={to:'',subject:'',body:''}
let inQueue=false
function edit(d,queued=false){
 inQueue=queued
 if(d)editor=d
 const recent=rows=>rows.map(m=>'<p>'+esc(m.subject)+'<small>'+esc(m.recipient)+' · '+({accepted:'服务器已接受',unknown:'结果未知，先查发件箱',rejected:'已拒绝',sending:'正在发送'}[m.state])+'</small></p>').join('')
 modal(queued?'邮件工作台 · '+(qi+1)+' / '+queue.length:'邮件工作台',(queued&&qi+1<queue.length?btn('nextMail','放弃当前编辑，下一位'):'')+'<small>手动输入的邮箱和编辑内容不会转交模型。请使用你已核实的地址。窗口关闭后未保存的编辑会丢失。</small>'+
 '<label>收件人<input id="to" type="email" autocomplete="off" value="'+esc(editor.to)+'"></label>'+
 '<label>主题<input id="subject" maxlength="180" value="'+esc(editor.subject)+'"></label>'+
 '<label>正文<textarea id="body" rows="7" maxlength="12000">'+esc(editor.body)+'</textarea></label>'+
 '<div class="row">'+btn('eml','下载 .eml 草稿')+(offline?'<small>演练模式下仅可保存草稿</small>':state.sender?btn('review','预览发送','primary'):'<small>请在插件 → 邮箱中设置发件邮箱</small>')+'</div>'+
 (offline?'':'<small>最终确认将真实提交给邮件服务商。</small>')+
 '<div id="recentMail"></div>')
 const target=$('recentMail')
 if(target&&state.v7)api('recent-mail').then(({rows})=>{
  if(target.isConnected&&rows.length)target.innerHTML='<hr><b>近期发送记录</b>'+recent(rows)
 }).catch(e=>notify(e.message))
}
function fields(){return {to:$('to').value.trim(),subject:$('subject').value,body:$('body').value}}
async function action(a,id){
 if(a.startsWith('r-'))return relay90.act(a.slice(2),id)
 if(a.startsWith('a-'))return composer81.act(a.slice(2),id)
 if(a.startsWith('i-'))return input80.act(a.slice(2))
 if(a==='detail80'){$('modal').close();return action('detail',id)}
 if(a.startsWith('r92-'))return coach92.act(a.slice(4),id)
 if(a.startsWith('f-'))return field80.act(a.slice(2),id)
 if(a.startsWith('m-'))return advisor.act(a.slice(2),id)
 if(a.startsWith('z-'))return pro.act(a.slice(2),id)
 if(a.startsWith('w-'))return studio.act(a,id)
 if(a.startsWith('u-'))return comfort.act(a.slice(2),id)
 if(a.startsWith('d-'))return studio.act(a.slice(2),id)
 const j=state.jobs.find(v=>v.id===id)
 switch(a){
 case 'leadFilter':case 'resetFilters':{
  const [job,f]=id.split(':')
  leadFilters.set(job,f||'all');scopes.delete(job);picked.delete(job+':people');draw(false);return
 }
 case 'diagnose':{
  const text=diagnostics(j)
  try{await navigator.clipboard.writeText(text);return notify('诊断已复制，不含需求原文、姓名、地址或密钥。')}
  catch{return modal('本次检索诊断','<p class="pre">'+esc(text)+'</p>')}
 }
 case 'lookup':return lookupDialog(j)
 case 'lookupOne':{
  const [job,,n]=id.split(':'),r=getJob(job)
  return lookupDialog(r,[r.people[n].ref])
 }
 case 'lookupPicked':{
  const r=getJob(id.split(':')[0])
  return lookupDialog(r,[...ids(id)].map(i=>r.people[i].ref))
 }
 case 'confirmLookup':{
  const refs=pendingRefs;pendingRefs=null;$('modal').close()
  return findEmails(j,refs)
 }
 case 'stopLookup':await api('stop-emails',{id});return refresh()
 case 'adopt':{
  const [job,,n,i]=id.split(':')
  const field=$('detail').querySelector('[data-field="email"]')
  field.value=$('detail').querySelectorAll('.evidence b')[i].textContent
  field.focus();return notify('请点保存资料，或保存并写邮件。')
 }
 case 'side':return sideChat()
 case 'sideEnd':closeDetail();$('layout').classList.add('noaside');return
 case 'sideSend':{
  const input=$('sideText'),text=input.value.trim()
  if(!text)return notify('请输入公开的研究问题。')
  if(offline)return notify('请先在通用设置中关闭演练模式。')
  await api('submit',{...(state.v7?pro.spec():{}),text,thread:'side_'+thread,mode:'chat',chat:slots()[0],exec:slots()[1],source:'crossref',offline:false,period:'all',journal:false})
  input.value='';return refresh()
 }
 case 'files':{
  const jobs=id?[j]:topic?[getJob(topic)]:list()
  $('layout').classList.remove('noaside');$('layout').classList.add('wide')
  $('railTitle').textContent='话题文件'
  $('detail').hidden=false;$('trace').hidden=true
  $('detail').innerHTML=btn('tasks','‹ 返回任务','mini outline')+'<p>按话题整理的原文链接</p>'+
  jobs.filter(v=>v.papers.length).map(v=>'<h2>'+esc(shortTitle(v))+' · '+v.papers.length+'</h2>'+v.results.map((r,i)=>btn('detail','<span class="clip">'+esc(r.title)+'</span><small>'+(pdfUrl(r)?'PDF':v.offline?'样本':'原文')+' 〉</small>','taskrow file',v.id+':papers:'+i)).join('')).join('')
  $('detail').scrollTop=0;return
 }
 case 'discuss':{
  const [job,n]=id.split(':'),r=getJob(job).results[n]
  return sideChat('根据公开标题《'+r.title+'》解释研究方向和应向作者核实的问题。没有阅读全文，请标明推测。')
 }
 case 'account':return comfort.menu()
 case 'logout':if(!confirm('退出将取消待发队列、停止补查并断开发件邮箱。在途请求可能继续，已加密保存的 Key 会保留。确认退出？'))return
 await api('logout');sessionStorage.removeItem('talentscholar.active');location.replace('/');return
 case 'install':return installPanel()
 case 'promptInstall':if(installEvent){await installEvent.prompt();installEvent=null}return installPanel()
 case 'detail':return showDetail(id)
 case 'tasks':return closeDetail()
 case 'pdf':{
  const [job,n]=id.split(':'),url=pdfUrl(getJob(job).results[n])
  if(url)$('viewer').innerHTML='<p><a target="_blank" rel="noreferrer noopener" href="'+url+'">浏览器无法预览时，单独打开 PDF ↗</a></p><iframe referrerpolicy="no-referrer" title="arXiv PDF" src="'+url+'"></iframe>'
  return
 }
 case 'annotate':case 'single':{
  const [job,,n]=id.split(':'),p=getJob(job).people[n]
  const record=Object.fromEntries([...$('detail').querySelectorAll('[data-field]')].map(el=>[el.dataset.field,el.value.trim()]))
  await api('annotate',{id:job,ref:p.ref,record});await refresh()
  if(a==='single'&&getJob(job).offline)return notify('样本只能在触达中心模拟发送。')
  if(a==='single'){queue=[getJob(job).people[n]];qi=0;return outreach()}
  return notify('资料已在本机保存')
 }
 case 'expand':{
  const [job,k]=id.split(':')
  if(expanded.has(id))expanded.delete(id);else expanded.add(id)
  redrawTable(getJob(job),k)
  return $('tbl'+job+k).scrollIntoView({block:'start'})
 }
 case 'collect':case 'clearScope':{
  const job=id.split(':')[0],r=getJob(job)
  if(a==='collect'){
   const range=new Set(ids(id))
   if(!r.people.some(p=>range.has(p.paper)))return notify('所选来源没有作者元数据。')
   scopes.set(job,range)
  }else scopes.delete(job)
  leadFilters.delete(job);picked.delete(job+':people');expanded.add(job+':people');draw(false)
  return $('tbl'+job+'people').scrollIntoView({block:'start'})
 }
 case 'invite':case 'greet':{
  const r=getJob(id.split(':')[0])
  queue=[...ids(id)].map(n=>r.people[n]);qi=0
  if(a==='invite'&&queue.some(p=>!p.notes.email))return notify('请先点击姓名核对并保存邮箱，再用「已核实」筛选发送。')
  if(a==='invite')queue=[...new Map(queue.map(p=>[p.notes.email.toLowerCase(),p])).values()]
  if(queue.length)return outreach(a==='greet')
  return
 }
 case 'nextGreeting':qi++;return outreach(true)
 case 'nextMail':qi++;return outreach()
 case 'copy':await navigator.clipboard.writeText($('greeting').value);return notify('已复制')
 case 'saveTable':{
  const [job,k]=id.split(':'),r=getJob(job),n=ids(id).size
  return modal('导出表格','<p>'+kindLabel(r,k)+' · '+(n?'已选 '+n:'当前范围 '+indices(r,k).length)+' 行</p><div class="row">'+btn('xlsx','导出 Excel','primary',id)+btn('csv','导出 CSV','outline',id)+'</div><small>仅保存至本机下载目录。表格可能含私人备注，请妥善保管。</small>')
 }
 case 'xlsx':case 'csv':return saveFile(id,a)
 case 'both':return saveFile(id+':both','xlsx')
 case 'topic':$('modal').close();topic=id;closeDetail();draw(false);$('j'+id).scrollIntoView();return
 case 'allJobs':topic='';return draw()
 case 'topicList':return findJobs(true)
 case 'find':return findJobs(false)

 case 'new':return switchTo(crypto.randomUUID())
 case 'nav':return $('layout').classList.toggle('open')
 case 'home':switchTo('main');return refresh(true)
 case 'thread':switchTo(id);return refresh(true)
 case 'trace':if(!$('detail').hidden){closeDetail();if(innerWidth>1090)return}return $('layout').classList.toggle('noaside')
 case 'inspect':closeDetail();focused=id;$('layout').classList.remove('noaside');return trace()
 case 'go':$('modal').close();if(j.thread.startsWith('side_')){switchTo(j.thread.slice(5));return sideChat()}switchTo(j.thread);focused=id;trace();$('j'+id).scrollIntoView();return
 case 'retry':$('strategy').value=j.strategy||(j.opening?'role':'fuzzy');$('opening').value=j.opening||'';$('period').value=j.period;return fill(j.text,j.mode)
 case 'close':return $('modal').close()
 case 'integrations':return connection()
 case 'settings':if($('to'))editor=fields();return settings()
 case 'example':$('strategy').value='fuzzy';return fill(examples[id],id==='2'?'draft':'search')
 case 'latest':$('scroll').scrollTop=$('scroll').scrollHeight;return toggleJump()
 case 'send':return send()
 case 'cancel':await api('cancel',{id});return refresh(true)
 case 'write':{closeDetail();if(innerWidth<=1090)$('layout').classList.add('noaside');const [key,n]=id.split(':');const x=state.jobs.find(y=>y.id===key).results[n];return fill('围绕公开主题「'+x.title+'」起草邀约邮件，请勿假设收件人的贡献。','draft')}
 case 'saveKey':case 'probe':{
   const secret=$('secret').value.trim()
   if(secret){
    const remember=!!$('remember')?.checked
    if(a==='probe'){
     notify('正在测试两个角色…')
     const r=await api('probe-new',{key:secret,slots:slots()})
     await api('key',{key:secret,remember})
     $('secret').value='';await refresh();settings()
     return notify('测试通过 · '+r.status+'。点击「启用在线模式」开始。')
    }
    await api('key',{key:secret,remember});$('secret').value='';await refresh()
   }
   if(!state.configured)return notify('请先填写 DeepSeek Key。')
   if(a==='probe'){
     notify('正在测试两个角色…')
     const r=await api('probe',{slots:slots()})
     return notify('测试通过 · '+r.status+'。点击「启用在线模式」开始。')
   }
   offline=false;$('modal').close();draw();return
 }
 case 'forget':if(!confirm('确定删除本账号已保存的 DeepSeek Key 并停止补查？'))return;await api('forget');offline=true;await refresh();return settings()
 case 'smtp':await api('mail-config',{service:$('service').value,sender:$('sender').value.trim(),password:$('appPass').value.trim()});$('appPass').value='';await refresh();settings();return notify('本机已配置，尚未验证。')
 case 'disconnect':await api('mail-clear');await refresh();return settings()
 case 'edit':return edit({to:'',...j.draft})
 case 'mail':return edit()
 case 'eml':{editor=fields();const r=await api('eml',editor);return download('TalentScholar-draft.eml',Uint8Array.from(atob(r.content),x=>x.charCodeAt(0)),'message/rfc822')}
 case 'review':{
  editor=fields();const r=await api('review',editor);pending=r.token
  return modal('最后核对 · 将真实发送一封邮件','<div class="card pre">发件人　'+esc(r.sender)+'\n收件人　'+esc(r.to)+'\n主题　'+esc(r.subject)+'\n\n'+esc(r.body)+'</div><small>预览 3 分钟有效。确认后正文保存在本机投递记录中，无法撤回。</small><div class="row end">'+btn('back','返回修改')+btn('confirm','确认发送这一封','primary')+'</div>')
 }
 case 'back':return edit(null,inQueue)
 case 'confirm':{
   const approval=pending;pending=''
   if(!approval)return notify('请重新预览。')
   notify('正在等待邮件服务器，请勿重复提交…')
   let r
   try{r=await api('confirm',{token:approval,consent:'send-one'})}
   catch(e){await refresh().catch(()=>{});return notify(e.message+' 请核对发件箱和本地记录。')}
   editor={to:'',subject:'',body:''};await refresh()
   return modal('发送状态','<p>'+esc(r.status)+'</p>'+btn('close','关闭')+(inQueue&&qi+1<queue.length?btn('nextMail','编辑下一封') : ''))
 }
 }
}
document.addEventListener('click',async e=>{
 const b=e.target.closest('[data-a]')
 if(!b){if(!e.target.closest('nav,#fly7'))$('layout').classList.remove('open');return}
 if(!b.closest('#fly7')&&!['nav','account','z-menu'].includes(b.dataset.a))$('layout').classList.remove('open')
 const transient=b.closest('#fly7')||['z-menu','z-chat','z-exec','a-add','i-mic'].includes(b.dataset.a)
 if(!transient)b.disabled=true
 try{await action(b.dataset.a,b.dataset.id)}
 catch(err){notify(err.message)}
 finally{b.disabled=b.id==='send'&&(submitting||list().some(busy))}
})
$('prompt').addEventListener('keydown',e=>{
 if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&(typeof comfort==='undefined'||comfort.submit(e))){e.preventDefault();send().catch(e=>notify(e.message))}
})
let authToken=sessionStorage.getItem('talentscholar.active')||'', registering=false, installEvent=null
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();installEvent=e})
window.addEventListener('appinstalled',()=>{installEvent=null;$('modal').close();notify('已安装')})
window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()})
function gate(reg,first=false){
 registering=reg
 $('gate').hidden=false
 $('authError').textContent=''
 $('loginTab').hidden=first
 $('registerTab').hidden=first
 $('loginTab').className=reg?'':'active'
 $('registerTab').className=reg?'active':''
 $('greet').textContent=first?'初始化工作台':reg?'创建本机账号':'欢迎回来'
 $('hint').textContent=first?'填入自己的邮箱，设置独立的本机密码。登录后再配置模型和发件邮箱。':reg?'在当前电脑上创建独立的研究工作区。':'登录这台电脑上的研究工作区。'
 $('email').readOnly=false
 $('repeatLabel').hidden=!reg
 $('repeat').required=reg
 $('pass').autocomplete=reg?'new-password':'current-password'
 $('pass').value=$('repeat').value=''
 $('enter').textContent=first?'设置密码并进入':reg?'注册并进入':'登录'
}
$('loginTab').onclick=()=>gate(false)
$('registerTab').onclick=()=>gate(true)
$('auth').onsubmit=async e=>{
 e.preventDefault()
 if($('enter').disabled)return
 if(registering&&$('pass').value!==$('repeat').value){$('authError').textContent='两次密码不一致。';return}
 $('enter').disabled=true
 try{
  const r=await api(registering?'register':'login',{email:$('email').value,password:$('pass').value})
  sessionStorage.setItem('talentscholar.active',r.token)
  location.replace('/')
 }catch(e){$('authError').textContent=e.message}
 finally{$('enter').disabled=false}
}
async function start(){
 const me=await api('me')
 if(!me.email){
  sessionStorage.removeItem('talentscholar.active');authToken=''
  return gate(me.first,me.first)
 }
 if(typeof comfort!=='undefined')comfort.identify(me)
 $('userEmail').textContent=me.email
 $('nickname').textContent=me.email.split('@')[0]
 $('initial').textContent=me.email[0].toUpperCase()
 $('layout').hidden=false
 await refresh(true)
 setInterval(()=>{if(Object.values(state.v7?.relay90?.tasks||{}).some(t=>t.running||!t.watch)||state.desk?.syncing||state.desk?.counts?.queued||state.desk?.counts?.sending||state.jobs.some(j=>busy(j)||j.batch?.state==='running'))refresh().catch(e=>notify(e.message))},1100)
 const check=async()=>{
  try{if(!(await api('me')).email)location.reload()}
  catch{if(document.visibilityState==='visible')notify('请检查本机服务后刷新页面。')}
 }
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)check()})
 setInterval(check,30000)
 setInterval(()=>{if(Object.keys(state.v7?.relay90?.tasks||{}).length||state.desk?.watch||state.v7?.plans?.length)refresh().catch(e=>notify(e.message))},15000)
}
function installPanel(){
 modal('把 TalentScholar 安装到电脑上','<div class="card"><div class="row"><img src="/icon192.png" alt="" width="40"><b>TalentScholar</b></div><p>Chrome / Edge · 独立窗口</p>'+
 (matchMedia('(display-mode: standalone)').matches?'<p class="ok">当前已经在独立窗口中。</p>':installEvent?btn('promptInstall','一键安装','primary'):'<small>当前浏览器未提供一键安装提示。</small>')+'</div>'+
 '<h2>手动安装</h2><p>在 Chrome 或 Edge 的常规标签页中打开 <a href="/" target="_blank" rel="noopener">'+esc(location.origin)+'</a>，通过地址栏安装图标或浏览器菜单中的「安装」完成。</p>'+
 '<p>在源码目录运行 python start.py 即可打开本地服务。</p><small>桌面图标只打开页面，本机 Python 服务仍需运行。关闭窗口前请先退出账号。</small>')
}

window.addEventListener('DOMContentLoaded',()=>start().then(()=>coach92.receipt()).catch(e=>notify(e.message)))
