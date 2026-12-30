'use strict'
const coach92=(()=>{
 const call=(op,data={})=>api('coach92',{op,...data})
 const b=(action,label,id='',css='outline mini')=>btn('r92-'+action,label,css,id)
 let session=null,lock=false
 function settings(){
  const on=!!state.v7?.coach92?.dev
  return '<div class="row trialPref arcBtns"><b>实习生存档</b><div class="grow"></div>'+b('arcExport','导出完整存档')+b('arcImport','恢复完整存档')+'</div><div class="row trialPref"><b>团队管理</b><div class="grow"></div>'+b('team','团队共享')+'</div><div class="row trialPref"><b>开发者模式</b><div class="grow"></div><span>'+(on?'开':'关')+'</span>'+
   '<button data-a="r92-toggle" type="button" class="trialSwitch" role="switch" aria-label="开发者模式" aria-checked="'+on+'"></button></div>'+
   (on?'<div class="row">'+b('panel','调试面板')+b('pack','导出带教文件')+b('load','导入实习生')+'</div>'+
     '<div class="row dangerZone">'+b('life','重置账号信息','reset','mini dangerLife')+b('life','注销账号','delete','mini dangerLife solidLife')+'</div>':'')+'<hr>'
 }
 function entry(){
  const s=state.v7?.coach92
  return '<div class="row">'+b('panel','证据排序 · '+(s?.count||0)+' 条反馈')+(s?.pending?'<b class="mint92">有新方案待审</b>':'')+'</div>'
 }
 function vote(j,w,i){
  if(!state.v7?.advisor?.enabled||offline||j.offline||j.local75||j.scheduled||j.state!=='done'||!w.reason||w.review91||j.thread?.startsWith('side_'))return ''
  return '<div class="row hint92"><small>'+esc((w.signals92||[]).slice(0,3).join(' · ')||'按作品类型反馈')+'</small><div class="grow"></div>'+b('vote','排序反馈',j.id+':'+i)+'</div>'
 }
 function weightTable(s,next){
  return '<div class="weights92">'+s.names.map((label,i)=>'<div><small>'+esc(label)+'</small><b>'+s.weights[i]+(next&&next[i]!==s.weights[i]?'<span> → '+next[i]+'</span>':'')+'</b></div>').join('')+'</div>'
 }
 function connected(){
  const v=state.v7
  return [['DeepSeek',v.linked.deepseek],['发件邮箱',state.sender],['听写组件',v.voice81]].map(([name,value])=>'<span>'+name+' · '+(value?'已配置':'未配置')+'</span>').join('')
 }
 function panel(s){
  const c=s.candidate
  modal(s.dev?'调试面板':'证据排序','<section class="learn92">'+
   (s.dev?'<div class="row">'+b('pack','导出带教文件','','primary mini')+b('load','导入实习生')+'<div class="grow"></div>'+b('panel','刷新')+'</div>':'')+
   '<div class="row"><h2>本地排序 · R'+s.version+'</h2><div class="grow"></div><b class="mint92">'+(!s.enabled?'已暂停':c?.ok?'有方案待审':'收集反馈中')+'</b></div>'+
   '<div class="counts92"><span>优先 '+s.yes+'</span><span>降权 '+s.no+'</span><span>本地计算 · 无模型调用</span></div>'+
   '<p>在正式检索的论文或项目卡点「排序反馈」。两类各满 3 篇后自动比较，按作品去重，最多留 96 篇。只调整后续普通检索的展示和补查顺序。</p>'+
   weightTable(s,c?.weights)+
   (c?'<div class="card"><b>排序对照 · '+c.tried+' 个方案</b><p>训练配对 '+c.before+'% → '+c.after+'%　留出配对 '+c.old+'% → '+c.new+'%</p>'+
    '<small>留出 '+c.held+' 条反馈，比较优先作品是否排在降权作品前。平分计半分。这个比例不表示真实人选命中率。</small><p>'+
    (c.ok?'两组均有改善，需本人确认后生效。':'两组未同时改善，保留当前排序。')+'</p>'+
    (c.ok&&s.enabled?b('publish','启用新排序','','primary mini'):'')+'</div>':'<small>样本不足时继续使用已生效的排序。暂停长期记忆后使用默认排序。</small>')+
   '<div class="row">'+(s.undo?b('undo','回退上次启用或导入'):'')+b('reset','清空排序学习','','mini warn')+'</div>'+
   (s.dev?'<hr><h2>运行状态</h2><div class="counts92">'+connected()+'</div><p>TalentScholar 1.0.0-rc.4 · '+esc(s.runtime)+'</p><small>本机任务 '+s.counts.jobs+' · 带教 '+s.counts.lessons+' · 最近 12 次变更</small>'+
   s.logs.map(log=>'<div class="event92"><span>R'+log.revision+'　'+esc(log.kind)+'</span><small>'+esc(new Date(log.at*1000).toLocaleString())+'</small></div>').join('')+'<hr>'+b('general','通用设置'):'')+'</section>')
 }
 function pack(s){
  const p=s.transfer
  modal('导出带教文件','<section class="learn92"><h2>实习生 · '+esc(p.tone)+'</h2>'+
   '<p>默认只带走语气和已启用的排序。不会打包账号、密钥、邮箱设置、对话、名单、原始反馈或待办。</p>'+
   (p.intern?'<label class="row"><input type="checkbox" id="name92"> 包含昵称 · '+esc(p.intern)+'</label>':'')+
   '<h2>可选带教规则 · '+p.items.length+'</h2><small>请逐条确认文字中没有真实姓名、内部岗位或其他隐私。规则可能随咨询提交给接收方所选模型。已排除 '+(s.counts.lessons-p.items.length)+' 条疑似敏感规则。</small>'+
   (p.items.length?'<div class="row">'+b('all','全选可分享规则')+b('none','取消全选')+'</div>':'')+
   '<div class="list92">'+p.items.map(x=>'<label><input type="checkbox" data-share92="'+x.i+'"><span><b>'+esc(x.key)+'</b><br>'+esc(x.value)+'</span></label>').join('')+'</div>'+
   '<div class="row">'+b('save','一键导出 JSON','','primary')+b('panel','返回')+'</div></section>')
 }
 function load(){
  modal('导入实习生','<section class="learn92"><p>选择可信同事导出的 JSON 文件。先在本机预览，再确认是否合并。</p>'+
   '<input id="file92" type="file" accept=".json,application/json"><div class="row">'+b('inspect','核对文件','','primary')+b('panel','返回')+'</div></section>')
 }
 function preview(s,review){
  const x=review.data
  modal('核对带教内容','<section class="learn92"><h2>'+esc(x.intern||'沿用本机昵称')+' · '+esc(x.tone)+'</h2>'+
   '<p>将替换语气、排序和文件提供的昵称，重开一轮反馈收集。可立即回退。保留你的账号、导师昵称、记忆开关和原有其他规则。</p>'+
   weightTable(s,x.weights)+'<h2>'+x.lessons.length+' 条规则 · '+review.conflicts.length+' 项同名</h2>'+
   '<div class="list92">'+x.lessons.map(r=>'<div><b>'+esc(r.key)+(review.conflicts.includes(r.key)?' · 同名':'')+'</b><br>'+esc(r.value)+'</div>').join('')+'</div>'+
   (review.conflicts.length?'<label class="row"><input type="checkbox" id="replace92"> 用导入内容覆盖同名规则</label>':'')+
   '<p>校验和只能检查文件完整性。请核对来源与文字，导入的规则可能随主会话提交给当前模型。</p><label class="row"><input type="checkbox" id="consent92"> 已核对全部内容并同意导入</label>'+
   '<div class="row">'+b('apply','确认合并','','primary')+b('panel','取消')+'</div></section>')
 }
 function audit(j){
  if(!j||!state.v7?.coach92?.dev||j.offline||j.batch?.state==='running')throw Error('请等待本批完成后再复核。')
  const rows=studio.report(j,true)
  if(!rows.length)throw Error('暂无可复核记录。')
  const link=(url,label)=>/^https?:\/\//i.test(url||'')?'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(label)+'</a>':esc(label)
  modal('前五复核','<section class="learn92"><p>按打开时的显示顺序，每人取首个地址。核对个人技术贡献和地址归属，有明确依据才打勾。仅本次统计，关闭后清空。</p>'+
   rows.map(({p,h,email,conflict},i)=>{
    const w=j.results[p.paper]
    return '<div class="card"><b>'+(i+1)+'　'+esc(p.row[0])+'</b><p>'+link(w.url,w.title)+'</p><p>'+link(h.url,email)+(conflict?' · 归属冲突':'')+'</p>'+
    '<div class="row"><label><input type="checkbox" id="tech92-'+i+'"> 方向有据</label><label><input type="checkbox" id="addr92-'+i+'" '+(conflict?'disabled':'')+'> 地址有据</label></div></div>'
   }).join('')+'<div class="row">'+b('count','计算交集',rows.length,'primary mini')+'<b id="score92" aria-live="polite"></b></div></section>')
 }
 async function teamAction(action){
  const rpc=(op,args={})=>api('team1',{op,...args})
  if(action==='team'){
   const s=await rpc('status')
   session={team:s}
   modal('团队共享','<section class="learn92 teamPane"><div class="row"><b>'+esc(s.email)+'</b><div class="grow"></div><b class="mint92">'+(s.connected?'已连接':'未连接')+'</b></div>'+
    '<p>仅连接管理员单独分给你的私有同步目录。可访问该目录的人可读取共享内容。请勿使用全员可见的文件夹。</p>'+
    (s.past?.records?'<p>已恢复的历史共享统计 · '+esc(s.past.calls)+' 次模型返回 · '+esc(s.past.tokens)+' Token。仅本机可见，未同步给团队。</p>':'')+
    (s.connected?'<code class="pathLife">'+esc(s.path)+'</code><p>上次写入 '+esc(new Date(s.last*1000).toLocaleString())+' · '+s.calls+' 次返回 · '+s.tokens+' Token · '+s.unknown+' 次未报告用量</p>'+(s.error?'<p class="lifeNote">'+esc(s.error)+'</p>':''):
    '<label>专属子目录的本机路径<input type="text" autocomplete="off" id="teamPath" placeholder="例如 D:\\团队同步\\TS-…"></label>')+
    '<p>连接后共享注册邮箱、已记录的注册时间、本次及后续登录和退出动态、在线状态及模型返回的用量。每约 20 秒更新。不会共享密码、密钥、对话、候选名单或邮件。</p>'+
    '<details id="teamIntern" '+(s.intern?'open':'')+'><summary>选择实习生共享范围</summary>'+
    '<label class="row"><input type="checkbox" id="teamShare" '+(s.intern?'checked':'')+'> 持续共享语气与已启用的排序参数</label>'+
    '<p>开启后可额外选取以下文字。新增或改写的内容需要重新勾选。</p>'+
    (s.name?'<label class="row"><input id="teamName" type="checkbox" '+(s.nickname?'checked':'')+'> 昵称 · '+esc(s.name)+'</label>':'')+
    s.items.map(r=>'<label class="row"><input class="teamRule" type="checkbox" value="'+r.i+'" '+(s.chosen?.includes(r.i)?'checked':'')+'>'+esc(r.key)+' · '+esc(r.value)+'</label>').join('')+'</details>'+
    '<div class="row">'+b('teamCheck',s.connected?'预览变更':'预览共享','','primary mini')+(s.connected?b('teamStop','停止共享','','mini dangerLife'):'')+b('general','返回')+'</div></section>')
   return
  }
  if(action==='teamConfirm'){
   if(!session?.teamTicket||!$('teamAccept')?.checked)throw Error('请先勾选确认。')
   const result=await rpc('confirm',{ticket:session.teamTicket,confirm:true})
   session=null
   modal('团队共享','<p>'+(result.stopped?(result.removed?'共享已停止，已移除本机同步目录中的快照。':'共享已停止，旧快照无法移除，请联系管理员清理。'):'已写入专属目录。跨电脑更新还需等待同步软件完成传输。')+'</p>'+b('general','返回通用设置'))
   return
  }
  const s=session?.team
  if(!s)throw Error('请重新打开团队共享。')
  const p=await rpc('preview',{rev:s.rev,path:$('teamPath')?.value.trim().replace(/^"|"$/g,''),stop:action==='teamStop',intern:!!$('teamShare')?.checked,name:!!$('teamName')?.checked,selected:Array.from(document.querySelectorAll('.teamRule:checked'),x=>Number(x.value))})
  session={teamTicket:p.ticket}
  const info=p.file?JSON.parse(p.file).data:null
  modal(p.stop?'停止共享':'核对共享内容','<section class="learn92 teamPane"><b>'+esc(p.email)+'</b><code class="pathLife">'+esc(p.path)+'</code>'+
   (p.stop?'<p>停止写入并尝试删除当前同步快照。已被下载的副本或历史版本无法撤回。</p>':
    '<p>共享注册邮箱、注册时间（如有）、加入时间、本次登录及后续最近 40 条登录、退出等动态、在线状态、累计模型回复次数和已报告的 Token 总量。</p>'+
    (info?'<div class="card"><b>实习生 · '+esc(info.tone)+' · 排序参数 '+esc(info.weights.join(' / '))+'</b><p>'+esc(info.intern||'不含昵称')+' · '+info.lessons.length+' 条带教</p>'+info.lessons.map(x=>'<p>'+esc(x.key)+' · '+esc(x.value)+'</p>').join('')+'</div>':'<p>不共享实习生文件。</p>')+
    '<p>共享文件为明文。请核实目录权限及带教文字。可在此停止共享，已下载的副本无法撤回。</p>')+
   '<label class="row"><input id="teamAccept" type="checkbox">'+(p.stop?'确认断开团队共享':'我已核对目录和内容，同意持续共享上述信息')+'</label><div class="row">'+b('teamConfirm',p.stop?'停止共享':'确认共享','','primary mini')+b('team','取消')+'</div></section>')
 }
 const arc=(op,d={})=>api('archive3',{op,...d})
 function count3(c){
  return '<div class="counts92">'+[['任务和对话',c.jobs],['邮箱记录',c.contacts4],['投递台账',c.mail],['批量投递',c.dispatch4],['岗位',c.openings],['拒绝联系',c.suppression]].map(([k,v])=>'<span>'+k+' · '+v+'</span>').join('')+'</div>'
 }
 const password3=(label,id)=>'<label>'+label+'<input type="password" id="'+id+'" autocomplete="off" maxlength="128"></label>'
 const archivePath=x=>'<code id="backupPath" class="pathLife">'+esc(x)+'</code>'
 const cancel3=()=>b('general','取消')
 async function archiveAction(a){
  if(a==='arcExport'){
   const x=await arc('prepare')
   session={arc:x.ticket}
   return modal('导出完整存档','<section class="learn92 arc3"><b>'+esc(x.email)+'</b>'+count3(x.counts)+
    '<p>保存本机的对话、带教、偏好、搜索证据、名单、往来记录、计划和已记住的密钥与邮箱授权。数据只写入本机。</p>'+
    '<p class="lifeNote">请单独保管 ZIP。恢复时需要原邮箱和此刻的登录密码，遗忘密码无法解密。分享带教请用开发者模式的 JSON。</p>'+
    archivePath(x.path)+password3('本机登录密码','arcPass')+'<div class="row">'+b('arcSave','加密并导出','','primary mini')+cancel3()+'</div></section>')
  }
  if(a==='arcImport'){
   session=null
   return modal('恢复完整存档','<section class="learn92 arc3"><b>选择你自己的账号 ZIP</b><p>在新电脑上先用原邮箱注册并登录。密码可以不同。无须解压，文件仅在本机读取。</p>'+
    '<input id="arcFile" type="file" accept=".zip,application/zip">'+password3('导出时的原登录密码','arcOld')+
    '<p>请只使用自己的备份。团队分享的 JSON 应从「开发者模式 → 导入实习生」导入。</p><div class="row">'+b('arcRead','解密并预览','','primary mini')+cancel3()+'</div></section>')
  }
  if(a==='arcRead'){
   const file=$('arcFile').files[0],password=$('arcOld').value
   if(!file||!password)throw Error('请选择账号 ZIP 并输入导出时的密码。')
   $('arcOld').value=''
   const {ticket}=await arc('begin',{size:file.size})
   session={arc:ticket}
   const keep=()=>session?.arc===ticket&&$('modal').open
   let at=0
   while(at<file.size){
    if(!keep())return
    const raw=new Uint8Array(await file.slice(at,at+524288).arrayBuffer())
    let s=''
    for(let i=0;i<raw.length;i+=8192)s+=String.fromCharCode(...raw.subarray(i,i+8192))
    const x=await arc('chunk',{ticket,offset:at,data:btoa(s)})
    at=x.offset
    if(keep())$('note').textContent='在本机读取 '+Math.round(100*at/file.size)+'% · 正在校验'
   }
   const x=await arc('inspect',{ticket,password})
   if(!keep())return
   const v=x.summary
   return modal('核对存档并恢复','<section class="learn92 arc3"><b>'+esc(x.email)+'　·　'+esc(v.nickname||'未命名实习生')+'</b>'+
    '<p>'+esc(new Date(v.created*1000).toLocaleString())+' · '+esc(v.app)+' · 已保存的凭据 '+v.slots.length+' 项</p>'+
    '<h3>存档内容</h3>'+count3(v.counts)+'<h3>当前工作区</h3>'+count3(x.current)+
    '<p class="lifeNote">恢复将替换当前工作区，并保留本机新增的拒联地址。恢复后请先核对发件箱。定时任务暂停，原待发队列不会重发，团队共享断开。</p>'+
    '<small>先用当前密码自动导出回退包</small>'+archivePath(x.path)+password3('当前电脑的本机登录密码','arcPass')+
    '<label class="row"><input id="arcYes" type="checkbox">我确认这是自己的存档，同意替换当前工作区</label>'+
    '<div class="row">'+b('arcApply','备份当前数据并恢复','','primary mini')+cancel3()+'</div></section>')
  }
  const ticket=session?.arc,password=$('arcPass').value,restore=a==='arcApply'
  if(!ticket||!password)throw Error('请输入当前本机登录密码。')
  if(restore&&!$('arcYes').checked)throw Error('请勾选替换确认。')
  $('arcPass').value=''
  session=null
  modal(restore?'正在恢复':'正在导出','<p>正在校验加密存档，请勿关闭窗口或停止服务。</p>')
  let x
  try{x=await arc(restore?'restore':'export',{password,confirm:true,ticket})}
  catch(err){return modal('存档操作未完成','<p>'+esc(err.message)+'</p>'+b('general','返回通用设置'))}
  if(restore)return afterSwitch(x)
  modal('完整存档已导出','<section class="learn92 arc3"><b>已加密并通过回读校验</b>'+archivePath(x.path)+
   '<p>请把 ZIP 另存到安全位置。切勿发给同事或放入团队共享目录。</p><div class="row">'+b('folder','复制目录路径')+btn('close','知道了','primary mini')+'</div></section>')
 }
 async function prepareLife(kind){
  const p=await api('account-life',{kind,stage:'preview'})
  const del=kind==='delete'
  modal(del?'注销账号':'重置账号信息','<section class="learn92"><b>'+esc(p.email)+'</b>'+
   '<p>'+(del?'永久删除本机账号并自动退出。重新注册前将无法登录。':'保留本机登录、界面、模型、昵称、语气及偏好开关，回到空白工作台。')+'</p>'+
   '<p class="lifeNote">清除会话、带教、排序学习、名单、岗位、任务、触达记录、名片、密钥和邮箱授权。无法撤回已发邮件。操作不可撤销。</p>'+
   '<div class="card"><b>先导出完整账号 ZIP，再清理</b><p>存档含本机记录、带教、已保存的密钥和邮箱授权。用当前登录密码加密，恢复需同一邮箱。请保管好文件与密码。导出失败将停止清理。</p>'+
   '<code class="pathLife">'+esc(p.path)+'</code></div>'+
   '<label>输入本机登录密码确认<input type="password" autocomplete="off" id="lifePass" maxlength="128"></label>'+
   '<div class="row">'+b('general','取消')+b('commit',del?'导出并永久注销':'导出并重置',kind,'mini dangerLife solidLife')+'</div></section>')
  session={kind,ticket:p.ticket}
 }
 async function commitLife(kind){
  if(session?.kind!==kind||!session.ticket)throw Error('请重新打开账号操作。')
  const password=$('lifePass').value
  if(!password)throw Error('请填写本机登录密码。')
  $('lifePass').value=''
  const ticket=session.ticket
  session=null
  let r
  try{r=await api('account-life',{stage:'confirm',kind,ticket,password,confirm:true})}
  catch(e){
   if($('modal').open)modal('操作未完成','<p>'+esc(e.message)+'</p>'+b('general','返回通用设置'))
   else notify(e.message)
   return
  }
  afterSwitch(r)
 }
 function afterSwitch(r){
  if(r.token)sessionStorage.setItem('talentscholar.active',r.token)
  else sessionStorage.removeItem('talentscholar.active')
  sessionStorage.setItem('ts.account.notice',JSON.stringify({restored:r.restored,login:r.login,deleted:r.deleted,removed:r.removed,teamRemoved:r.teamRemoved,path:r.path}))
  location.replace('/')
 }
 function receipt(){
  const saved=sessionStorage.getItem('ts.account.notice')
  if(!saved)return
  sessionStorage.removeItem('ts.account.notice')
  const x=JSON.parse(saved)
  modal(x.restored?'完整存档已恢复':x.deleted?'账号已注销，已退出':'账号已重置','<section class="learn92">'+
   (x.teamRemoved===false?'<p class="lifeNote">已停止共享，旧快照未能移除，请联系管理员清理。</p>':'')+(x.removed?'':'<p class="lifeNote">部分旧文件被占用，尚未彻底清理。请停止后台服务后重启，系统会重试。</p>')+
   (x.login?'<p>请重新登录。</p>':'')+(x.restored?'<b>恢复前的回退包</b>':'<b>完整账号存档已导出</b>')+archivePath(x.path)+
   (x.restored?'<p>请检查对话、名单、凭据与近期投递。定时任务和共享需重新启用。不会自动补发邮件。</p>':'<p>如需恢复，用同一邮箱登录，打开「通用设置 → 恢复完整存档」，选择此 ZIP，输入原密码。</p>')+
   '<div class="row">'+b('folder','复制目录路径')+btn('close','知道了','primary mini')+'</div></section>')
 }
 async function act(a,id){
  if(lock)return
  lock=true
  try{
   if(a.startsWith('arc'))return await archiveAction(a)
   if(a.startsWith('team'))return await teamAction(a)
   if(a==='life')return await prepareLife(id)
   if(a==='commit')return await commitLife(id)
   if(a==='folder'){
    const x=$('backupPath').textContent.replace(/[\\/][^\\/]+$/,'')
    if(x)await navigator.clipboard.writeText(x)
    return notify('已复制目录路径。粘贴到资源管理器地址栏即可打开。')
   }
   if(a==='toggle'){
    await call('developer',{value:!state.v7.coach92.dev})
    await refresh()
    return comfort.act('general')
   }
   if(a==='general')return comfort.act('general')
   if(a==='audit')return audit(getJob(id))
   if(a==='count'){
    let tech=0,addr=0,both=0
    for(let i=0;i<Math.min(5,+id);i++){
     const t=$('tech92-'+i).checked,x=$('addr92-'+i),v=x.checked&&!x.disabled
     tech+=+t;addr+=+v;both+=+(t&&v)
    }
    $('score92').textContent='共 '+id+' 人 · 方向 '+tech+' · 地址 '+addr+' · 双证据 '+both
    return
   }
   if(a==='vote'){
    const [key,i]=id.split(':'),w=getJob(key)?.results?.[i]
    if(!w)return notify('请重新打开任务。')
    return modal('排序反馈','<h2>'+esc(w.title)+'</h2><p>类似的技术证据值得优先查看吗？这只影响本账号的学习样本，重复标记会更新原意见。</p><div class="row">'+b('rate','优先查看',id+':1','primary mini')+b('rate','降低优先级',id+':-1')+b('rate','撤销标记',id+':0')+'</div>')
   }
   if(a==='rate'){
    const [job,index,sign]=id.split(':')
    const res=await call('rate',{job,index:+index,sign:+sign})
    await refresh()
    $('modal').close()
    notify('已更新 · '+res.count+' 条反馈'+(res.pending?' · 请在带教记录审核新排序':''))
    return
   }
   if(['panel','load','pack'].includes(a)){
    const s=await call('status')
    session={s}
    if(a==='panel')return panel(s)
    if(!s.dev)throw Error('请先开启开发者模式。')
    return a==='pack'?pack(s):load()
   }
   const s=session?.s
   if(!s)throw Error('请重新打开面板。')
   const revision=s.revision
   if(a==='all'||a==='none'){
    for(const el of $('panel').querySelectorAll('[data-share92]'))el.checked=a==='all'
    return
   }
   if(a==='save'){
    const selected=Array.from($('panel').querySelectorAll('[data-share92]:checked'),x=>Number(x.dataset.share92))
    const r=await call('export',{revision,selected,name:!!$('name92')?.checked})
    download('TalentScholar-intern-R'+s.version+'.json',r.file,'application/json')
    return notify('已生成文件，包含 '+selected.length+' 条文字规则。')
   }
   if(a==='inspect'){
    const f=$('file92').files?.[0]
    if(!f||f.size>196608)throw Error('请选择不超过 192 KiB 的 JSON 文件。')
    const file=await f.text()
    const review=await call('inspect',{file,revision})
    session={s,file,check:review.check}
    return preview(s,review)
   }
   if(a==='apply'){
    if(!$('consent92').checked)throw Error('请先核对带教内容。')
    await call('import',{revision,file:session.file,check:session.check,confirm:true,overwrite:!!$('replace92')?.checked})
   }else{
    const note={publish:'只对以后的普通检索启用此排序？',undo:'回退最近一次启用或导入？已完成的任务保持原状。',reset:'清空本账号的排序反馈和回退记录，恢复默认权重？手动带教仍保留。'}[a]
    if(!note||!confirm(note))return
    await call(a,{revision,confirm:true})
   }
   session=null
   await refresh()
   const updated=await call('status')
   session={s:updated}
   panel(updated)
   notify('已保存，本轮以前的搜索记录保持原状。')
  }finally{lock=false}
 }
 $('modal').addEventListener('close',()=>{if(!$('modal').open){if(session?.arc)arc('cancel',{ticket:session.arc}).catch(()=>{});session=null}})
 return {settings,entry,vote,act,receipt}
})()
