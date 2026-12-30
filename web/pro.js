'use strict'
const pro=(()=>{
 const V=()=>state.v7, cfg=()=>V().cfg, call=(k,d)=>api('v7-'+k,d)
 const b=(a,t,id='',c='mini outline')=>btn('z-'+a,t,c,id)
 const option=(k,t,v)=>'<option value="'+esc(k)+'" '+(k===v?'selected':'')+'>'+esc(t)+'</option>'
 const opts=(a,v)=>Object.entries(a).map(([k,t])=>option(k,t,v)).join('')
 const input=(id,label,value='',type='text')=>'<label>'+label+'<input id="'+id+'" type="'+type+'" autocomplete="off" value="'+esc(value)+'"></label>'
 const link=(u,t)=>'<a target="_blank" rel="noopener noreferrer" href="'+esc(u)+'">'+esc(t)+' ↗</a>'
 const labels={none:'关',low:'低',medium:'中',high:'高',xhigh:'超高',max:'最高'}
 const time=t=>new Date(t*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})
 const level={},meter=r=>$(r==='chat'?'eChat':'eExec')
 const modelOptions=m=>Object.keys(V().efforts).map(k=>option(k,name(k),m)).join('')
 function reset(){
  for(const r of ['chat','exec']){
   level[r]=defaultLevel(r)
   showLevel(r)
  }
 }
 function showLevel(r){
  meter(r).innerHTML=icon('dial')+'<span>'+labels[level[r]]+'</span>'
  meter(r).title='本次'+(r==='chat'?'对话':'执行')+'推理强度'
  meter(r).setAttribute('aria-label',meter(r).title+'，'+labels[level[r]])
 }
 function init(){
  for(const r of ['chat','exec']){
   $(r).innerHTML=modelOptions(cfg()[r]||'flash');$(r).value=cfg()[r]||'flash'
   $(r).onchange=()=>{dismiss();level[r]=defaultLevel(r);showLevel(r);trace();options()}
  }
  reset()
 }
 function spec(){
  return {chatEffort:level.chat,execEffort:level.exec,tool:cfg().tool||'auto',xsearch:!!cfg().xsearch,budget:64}
 }
 function relative(stamp){
  const seconds=Math.max(0,Date.now()/1000-stamp)
  if(seconds<60)return '刚刚'
  if(seconds<3600)return Math.floor(seconds/60)+' 分钟前'
  if(seconds<86400)return Math.floor(seconds/3600)+' 小时前'
  return seconds<604800?Math.floor(seconds/86400)+' 天前':time(stamp).split(' ')[0]
 }
 // Keep the anchor by id: background refreshes can replace a session row.
 let fly=null
 function dismiss(restore=false){
  if(!fly)return
  const anchor=$(fly.anchor),box=$('fly7')
  fly.observer?.disconnect()
  fly=null
  box.hidden=true;box.replaceChildren()
  anchor?.setAttribute('aria-expanded','false')
  if(restore)anchor?.focus({preventScroll:true})
 }
 function reposition(){
  if(!fly)return
  const box=$('fly7'),a=$(fly.anchor)
  if(!a||!a.getClientRects().length)return dismiss()
  a.setAttribute('aria-expanded','true')
  const r=a.getBoundingClientRect(),edge=10,gap=7
  if(!['level','add'].includes(fly.kind)){
   const list=$('sessions').getBoundingClientRect()
   if(r.bottom<=list.top||r.top>=list.bottom)return dismiss()
  }
  if(r.bottom<0||r.top>innerHeight||r.right<0||r.left>innerWidth)return dismiss()
  const above=r.top-edge-gap,below=innerHeight-r.bottom-edge-gap
  box.style.maxHeight='none'
  const h=box.offsetHeight,w=box.offsetWidth
  const up=['level','add'].includes(fly.kind)?(h<=above||above>=below):(h>below&&above>below)
  const x=fly.kind==='level'?(r.left+r.right-w)/2:r.left-4
  const y=up?r.top-gap-Math.min(above,h):r.bottom+gap
  box.style.maxHeight=Math.max(0,up?above:below)+'px'
  box.style.left=Math.round(Math.max(edge,Math.min(x,innerWidth-edge-w)))+'px'
  box.style.top=Math.round(Math.max(edge,y))+'px'
  box.dataset.side=up?'top':'bottom'
 }
 function pop(anchor,kind,label,html,replace=false){
  if(!replace&&fly?.anchor===anchor){dismiss(true);return false}
  dismiss()
  if(!$(anchor))return false
  const box=$('fly7')
  fly={anchor,kind}
  if(typeof ResizeObserver!=='undefined'){
   fly.observer=new ResizeObserver(reposition)
   fly.observer.observe($(['level','add'].includes(kind)?'dock':'sessions'))
   fly.observer.observe($(anchor))
  }
  box.setAttribute('role',['menu','add'].includes(kind)?'menu':'dialog')
  box.setAttribute('aria-label',label)
  box.dataset.kind=kind;box.innerHTML=html;box.hidden=false;box.scrollTop=0
  reposition()
  return !!fly
 }
 function outside(e){
  if(fly&&!$('fly7').contains(e.target)&&!$(fly.anchor)?.contains(e.target))dismiss()
 }
 document.addEventListener('pointerdown',outside,true)
 document.addEventListener('focusin',outside,true)
 document.addEventListener('scroll',e=>{
  if(fly&&!$('fly7').contains(e.target))reposition()
 },true)
 window.addEventListener('resize',reposition)
 window.addEventListener('keydown',e=>{
  if(!fly||e.isComposing)return
  if(e.key==='Escape'){e.preventDefault();e.stopPropagation();return dismiss(true)}
  if(e.key==='Tab'){
   const focusable=[...$('fly7').querySelectorAll('button,input')]
   const first=focusable[0],last=focusable.at(-1)
   if(['menu','add'].includes(fly.kind)||(e.shiftKey?first:last)===document.activeElement)dismiss(true)
   return
  }
  if(e.target.id==='editTitle7'&&e.key==='Enter'){
   e.preventDefault();$('fly7').querySelector('[data-a=z-saveTitle]').click();return
  }
  if(!['menu','add'].includes(fly.kind)||!['ArrowDown','ArrowUp','Home','End'].includes(e.key))return
  e.preventDefault()
  const items=[...$('fly7').querySelectorAll('[role=menuitem]')]
  const cursor=items.indexOf(document.activeElement)
  const i=e.key==='Home'?0:e.key==='End'?items.length-1:(cursor+(e.key==='ArrowDown'?1:-1)+items.length)%items.length
  items[i].focus()
 },true)
 function sessionMenu(id,replace=false){
  const html=[['edit','pencil','重命名'],['archiveAsk','archive','归档'],['deleteAsk','trash','删除']].map(([action,glyph,label])=>
   '<button role="menuitem" data-a="z-'+action+'" data-id="'+esc(id)+'">'+icon(glyph)+label+'</button>').join('')
  if(pop('opt-'+id,'menu','会话操作',html,replace))$('fly7').querySelector('button').focus({preventScroll:true})
 }
 function editSession(action,id){
  const row=V().threads[id]
  if(!row)return dismiss()
  const edit=action==='edit',del=action==='deleteAsk'
  const title=edit?'重命名':del?'删除会话？':'归档会话？'
  const active=V().plans.filter(p=>p.active&&p.request.thread===id).length
  const body=edit?'<input id="editTitle7" aria-label="会话标题" maxlength="48" value="'+esc(row.title)+'">':
   '<p>「'+esc(row.title)+'」'+(del?'将从界面移除，名单和投递记录保留。':'可在归档中恢复。')+(active?'将暂停 '+active+' 项定时任务。':'')+'</p>'
  if(pop('opt-'+id,'edit',title,'<b>'+title+'</b>'+body+'<div class="row">'+b('back','返回',id,'mini')+
     b(edit?'saveTitle':del?'saveDelete':'saveArchive',edit?'保存':del?'确认删除':'确认归档',id,del?'danger7 mini':'primary mini')+'</div>',true)){
    if(edit){$('editTitle7').focus();$('editTitle7').select()}
    else $('fly7').querySelector('button').focus({preventScroll:true})
  }
 }
 function defaultLevel(r){
  const slot=$(r).value,list=V().efforts[slot],saved=cfg()[r+'Effort']
  return list.includes(saved)?saved:list.includes('none')&&!slot.startsWith('grok')?'none':'low'
 }
 function strength(r){
  const a=V().efforts[$(r).value],heading=r==='chat'?'这次回复的思考强度':'这次执行的思考强度'
  const hints={none:'关闭额外推理，适合直接问答。',low:'优先响应速度，适合简单任务。',medium:'兼顾速度与分析深度。',high:'适合分析多项条件和复杂问题。',xhigh:'更充分地推理，响应可能较慢。',max:'使用最高推理强度，耗时可能更长。'}
  const markup='<div class="effortTop"><b>'+heading+'</b><span>'+esc(name($(r).value))+'</span></div>'+
   '<div class="steps7">'+a.map((k,i)=>b('level',labels[k],r+':'+i,'step7')).join('')+'</div>'+
   '<div class="rail7"><div class="dots7" aria-hidden="true">'+a.map(()=>'<i></i>').join('')+'</div>'+
   '<input aria-label="'+heading+'" type="range" id="range7" min="0" max="'+(a.length-1)+'" step="1" value="'+a.indexOf(level[r])+'"></div>'+
   '<div class="speed7"><span>更快</span><span>更周全</span></div><div id="effortHint" aria-live="polite"></div>'+
   '<div class="foot7">仅对本次提交生效，提交后恢复默认。可在「API及密钥」修改默认值。</div>'
  if(!pop(meter(r).id,'level',heading,markup))return
  const slider=$('range7'),box=$('fly7')
  slider.value=String(a.indexOf(level[r]))
  slider.oninput=()=>{
   const n=+slider.value,k=a[n]
   level[r]=k;showLevel(r)
   slider.setAttribute('aria-valuetext',labels[k])
   box.style.setProperty('--progress',n*100/(a.length-1)+'%')
   box.querySelectorAll('.step7').forEach((b,i)=>b.setAttribute('aria-pressed',String(n===i)))
   $('effortHint').innerHTML='<b>'+labels[k]+'</b>'+(k===defaultLevel(r)?'<small>默认</small>':'')+'<span>'+hints[k]+'</span>'
   reposition()
  }
  slider.oninput()
  slider.focus({preventScroll:true})
 }
 function keys(){
  const c=cfg()
  modal('API及密钥','<div class="vForm"><div class="duo">'+['chat','exec'].map(r=>'<label>'+(r==='chat'?'对话模型':'搜索执行模型')+'<select id="k'+r+'">'+modelOptions(c[r]||$(r).value)+'</select><select aria-label="默认强度" id="s'+r+'"></select></label>').join('')+'</div>'+
   '<label>网页检索工具<select id="web7">'+opts({auto:'跟随执行模型',deepseek:'DeepSeek Search',grok:'Grok Web Search',openai:'OpenAI Web Search',both:'DeepSeek + Grok · 额外计费',indexes:'仅学术索引与已启用的 PDF'},c.tool)+'</select></label>'+
   '<label><input id="x7" type="checkbox" '+(c.xsearch?'checked':'')+'> 另启用 Grok X Search · 公开线索</label><hr>'+
   ['deepseek','grok','openai','alex'].map(k=>(k==='grok'?'<details class="otherKeys" '+(V().linked.grok||V().linked.openai||V().linked.alex?'open':'')+'><summary>其他供应商 · 选填</summary>':'')+'<div class="row"><b>'+({deepseek:'DeepSeek',grok:'Grok',openai:'OpenAI',alex:'OpenAlex · 可选'})[k]+'</b><small>'+(V().linked[k]?'已配置，留空沿用':'未配置')+'</small><div class="grow"></div>'+(V().linked[k]?b('forget','清除',k):'')+'</div>'+
    (k==='grok'?'<select id="host7">'+opts({xai:'api.x.ai',grok:'api.grok.com'},c.host)+'</select>':'')+input(k==='deepseek'?'secret':k+'Key','','','password')).join('')+'</details>'+
   '<label><input id="remember" type="checkbox" '+(state.canRemember?'checked':'disabled')+'> 在本机加密记住本次新填密钥</label>'+
   '<small>'+esc(mainName())+'会向对话模型提供昵称、语气、启用的偏好和历史摘录，默认限同供应商，可在个性化中管理。短会话使用同供应商近期上下文。工具可使用公开署名、论文和机构，按调用计费。请勿输入简历、内部需求或联系方式。双角色测试不验证搜索权限。</small>'+
   '<div class="row">'+b('save','保存配置','','primary')+b('probe','测试两个角色')+'</div></div>')
  for(const r of ['chat','exec']){
   const draw=()=>{const a=V().efforts[$('k'+r).value];$('s'+r).innerHTML=a.map(x=>option(x,'默认强度 · '+labels[x],c[r+'Effort']||level[r])).join('')}
   $('k'+r).onchange=draw;draw()
  }
 }
 function plugins(){
  panel('插件')
  const mail=V().mailCheck,fs=V().feishu
  $('inside').innerHTML='<div class="vPage"><div class="pluginGrid">'+[
    ['mail','邮箱',state.sender?(mail.smtp?(mail.imap?'已连接':'仅发信'):'已配置 · 待检测'):'未连接','QQ / 163 / Gmail。连接个人邮箱，验证收发并核对邀约回复。','mail'],
    ['search','Google Scholar','浏览器辅助','打开论文与学者主页，保存公开档案及来源，批量检索可用 OpenAlex。','scholar'],
    ['plug','飞书',fs.name?'已授权':'未连接','授权访问指定文档，确认后向本人发送脱敏任务回执。','fs']
   ].map(([i,n,s,t,a])=>'<section class="card"><div class="row">'+icon(i)+'<b>'+n+'</b><div class="grow"></div><span class="pill">'+esc(s)+'</span></div><p>'+t+'</p><small>'+esc(a==='mail'?state.sender||'':a==='fs'?fs.name||'':V().scholar.length+' 份本地档案')+'</small>'+b(a,a==='scholar'?'打开':s==='未连接'?'连接':'管理','','primary')+'</section>').join('')+'<section class="card"><div class="row">'+icon('plug')+'<b>浏览器助手</b><span class="pill">可选安装</span></div><p>从 Google Scholar、GitHub、ACM 和部分高校主页摘录公开档案，核对后收录。</p>'+btn('i-help','安装说明','primary')+'</section></div><p class="muted">'+esc(V().vaultWarnings.join(' '))+'</p></div>'
 }
 function panel(title){
  studio.leave();$('modal').close();$('layout').classList.remove('open');$('layout').classList.add('showdesk')
  $('studio').hidden=false;$('deskTitle').textContent=title;$('deskScroll').scrollTop=0
 }
 function mail(){
  const check=V().mailCheck
  modal('连接邮箱','<div class="vSplit"><div class="vForm"><label>邮箱类型<select id="service">'+opts({qq:'QQ 邮箱','163':'网易 163',gmail:'Gmail', 'gmail-api':'Gmail · 网页授权 (443)'},V().mailKind||(state.sender?.endsWith('@gmail.com')?'gmail':state.sender?.endsWith('@163.com')?'163':'qq'))+'</select></label>'+
   input('sender','邮箱地址',state.sender)+'<div id="pass4">'+input('appPass','应用授权码','','password')+
   '<label><input id="saveMail" type="checkbox" '+(state.canRemember?'':'disabled')+'> 加密记住授权码</label>'+
   '<small>使用授权码，不要填写账号密码。连接时检测 SMTP 和只读 IMAP，不会自动发送。更换或断开会取消待发邮件。</small>'+
   '<div class="row">'+b('connect','连接','','primary')+'<span id="net4">'+b('network','检测网络')+'</span></div></div>'+
   '<div id="google4" hidden><label>Google 桌面应用 JSON<input type="file" id="googleFile" accept=".json"></label><p>使用本人或公司批准的客户端。授权仅在当前会话内有效。</p>'+b('oauth4','生成授权链接','','primary')+'<div id="url4"></div></div>'+
   '<div id="active4"><div class="row">'+(state.sender?b('verify','重新检测')+b('unlink','断开并清除'):'')+'</div>'+
   (check.at?'<small>'+esc(state.sender)+' · '+(check.api?'Gmail API · 临时授权 · ':'')+time(check.at)+'<br>发件 '+(check.smtp?'✓ '+esc(String(check.smtp_port||'')):'失败')+'　收件 '+(check.imap?'✓':esc(check.imap_reason||'失败'))+'</small>':'')+
   (state.sender&&!offline?'<div class="row">'+b('self','发测试信给自己')+(V().mailTest?b('received','检查是否收到'):'')+'</div>':'')+'</div></div><div class="vHelp" id="help7"></div></div>')
  $('service').onchange=()=>{
   const kind=$('service').value,isApi=kind==='gmail-api'
   $('active4').hidden=!state.sender||V().mailKind!==kind
   $('note').textContent='';$('url4').replaceChildren()
   $('sender').oninput=()=>{$('url4').replaceChildren();$('active4').hidden=!state.sender||V().mailKind!==kind||$('sender').value.trim()!==state.sender}
   $('googleFile').onchange=()=>$('url4').replaceChildren()
   $('google4').hidden=!isApi;$('pass4').hidden=isApi;$('net4').hidden=kind!=='gmail';$('appPass').value=''
   if(isApi){
    $('help7').innerHTML='<h2>使用 Google 账号 · 443</h2><p>适用于邮件端口不通或无法使用授权码时。先由项目管理员开通 Gmail API 并提供桌面应用 JSON。</p>'+link('https://developers.google.com/workspace/gmail/api/quickstart/python','Google 配置说明')+'<ol><li>输入 Gmail 主地址，选择 JSON。</li><li>生成链接，点击链接登录 Google，允许只读和发信。</li><li>返回此处，点完成连接。</li></ol><small>登录凭据只在本机内存中使用。到期或登出后需重新授权。请勿用于长期定时发送。更换邮箱将取消待发任务。</small>'
    return
   }
   const [title,u,steps]=({qq:['QQ 邮箱','https://mail.qq.com/',['打开网页版设置，进入账号与安全。','启用 IMAP/SMTP 服务。','根据页面提示完成手机验证。','复制新生成的授权码。']],gmail:['Gmail','https://myaccount.google.com/apppasswords',['rc.4 · 优先 587 加密发信，993 收信。','在 Google 账号中启用两步验证。','创建 16 位应用专用密码，粘贴时会自动去空格。可先点「检测网络」，无需密码。']],163:['网易 163','https://mail.163.com/',['在设置中找到 POP3/SMTP/IMAP。','开启 IMAP/SMTP，按页面提示验证。','生成客户端授权码。']]})[$('service').value]
   $('help7').innerHTML='<h2>'+title+' 接入指南</h2>'+link(u,'打开'+title)+'<ol>'+[...steps,'粘贴到左侧并点击连接。','给本人发送测试信，稍后检查收件箱。'].map(x=>'<li>'+x+'</li>').join('')+'</ol>'
  };$('service').onchange()
 }
 function scholar(){
  modal('Google Scholar · 浏览器辅助','<div class="vForm">'+input('sq','按作者或论文查找')+'<div class="row">'+b('google','在浏览器查询 ↗')+b('alex','用 OpenAlex 搜索')+'</div><small>选择公开页面后将资料保存到本机。程序不读取浏览器登录信息，引用和 h 指数请按原页核对。</small>'+
  '<label>可选 · 从 Scholar 导出的单条 BibTeX 读取标题、署名和年份<input type="file" id="bib7" accept=".bib,.txt"></label>'+input('su','Scholar 公开页面链接')+'<div class="duo">'+input('st','作者或论文')+input('so','机构')+input('sc','引用数')+input('sh','h 指数')+'</div>'+input('sn','代表作或备注')+b('saveScholar','保存档案','','primary')+
  V().scholar.map(x=>'<div class="card">'+link(x.url,x.title)+'<small>'+esc([x.org,x.cites+' 引用','h '+x.h,time(x.at)].join(' · '))+'</small><p>'+esc(x.notes)+'</p></div>').join('')+(V().scholar.length?b('clearScholar','清空档案'):'')+'</div>')
  $('bib7').onchange=async()=>{
   const file=$('bib7').files[0]
   if(!file||file.size>128000)return notify('请使用小于 128 KB 的单条 BibTeX 文件。')
   const source=await file.text()
   const field=k=>(source.match(new RegExp('(?:^|,)\\s*'+k+'\\s*=\\s*(?:\\{((?:[^{}]|\\{[^{}]*\\})*)\\}|"([^"]*)")','i'))||[]).slice(1).find(Boolean)?.replace(/[{}]/g,'').trim()||''
   const title=field('title')
   if(!title||source.split(/^\s*@/m).length!==2)return notify('无法确定唯一标题，请选择单条引用或手动填写。')
   $('st').value=title
   $('sn').value=[field('author'),field('journal')||field('booktitle'),field('year')].filter(Boolean).join(' · ').slice(0,900)
   $('su').value='https://scholar.google.com/scholar?q='+encodeURIComponent(title)
   $('so').value=$('sh').value=$('sc').value=''
   notify('已填入引用，链接指向标题检索页。请核对后保存。')
  }
 }
 function fs(){
  const f=V().feishu
  modal('连接飞书','<div class="vSplit"><div class="vForm">'+(f.name?'<b>'+esc(f.name)+'</b><small>'+esc(f.tenant)+' · 授权至 '+time(f.until)+'</small>'+input('doc7','飞书新版文档 ID')+b('doc','读取指定文档')+'<select id="fsJob">'+state.jobs.map(x=>option(x.id,shortTitle(x),'')).join('')+'</select>'+b('fsPreview','预览发给自己的卡片')+(f.im?btn('r-setup','设置群聊值守'):'<small>群消息读取未授权</small>')+b('fsClear','断开本机连接'):input('app7','App ID')+input('fsSecret','App Secret','','password')+'<label class="row"><input type="checkbox" id="im90">允许读取群消息以检查 @我</label>'+b('fsStart','开始登录','','primary'))+
  '</div><div class="vHelp"><h2>应用与个人授权</h2><ol><li>'+link('https://open.feishu.cn/app','打开飞书开发者后台')+'，选择或新建企业自建应用。</li><li>启用设备授权、文档只读权限，发送本人卡片另需机器人发信权限和可用范围。</li><li>点击开始登录，按飞书页面提示授权，再返回检查。</li></ol><small>仅在本次登录期间保留令牌。断开后可在飞书中撤销应用权限。不会自动同步文件。</small></div></div>')
 }
 function sidebar(){
  const entries=Object.entries(V().threads).filter(([,v])=>!v.archived)
  const html=entries.map(([id,v])=>{
   const current=thread===id
   const age=v.updated?'<small>'+relative(v.updated)+(V().relay90?.counts[id]?' · '+V().relay90.counts[id]+' 待办':'')+'</small>':''
   return '<div class="vSession'+(current?' current':'')+'">'+
    '<button data-a="thread" data-id="'+esc(id)+'" title="'+esc(v.title)+'" '+(current?'aria-current="page"':'')+'>'+
     icon('chat')+'<span class="sessionLabel"><span class="clip">'+esc(v.title)+'</span>'+age+'</span></button>'+
    '<button id="opt-'+esc(id)+'" data-id="'+esc(id)+'" data-a="z-menu" aria-haspopup="menu" aria-controls="fly7" aria-expanded="false" aria-label="'+esc(v.title)+' 的操作">'+
     '<svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><circle cx="4" cy="10" r="1.55"/><circle cx="10" cy="10" r="1.55"/><circle cx="16" cy="10" r="1.55"/></svg></button></div>'
  }).join('')
  const list=$('sessions')
  if(list.dataset.renderKey!==html){
   const pos=list.scrollTop
   list.innerHTML=html;list.dataset.renderKey=html;list.scrollTop=pos
   reposition()
  }
  if(V().threads[thread])$('title').textContent=V().threads[thread].title
  $('title').title=$('title').textContent
 }
 function decorate(){
  const m=V().marks[thread]||{},pins=[]
  for(const j of list()){
   const block=$('j'+j.id)
   if(!block)continue
   for(const [k,sel] of [['q','.bubble'],['a','.report']]){
    const ref=j.id+'-'+k
    const node=block.querySelector(sel)
    if(!node)continue
    if(m.pin?.[ref])pins.push(b('jump','⚑ '+esc(message(ref).slice(0,28)),ref))
    node.insertAdjacentHTML('beforeend','<div class="hover7">'+[['copy','复制'],['quote','引用'],['pin',m.pin?.[ref]?'取消钉住':'钉住'],['image','分享图'],['side','侧边聊天'],['feedback',m.feedback?.[ref]?'已反馈':'反馈']].map(([a,t])=>b(a,t,ref,'mini')).join('')+'<small>'+time(j.created)+'</small></div>')
   }
  }
  if(pins.length)$('feed').insertAdjacentHTML('afterbegin','<div class="row">'+pins.join('')+'</div>')
 }
 function message(ref){
  const [id,k]=ref.split('-'),j=getJob(id)
  return k==='q'?j.text:[j.answer||j.error||j.events.at(-1)[1],j.draft?.subject,j.draft?.body].filter(Boolean).join('\n')
 }
 function share(ref){
  const j=getJob(ref.split('-')[0])
  let text=message(ref).replace(/[\w.+-]+@[\w.-]+|https?:\/\/\S+|\+?\d[\d -]{8,}\d|(?:微信|WeChat)\s*[:：是]?\s*\S+/gi,'[已隐藏]')
  for(const x of [state.desk.profile.name,state.desk.profile.wechat,...j.results.flatMap(r=>r.authors)])if(x)text=text.replaceAll(x,'[已隐藏]')
  modal('本地分享图','<small>已遮盖已知署名和常见联系方式，请自行核对其他敏感信息。仅生成前 28 行。</small><textarea id="redact" rows="4">'+esc(text)+'</textarea><canvas id="preview7"></canvas>'+b('png','保存 PNG','','primary'))
  const paint=()=>{
   const c=$('preview7'),g=c.getContext('2d');c.width=880;c.height=1500
   g.font='25px sans-serif';const lines=[];let row=''
   for(const ch of $('redact').value){
    if(ch==='\n'||g.measureText(row+ch).width>760){lines.push(row);row=''}
    if(ch!=='\n')row+=ch
    if(lines.length>=28)break
   }
   if(row&&lines.length<28)lines.push(row)
   c.height=160+lines.length*42;g.fillStyle='#12151c';g.fillRect(0,0,880,c.height);g.fillStyle='#80dbcd';g.font='bold 23px sans-serif';g.fillText('TalentScholar',58,60)
   g.fillStyle='white';g.font='25px sans-serif';lines.forEach((s,i)=>g.fillText(s,58,120+i*42))
  }
  $('redact').oninput=paint;paint()
 }
 const freq={daily:'每天',weekday:'工作日',week:'每周',once:'仅一次'}
 function plans(id='',seed=''){
  const p=V().plans.find(t=>t.id===id)||{},j=p.request||{}
  panel('定时任务')
  const threads=Object.entries(V().threads).filter(([,t])=>!t.archived)
  $('inside').innerHTML='<div class="vPage">'+
   '<section class="plan7"><h2>'+icon('calendar')+(p.id?'编辑':'新建')+'定时任务</h2>'+
   '<div class="pRow"><b>什么时候</b><div class="row"><div id="period7">'+Object.entries(freq).map(([k,t])=>'<label><input type="radio" name="freq" value="'+k+'" '+((p.kind||'weekday')===k?'checked':'')+'><span>'+t+'</span></label>').join('')+'</div>'+
    '<select id="dow">'+['一','二','三','四','五','六','日'].map((t,i)=>option(String(i),'星期'+t,p.dow)).join('')+'</select><input type="date" id="day" value="'+esc(p.day)+'"><input type="time" id="clock" value="'+esc(p.clock||'09:00')+'"></div></div>'+
    '<div class="pRow"><b>标题</b><input id="planTitle" placeholder="不填时自动使用任务开头" value="'+esc(p.title)+'"></div>'+
    '<div class="pRow"><b>要做什么</b><textarea id="planText" maxlength="3000" rows="3" placeholder="例：找近期做强化学习训推的论文作者，整理公开邮箱">'+esc(j.text||seed)+'</textarea></div>'+
    '<div class="pRow"><b>发到</b><div class="row"><select id="dest">'+option('main',mainName(),j.thread)+threads.map(([k,t])=>option(k,t.title,j.thread||thread)).join('')+'</select><select id="role7">'+option('','选择在招岗位',j.opening)+state.desk.roles.filter(r=>!r.archived&&!r.demo).map(r=>option(r.id,r.label,j.opening)).join('')+'</select></div></div>'+
    '<div class="pRow"><b>检索选项</b><div class="row"><select id="strategy7">'+opts({fuzzy:'模糊搜索',boolean:'布尔搜索',role:'关联岗位'},j.opening?'role':j.strategy)+'</select><select id="periodDays">'+opts({'7':'近七天','30':'近30天','365':'近一年',all:'全部时间'},j.period||'7')+'</select><select id="cap7">'+[4,8,16,32,64].map(n=>option(n,n+' 条署名',j.contactLimit||32)).join('')+'</select><label>补查请求上限 <input id="budget7" type="number" min="1" max="256" value="'+(j.budget||64)+'"></label></div></div>'+
    '<div class="pRow"><b>错过时段</b><select id="missed90">'+opts({once:'合并补查一次',skip:'迟到满 1 分钟就跳过'},p.missed||'once')+'</select></div>'+
    '<div class="pRow"><b>运行方式</b><div class="row">'+(offline?'<label><input type="checkbox" id="demo7" '+((j.offline??true)?'checked':'')+'> 离线演练</label>':'')+'<small>'+esc(name(j.chat||slots()[0])+' / '+name(j.exec||slots()[1]))+' · 增量深搜 · 在线调用可能产生费用</small></div></div>'+
    '<div class="row bottom7"><span id="next7"></span><div class="grow"></div>'+(id?b('plans','取消编辑'):'')+b('savePlan',p.id?'保存更改':'添加',id,'primary')+'</div></section>'+
    '<div class="row"><div class="grow"></div>'+btn('r-runs','全部运行记录','mini outline')+'</div>'+
    (V().plans.length?V().plans.map(p=>'<section class="plan7"><div class="row"><span class="pill">'+(p.active?'启用':'已暂停 / 结束')+'</span><b>'+esc(p.title)+'</b><div class="grow"></div>'+b('run','运行一次',p.id)+b('toggle',p.active?'暂停':'启用',p.id)+b('plans','编辑',p.id)+b('deletePlan','删除',p.id)+'</div><small>'+freq[p.kind]+' '+esc(p.clock)+(p.active?'　下次 '+time(p.next):'')+' · '+(p.request.offline?'演练':'在线')+' · '+esc(p.history[0]?.status||'等待首次运行')+'</small><details><summary>运行历史</summary>'+p.history.map(h=>'<div class="row">'+time(h.at)+'　'+esc(h.status)+(h.catchup?' · 离线补查':'')+(h.id?b('go','查看结果',p.request.thread+':'+h.id):'')+'</div>').join('')+'</details></section>').join(''):
    '<section class="plan7 vEmpty"><h2>还没有定时任务</h2><p>从一个方向开始，系统会自动追踪新署名。</p>'+['RL 训推论文作者','AI Infra 新论文','KV Cache 压缩研究'].map(t=>b('preset',t,t)).join(' ')+'</section>')+'</div>'
  $('inside').onchange=()=>{if($('clock'))forecast()}
  forecast()
 }
 const kind=()=>document.querySelector('#period7 input:checked').value
 function forecast(){
  $('role7').hidden=$('strategy7').value!=='role'
  const k=kind();$('day').hidden=k!=='once';$('dow').hidden=k!=='week'
  const now=Date.now(),d=new Date(now+28800000)
  let stamp=0
  for(let i=0;i<9;i++){
   const day=new Date(d.getTime()+86400000*i),n=(day.getUTCDay()+6)%7
   if(k==='weekday'&&n>4||k==='week'&&n!==+$('dow').value)continue
   stamp=Date.parse((k==='once'?$('day').value:day.toISOString().slice(0,10))+'T'+$('clock').value+':00+08:00')
   if(stamp>now)break
  }
  $('next7').textContent=(stamp>now?'下次 '+time(stamp/1000):'请选择未来日期')+' · 北京时间'+(k==='weekday'?' · 周一至周五':'')
 }
 async function act(a,id){
  const val=k=>$(k).value.trim(),close=()=>$('modal').close()
  if(['chat','exec'].includes(a))return strength(a)
  if(a==='level'){$('range7').value=id.split(':')[1];return $('range7').oninput()}
  if(['probe','save'].includes(a)){
   const data={chat:val('kchat'),exec:val('kexec'),chatEffort:val('schat'),execEffort:val('sexec'),deepseek:val('secret'),grok:val('grokKey'),openai:val('openaiKey'),alex:val('alexKey'),host:val('host7'),tool:val('web7'),xsearch:$('x7').checked,remember:$('remember').checked}
   if(!state.configured&&!data.deepseek&&!data.grok&&!data.openai)return notify('请先填入模型密钥。使用 DeepSeek 时，只需填写 DeepSeek 一栏。')
   if(a==='probe')return notify('测试通过 · '+(await call('probe7',data)).status)
   await call('models',data);await refresh();init();close();draw(false);return notify(offline?'已保存。请关闭演练模式后使用在线检索。':'模型配置已保存。')
  }
  if(a==='forget'&&confirm('清除本账号的这项密钥？')){await call('forget7',{name:id});await refresh();return keys()}
  if(a==='plans')return plans(id)
  if(a==='preset'){$('planText').value=id;return}
  if(a==='savePlan'){
   const old=V().plans.find(t=>t.id===id)?.request
   const request={...(old||{...spec(),chat:slots()[0],exec:slots()[1]}),text:val('planText'),thread:val('dest'),opening:val('strategy7')==='role'?val('role7'):'',offline:offline&&!!$('demo7')?.checked,period:val('periodDays'),source:'all',mode:'search',strategy:val('strategy7')||'fuzzy',contactLimit:+val('cap7'),deep:true,journal:false,budget:+val('budget7')}
   if(request.strategy==='role'&&!request.opening)return notify('请先选择在招岗位。')
   if(!request.text)return notify('请填写任务内容。')
   if(!confirm((request.offline?'离线演练':'授权定时跨渠道在线检索，可能产生模型和搜索费用')+'，结果仅回到指定会话，不自动发信。确认保存？'))return
   await call('plans',{op:'save',confirm:true,id,missed:val('missed90'),title:val('planTitle'),kind:kind(),clock:val('clock'),day:val('day'),dow:val('dow'),request})
   await refresh();return plans()
  }
  if(['toggle','deletePlan','run'].includes(a)){
   if(a==='deletePlan'&&!confirm('删除此计划？已生成的任务保留。'))return
   await call('plans',{op:a==='deletePlan'?'delete':a,id});await refresh();return plans()
  }
  if(a==='go'){
   const [t,k]=id.split(':')
   switchTo(t);await refresh(true);$('j'+k)?.scrollIntoView();return
  }
  if(a==='mail')return mail()
  if(a==='network'){
   notify('只检查加密连接，不传邮箱和密码…')
   const {results:r}=await call('mail-network',{})
   const hint=r['587']==='通过'||r['465']==='通过'?'':' 两个发件端口均未通过。请选择 Gmail · 网页授权 (443)，或换用获准的邮箱。'
   const ok=r['587']==='通过'||r['465']==='通过'
   return notify('发件 587 '+r['587']+' · 465 '+r['465']+'。收件 993 '+r['993']+'。'+hint+(ok?(r['993']==='通过'?'可以继续验证邮箱和授权码。':'收件端口未通过，请检查网络或换网页授权。'):''))
  }
  if(a==='oauth4'){
   if(!val('sender'))return notify('请填写 Gmail 主邮箱地址。')
   const file=$('googleFile').files[0]
   if(!file||file.size>32000)return notify('请选择桌面应用 OAuth JSON。')
   let cfg
   try{cfg=JSON.parse(await file.text()).installed}catch{}
   if(!cfg?.client_id||!cfg?.client_secret)return notify('请选择桌面应用的 JSON，请勿使用网页应用或服务账号。')
   const res=await call('google-start',{sender:val('sender'),client:cfg.client_id,secret:cfg.client_secret})
   $('url4').innerHTML='<p>'+link(res.url,'前往 Google 授权')+'</p>'+b('finish4','完成连接')+'<p>5 分钟内有效，请使用本机浏览器。</p>'
   return notify('请在浏览器中核对账号，允许读取和发送后再回来。')
  }
  if(a==='finish4'){
   if(state.sender&&!confirm('替换当前邮件连接会清除旧邮箱凭据并取消待发队列。确认继续？'))return
   await call('google-finish',{sender:val('sender')});await refresh();plugins();mail();return notify('Google 账号已连接。请发一封测试信给自己。')
  }
  if(a==='connect'||a==='verify'){
   if(a==='connect'&&(!val('appPass')||!val('sender')))return notify('填写邮箱地址和应用授权码。')
   if(a==='connect'&&state.sender&&!confirm('重新绑定会取消待发队列。只想检查原连接请点「重新检测」。确认重新绑定？'))return
   notify('正在验证发件与只读收件权限…')
   const status=await call('link-mail',a==='verify'?{}:{service:val('service'),sender:val('sender'),password:val('appPass'),remember:$('saveMail').checked})
   await refresh();plugins();mail()
   if(!status.imap)return notify('发件已通过，收件未通过。'+(status.imap_reason||'请确认已开启 IMAP 服务。'))
   return notify(offline?'收发权限验证成功。关闭演练模式后可给自己发测试信。':'收发权限验证成功。可以给自己发一封测试信。')
  }
  if(a==='unlink'&&confirm('断开邮箱并清除本机保存的授权，取消尚未发送的队列？')){
   await api('mail-clear');await refresh();return plugins()
  }
  if(a==='self'&&confirm('仅向 '+state.sender+' 发送一封测试邮件？')){
   await call('test-mail',{sender:state.sender,confirm:true});await refresh();mail();return notify('服务器已接受。稍后点击检查是否收到。')
  }
  if(a==='received')return notify((await call('test-mail',{read:true})).found?'已在收件箱核对测试信。':'暂未收到，请稍后再查。')
  if(a==='scholar')return scholar()
  if(a==='google'){window.open('https://scholar.google.com/scholar?q='+encodeURIComponent(val('sq')),'_blank','noopener,noreferrer');return}
  if(a==='alex'){const q=val('sq');close();switchTo('main');$('strategy').value='fuzzy';return fill(q,'search')}
  if(a==='saveScholar'||a==='clearScholar'){
   if(a==='clearScholar'&&!confirm('清除本机的 Scholar 档案？'))return
   await call('scholar',{op:a==='clearScholar'?'clear':'save',title:val('st'),url:val('su'),org:val('so'),notes:val('sn'),h:val('sh'),cites:val('sc')})
   await refresh();return scholar()
  }
  if(a==='fs')return fs()
  if(a==='fsStart'){
   const x=await call('feishu',{op:'link',im:!!$('im90')?.checked,client:val('app7'),secret:val('fsSecret')})
   return modal('授权飞书账号','<p>'+link(x.link,'打开飞书授权页面')+'</p><p>确认授权码 '+esc(x.code)+'</p>'+b('fsFinish','已完成，检查授权','','primary'))
  }
  if(a==='fsFinish'||a==='fsClear'){
   await call('feishu',{op:a==='fsFinish'?'finish':'clear'});await refresh();return plugins()
  }
  if(a==='doc')return modal('飞书文档 · 前 2500 字 · 仅本机','<p class="pre">'+esc((await call('feishu',{op:'doc',id:val('doc7')})).text)+'</p>'+b('fs','返回'))
  if(a==='fsPreview'){
   const x=await call('feishu',{op:'preview',id:val('fsJob')})
   return modal('发给 '+V().feishu.name,'<p>'+esc(x.text)+'</p>'+b('fsSend','确认发送给本人',x.token,'primary'))
  }
  if(a==='fsSend'){
   const x=await call('feishu',{op:'send',token:id,confirm:true});close();return notify(x.ok?'飞书已接受':'发送结果未知，请核查')
  }
  if(a==='person'){
   const v=prompt('输入同一个人在名单中的另一邮箱。确认关联后将共同防重。留空解除从此地址建立的手动关联。')
   if(v===null)return
   await call('person',{email:id,other:v.trim().toLowerCase()});close();await refresh();return studio.act('relist')
  }
  if(a==='menu')return sessionMenu(id)
  if(a==='back')return sessionMenu(id,true)
  if(['edit','archiveAsk','deleteAsk'].includes(a))return editSession(a,id)
  if(['saveTitle','saveArchive','saveDelete'].includes(a)){
   if(!fly||fly.anchor!=='opt-'+id||fly.busy)return
   const op={saveTitle:'rename',saveArchive:'archive',saveDelete:'delete'}[a]
   const title=op==='rename'?val('editTitle7'):''
   if(op==='rename'&&!title){$('editTitle7').focus();return notify('标题不能为空')}
   const current=fly;current.busy=true
   try{
    await call('thread',{thread:id,op,title})
    if(fly===current)dismiss(true)
    if(thread===id&&op!=='rename')switchTo('main')
    await refresh()
   }finally{current.busy=false}
   return
  }
  if(a==='archive')return modal('已归档会话',Object.entries(V().threads).filter(([,v])=>v.archived).map(([k,v])=>'<div class="row">'+esc(v.title)+b('restore','恢复',k)+b('delete','删除',k,'warn')+'</div>').join('')||'暂无归档会话')
  if(['delete','restore'].includes(a)){
   if(a==='delete'&&!confirm('从归档中删除此会话？本地名单与投递记录保留。'))return
   await call('thread',{thread:id,op:a})
   close();if(thread===id&&a==='delete')switchTo('main')
   await refresh();return
  }
  if(a==='jump'){topic='';draw(false);$('j'+id.split('-')[0])?.scrollIntoView();return}
  if(a==='copy'){await navigator.clipboard.writeText(message(id));return notify('已复制')}
  if(a==='quote')return fill('> '+message(id).slice(0,1800).replaceAll('\n','\n> ')+'\n\n'+$('prompt').value,'auto')
  if(a==='side')return sideChat(message(id).slice(0,1700)+'\n\n')
  if(a==='image')return share(id)
  if(a==='png')return $('preview7').toBlob(async blob=>download('TalentScholar.png',new Uint8Array(await blob.arrayBuffer()),'image/png'))
  if(a==='pin'||a==='feedback'){
   const value=a==='pin'?'1':V().marks[thread]?.feedback?.[id]?(confirm('撤回这条本机反馈？')?'remove':''):prompt('仅保存在本机，请输入反馈内容')
   if(!value)return
   await call('thread',{op:a,thread,job:id.split('-')[0],user:id.endsWith('-q'),value});await refresh()
  }
 }
 return {init,reset,pop,dismiss,keys,plugins,act,spec,sidebar,decorate,plans}
})()
