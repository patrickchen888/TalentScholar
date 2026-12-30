'use strict'
const field80=(()=>{
 const channels={alex:'OpenAlex',crossref:'Crossref',arxiv:'arXiv',epmc:'Europe PMC',web:'网页',github:'GitHub'}
 const periods={all:'不限时间',week:'本周',7:'近 7 天',30:'近 30 天',365:'近一年',730:'近两年'}
 const b=(a,t,id='',c='mini outline')=>btn('f-'+a,t,c,id)
 const link=(url,label)=>/^https?:\/\/[^\s]+$/i.test(url||'')?'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(label)+'</a>':''
 function prose(value){
  const rich=s=>esc(s).replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>').replace(/`([^`\n]+)`/g,'<code>$1</code>')
  const lines=value.split(/\r?\n/),out=[]
  const cells=t=>t.trim().replace(/^\||\|$/g,'').split('|').map(s=>s.trim())
  const row=(v,tag)=>'<tr>'+cells(v).map(x=>'<'+tag+'>'+rich(x)+'</'+tag+'>').join('')+'</tr>'
  for(let i=0;i<lines.length;i++){
   const t=lines[i],next=lines[i+1]||''
   if(t.includes('|')&&next.includes('|')&&cells(next).every(s=>/^:?-{2,}:?$/.test(s))){
    let html='<div class="grid80"><table><thead>'+row(t,'th')+'</thead><tbody>'
    i++
    while(i+1<lines.length&&lines[i+1].includes('|'))html+=row(lines[++i],'td')
    out.push(html+'</tbody></table></div>')
   }else if(/^#{1,4}\s+/.test(t))out.push('<h3>'+rich(t.replace(/^#+\s+/,''))+'</h3>')
   else if(t.trim())out.push('<p>'+rich(t.replace(/^\s*[-*]\s+/,'•　'))+'</p>')
  }
  return '<div class="prose80">'+out.join('')+'</div>'
 }
 function stage(j,side=false){
  const d=j.diagnostics||{},batch=j.batch||{},spec=j.scope80||{}
  if(j.offline||j.local75||j.intent!=='search'&&!j.live80)return ''
  const ch=d.channels||j.live80||{}
  const underway=busy(j)||batch.state==='running'
  const heading=busy(j)?'查询与筛选':batch.state==='running'?'核对邮箱':batch.state==='paused'?'本轮补查额度已用完':batch.state==='error'||j.state==='failed'?'检索异常':batch.state==='stopped'||j.state==='cancelled'?'已停止':j.results?.length?'本轮证据':'未取得匹配来源'
  const parts=[spec.parent?'沿用上轮条件':'',periods[d.period||j.period],spec.goal?'目标 '+spec.goal+' 人':'',spec.fresh?'优先新人':'',batch.goal&&batch.ready!=null?'补查时达标 '+batch.ready+' 人':''].filter(Boolean)
  const pill=Object.entries(ch).map(([key,x])=>'<span class="'+(x.failed?'warn':'')+'">'+esc(channels[key]||key)+' <b>'+Number(x.count)+'</b>'+(x.failed?' · 异常 '+Number(x.failed):'')+'</span>').join('')
  const total=batch.total||j.total80||0,value=batch.total?batch.done:Object.keys(ch).length
  return '<section class="stage80"><div class="row"><strong>'+(underway?'◉　':'')+heading+'</strong><small>'+parts.join(' · ')+'</small></div>'+
   (underway?'<progress '+(total?'max="'+total+'" value="'+value+'"':'')+'></progress>':'')+
   '<div class="sources80">'+pill+'</div>'+
   (d.raw!==undefined?'<div class="stats80">'+[['原始来源',d.raw],['日期与去重后',d.unique],['入选证据',j.results.filter(w=>w.reason).length],['本批已查署名',batch.done||0]].map(([t,n])=>'<div><b>'+n+'</b><small>'+t+'</small></div>').join('')+'</div>':'')+
   (batch.priorRefs91?'<small>本批开始前已留存 '+Number(batch.priorRefs91)+' 条署名记录，重查可能重叠</small>':'')+
   (d.groups80||[]).map(g=>'<div class="row"><b>'+esc(g.org)+'</b>'+(!g.count?'<small>未核实到机构署名</small>':link(g.url,'查看署名证据'))+'</div>').join('')+
   (side&&batch.message?'<p>'+esc(batch.message)+'</p>':'')+
   (!side&&!underway&&spec.goal&&j.results.length&&!spec.name&&!spec.login&&j.state==='done'&&j.strategy==='fuzzy'&&list().find(x=>x.intent==='search'&&!x.offline&&!x.local75)?.id===j.id?b('more','沿用条件，再找 3 人',j.id):'')+
   (!underway&&!j.results.length&&j.state==='done'?'<div class="row">'+(j.period==='7'||j.period==='30'?b('year','仅将时间放宽至一年',j.id):'')+btn('retry','调整条件','mini outline',j.id)+'</div>':'')+'</section>'
 }
 function workCard(j,w,i){
  const first=w.target80??0,aff=w.affiliations||{},orgs=(j.diagnostics?.groups80||[]).filter(g=>g.url===w.url)
  const evidence=Object.entries(aff).filter(([k,v])=>v&&(orgs.length?orgs.some(g=>v.toLowerCase().replaceAll(' ','').includes(g.org.toLowerCase().replaceAll(' ',''))):+k===first)).slice(0,3)
  const head=w.project?'已合并 PR':w.clip80?'浏览器摘录':w.web?'公开页面':'论文'
  return '<article class="work80"><div class="row"><small>'+head+'　'+esc([w.venue,w.date].filter(Boolean).join(' · '))+'</small><div class="grow"></div>'+link(w.url,'原始出处')+'</div><b>'+esc(w.title)+'</b>'+
    '<p>'+esc(w.authors.slice(0,5).join('、'))+(w.authors.length>5?' 等 '+w.authors.length+' 人':'')+'</p>'+
    (evidence.length?'<small>'+evidence.map(([k,v])=>esc(w.authors[k]+' · '+v.slice(0,180))).join('<br>')+'</small>':'')+
    '<p>'+esc(w.review91||w.reason||'证据待核对')+'</p><div class="row">'+(w.profile?link(w.profile,'贡献者档案'):'')+
    btn('detail','查看完整证据','outline mini',j.id+':papers:'+i)+(pdfUrl(w)?btn('pdf','预览 PDF','mini outline',j.id+':'+i):'')+
    b('authors','查看署名',j.id+':'+i)+'</div>'+(typeof coach92==='undefined'?'':coach92.vote(j,w,i))+'</article>'
 }
 function profile(j,p,w){
   const n=p.ref.split('.')[1],same=(j.people||[]).filter(x=>{
    const r=j.results[x.paper],i=x.ref.split('.')[1]
    return x===p||w.github&&r.github===w.github||w.orcids?.[n]&&r.orcids?.[i]===w.orcids[n]||w.authorIds?.[n]&&r.authorIds?.[i]===w.authorIds[n]
   })
   const works=same.map(x=>j.results[x.paper])
   return '<section class="bio80"><div class="row"><b class="avatar80">'+esc(p.row[0].slice(0,1))+'</b><div><h2>'+esc(p.row[0])+'</h2><small>'+esc(p.row[1]||'单位未核实')+'</small></div></div>'+
    '<p>'+esc(w.project?'公开工程贡献 · '+w.github:w.clip80?'手动摘录 · 需核实':w.authorIds?.[n]||w.orcids?.[n]?'以作者标识关联本轮成果':'同名者不自动合并')+'</p>'+
    (w.metrics80?.length?'<p>'+esc(w.metrics80.join(' · '))+'</p>':'')+
    '<div class="row">'+link(w.profile,'公开个人档案')+link(w.url,'来源记录')+'</div>'+
    '<h3>相关工作</h3>'+works.slice(0,5).map(r=>'<p>'+link(r.url,r.title)+'<br><small>'+esc([r.date,r.reason].filter(Boolean).join(' · '))+'</small></p>').join('')+
    (w.changes||[]).slice(1).map(r=>'<p>'+link(r.url,r.title)+'</p>').join('')+
    b('copy','复制人物摘要',j.id+':'+p.ref)+'</section>'
 }
 function groups(j,local,picked,existing,ids,audit=false){
   const sets=[[],[],[],[]]
   for(const row of local){
     const old=existing.has(row.person),x=ids[row.email]
     const k=row.conflict?3:!old?0:x.first>=j.created?1:2
     sets[k].push(row)
   }
   if(audit){
    const seen=new Set(),rows=[]
    for(const x of sets.flat()){
     if(seen.has(x.person))continue
     seen.add(x.person)
     rows.push(x)
     if(rows.length===5)break
    }
    return rows
   }
   return sets.map((arr,k)=>{
    if(!arr.length)return ''
    const people=new Set(arr.map(x=>x.person))
    return '<section class="candidates80"><div class="row"><b>'+['首次出现','旧人新地址','历史地址','归属冲突'][k]+'</b><small>'+(k===3?'需复核':people.size+' 人')+' · '+arr.length+' 个地址</small></div>'+
    arr.map(({p,n,h,email,history,conflict})=>{
      const w=j.results[p.paper],held=history||conflict||ids[email]?.held
      const evidence=h.url?link(h.url,h.channel||'核对出处'):esc(h.channel||'手工录入')
      return '<div class="line80"><input type="checkbox" '+(held?'disabled ':'')+'aria-label="选择 '+esc(email)+'" data-jobpick="'+j.id+'" value="'+esc(email)+'" '+(picked.has(email)?'checked':'')+'>'+
        btn('detail','<b>'+esc(p.row[0])+'</b><small>'+esc(p.row[1]||w.venue)+'</small>','person80',j.id+':people:'+n)+
        '<div class="addr80">'+esc(email)+'<small>'+evidence+' · '+esc(conflict?'归属冲突':history?studio.label(history):held?'暂缓':p.notes.email?.trim().toLowerCase()===email?'已核实':h.strong?'强关联':'待核实')+'</small></div>'+
        '<div class="basis80">'+link(w.url,w.title)+'<small>'+esc([w.date,w.reason].filter(Boolean).join(' · '))+'</small></div></div>'
    }).join('')+'</section>'
   }).join('')
 }
 function review(j,local){
   const found=new Set(local.map(x=>x.p.ref))
   const arr=[]
   j.people.forEach((p,n)=>{
    const w=j.results[p.paper]
    if(!w.reason||found.has(p.ref)||w.target80!=null&&w.target80!==Number(p.ref.split('.')[1]))return
    arr.push({p,n})
   })
   if(!arr.length)return ''
   return '<details class="review80"><summary>仅供核对 · '+arr.length+' 条署名未计入邮箱名单</summary>'+arr.slice(0,30).map(({p,n})=>'<div class="row">'+btn('detail',esc(p.row[0]),'mini outline',j.id+':people:'+n)+'<small>'+esc(p.lead?.error?'渠道异常':p.lead?.hits?.length?'重复地址':p.lead?.status?'未发现明文邮箱':'未补查')+'</small></div>').join('')+(arr.length>30?'<small>其余署名见来源列表。</small>':'')+'</details>'
 }
 function papers(j){
  const top=j.results.map((w,i)=>[w,i]).filter(([w])=>w.reason)
  const support=j.results.map((w,i)=>[w,i]).filter(([w])=>w.review91)
  return (top.length?'<section class="works80">'+top.slice(0,2).map(([w,i])=>workCard(j,w,i)).join('')+'</section>':'')+
    (top.length>2?'<details><summary>其余入选证据 · '+(top.length-2)+' 条</summary><section class="works80">'+top.slice(2).map(([w,i])=>workCard(j,w,i)).join('')+'</section></details>':'')+
    (support.length?'<details><summary>辅助证据待核 · '+support.length+' 条，未计入核心贡献</summary><section class="works80">'+support.map(([w,i])=>workCard(j,w,i)).join('')+'</section></details>':'')+
    '<details><summary>全部来源 · '+j.papers.length+' 条</summary>'+table(j,'papers')+'</details>'
 }
 function act(a,id){
  const [key,n]=id.split(':'),j=getJob(key)
  if(a==='authors'){
    const w=j.results[n]
    return modal('核对原始署名','<p>'+link(w.url,w.title)+'</p>'+j.people.map((p,i)=>p.paper===Number(n)?'<div class="row">'+btn('detail80',esc(p.row[0]),'outline mini',key+':people:'+i)+'<small>'+esc(p.row[1]||'单位未列出')+'</small></div>':'').join(''))
  }
  if(a==='more'){
    if($('prompt').value.trim()&&!confirm('用补充检索需求替换当前草稿？'))return
    if(slots()[0]!==j.chat)return notify('请先将对话模型切回 '+name(j.chat)+'，再沿用原需求。')
    $('period').value=j.period;$('strategy').value='fuzzy'
    return fill('保留上轮条件，排除上一轮的全部人选，再找 3 位不同的人，区分新人和旧人新地址。','search')
  }
  if(a==='year'){
    $('period').value='365'
    $('strategy').value=j.strategy
    $('opening').value=j.opening||''
    return fill(j.text.replace(/(?:最近|近)\s*(?:7|七|30|三十)\s*天|本周/g,'近一年'),'search')
  }
  if(a==='copy'){
   const p=j.people.find(x=>x.ref===n),w=j.results[p.paper]
   return navigator.clipboard.writeText([p.row[0],p.row[1],w.title,w.url,...(p.lead?.hits||[]).map(h=>h.email+' · '+h.url)].filter(Boolean).join('\n')).then(()=>notify('人物摘要已复制'))
  }
 }
 return {stage,prose,workCard,profile,groups,review,papers,act}
})()
