'use strict'
const composer81=(()=>{
 const shelf=$('shelf81'),review=$('review81'),byThread=new Map()
 let next=0,reading=Promise.resolve()
 const files=()=>byThread.get(thread)||[]
 const canSee=()=>slots()[0]==='flash'||slots()[0]?.startsWith('gpt-')
 const glyph=path=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7">'+path+'</svg>'
 const fileIcon=glyph('<path d="M6 3h8l5 5v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1M14 3v6h5M9 13h6M9 17h4"/>')
 const photoIcon=glyph('<rect x="3" y="3" width="18" height="18" rx="4"/><circle cx="9" cy="9" r="2"/><path d="m4 18 5-5 3 3 4-5 5 6"/>')
 function menu(){
  const lang=input80.language()
  const html='<button role="menuitem" data-a="a-file">'+fileIcon+'导入文件</button><button role="menuitem" data-a="a-photo">'+photoIcon+'导入图片</button>'+
    '<div class="lang81"><span>'+(state.v7?.voice81?'本地听写':'联网听写')+'</span>'+['zh','en'].map(k=>'<button data-a="i-'+k+'" aria-pressed="'+(k===lang)+'">'+(k==='zh'?'中文':'EN')+'</button>').join('')+'</div>'
  if(pro.pop('plus81','add','添加附件与听写语种',html))$('fly7').querySelector('button').focus({preventScroll:true})
 }
 function readData(f){
  return new Promise((resolve,reject)=>{
   const reader=new FileReader()
   reader.onload=()=>resolve(reader.result.split(',')[1])
   reader.onerror=()=>reject(Error('无法读取此文件。'))
   reader.readAsDataURL(f)
  })
 }
 async function image(f,item){
  const bm=await createImageBitmap(f)
  try{
   if(bm.width*bm.height>36000000)throw Error('图片过大，请裁剪后再导入。')
   const c=document.createElement('canvas'),ctx=c.getContext('2d')
   let scale=Math.min(1,2560/Math.max(bm.width,bm.height))
   for(let n=0;n<5;n++){
    c.width=Math.max(1,Math.round(bm.width*scale));c.height=Math.max(1,Math.round(bm.height*scale))
    ctx.fillStyle='#fff';ctx.fillRect(0,0,c.width,c.height);ctx.drawImage(bm,0,0,c.width,c.height)
    const data=c.toDataURL('image/png').split(',')[1]
    if(data&&data.length<=6900000){
     item.png=data;item.size=c.width+' × '+c.height
     const thumb=document.createElement('canvas')
     thumb.width=200;thumb.height=Math.max(1,Math.min(160,Math.round(200*c.height/c.width)))
     thumb.getContext('2d').drawImage(c,0,0,thumb.width,thumb.height)
     item.thumb=thumb
     return data
    }
    scale*=.75
   }
   throw Error('请裁剪图片后重试。')
  }finally{bm.close()}
 }
 async function load(item,file,owner){
  if(!byThread.get(owner)?.includes(item))return
  try{
   const data=item.photo?await image(file,item):await readData(file)
   const res=await api('extract81',{data,ext:item.ext})
   item.text=res.text;item.masked=res.masked;item.cut=res.cut
  }catch(e){item.error=e.message||'读取失败，请换一个文件。'}
  item.pending=false
  if(owner===thread)render()
 }
 function add(batch){
  if(input80.active()||submitting)return notify('请先结束听写或等待提交完成。')
  const owner=thread,rows=files()
  if(!rows.length&&[...byThread.values()].filter(x=>x.length).length>=4)return notify('请先处理其他会话中未发送的附件。')
  for(const f of batch){
   if(rows.length>=4){notify('每次最多添加 4 份材料。');break}
   if(!f.size||f.size>12*1024*1024){notify('请添加不超过 12 MB 的非空文件。');continue}
   const ext=(f.name.split('.').pop()||'').toLowerCase()
   const photo=/^(png|jpe?g|webp)$/.test(ext)||/^image\/(png|jpeg|webp)$/.test(f.type)
   if(!photo&&!/^(txt|md|tsv|csv|json|log|docx|pptx|xlsx|pdf)$/.test(ext)){notify('暂不支持该格式。请另存为 PDF、DOCX、XLSX、PPTX 或文本。');continue}
   const item={id:String(++next),name:f.name||'截图',photo,ext:photo?'png':ext,text:'',pending:true}
   rows.push(item);byThread.set(owner,rows)
   reading=reading.then(()=>load(item,f,owner)).catch(e=>notify(e.message))
  }
  render()
 }
 function render(){
  const items=files()
  delete review.dataset.ask;delete review.dataset.model
  shelf.hidden=!items.length
  review.hidden=true;review.replaceChildren()
  shelf.innerHTML=items.map(x=>{
   const detail=x.pending?'本机读取中…':x.error?'请检查':x.text?(x.photo?'OCR · ':'')+x.text.length+' 字'+(x.cut?' · 已截取':'')+(x.masked?' · 已遮盖':''):'未识别文字'
   return '<div class="chip81"><button data-a="a-review" data-id="'+x.id+'" title="检查 '+esc(x.name)+'">'+
    (x.thumb?'<canvas id="thumb81-'+x.id+'" width="80" height="60"></canvas>':x.photo?photoIcon:fileIcon)+
    '<span><b>'+esc(x.name)+'</b><small>'+detail+'</small></span></button><button aria-label="移除 '+esc(x.name)+'" data-a="a-remove" data-id="'+x.id+'">×</button></div>'
  }).join('')
  for(const x of items)if(x.thumb)$('thumb81-'+x.id).getContext('2d').drawImage(x.thumb,0,0,80,60)
  if(items.length)shelf.insertAdjacentHTML('beforeend','<span class="hint81">附件解读 · 发送前核对</span>')
 }
 function inspect(id){
  const x=files().find(i=>i.id===id)
  if(!x)return
  delete review.dataset.model;delete review.dataset.ask
  if(x.pending)return notify('正在本机提取，请稍候。')
  review.hidden=false
  review.innerHTML='<div class="line81"><b>'+esc(x.name)+'</b>'+btn('a-done','完成','mini')+'</div>'+
    (x.thumb?'<canvas id="picture81"></canvas>':'')+
    '<small>'+esc(x.error||(x.photo?x.size+' · '+(x.text?'请核对识别文字，尤其是中文和数字':'未读到文字，请补充或用 DS Flash / GPT 分析图片'):'本机提取'))+
    (x.cut?' · 仅保留前 12000 字':'')+(x.masked?' · 已遮盖 '+x.masked+' 处疑似联系方式或密钥':'')+'</small>'+
    '<textarea id="edit81" rows="4" maxlength="12000" aria-label="待解读文字" placeholder="可粘贴或修改文字"></textarea>'
  const ed=$('edit81');ed.value=x.text
  ed.oninput=()=>{x.text=ed.value}
  if(x.png){
   const c=$('picture81')
   const img=new Image()
   img.onload=()=>{c.width=img.width;c.height=img.height;c.getContext('2d').drawImage(img,0,0)}
   img.src='data:image/png;base64,'+x.png
  }
 }
 async function send(){
  const items=files(),images=items.filter(x=>x.png)
  if(offline)return notify('演练中可以查看本地文字。退出演练后可提交给对话模型。')
  if(!state.configured)return settings()
  if(items.some(x=>x.pending))return notify('附件还在读取中。')
  const missing=items.find(x=>!x.text.trim()&&!(x.png&&canSee()))
  if(missing){inspect(missing.id);return notify('请补充文字、移除空附件，或选择支持看图的 DS Flash 或 GPT 对话模型。')}
  if(!review.hidden)render()
  review.hidden=false
  review.innerHTML='<div class="line81"><b>交给 '+esc(name(slots()[0]))+' 解读</b>'+btn('a-done','取消','mini')+'</div>'+
    '<div class="check81">'+items.map((x,i)=>btn('a-review',(i+1)+' · '+esc(x.name)+'　'+x.text.length+' 字'+(x.cut?'（已截取）':'')+(x.masked?'（已遮盖部分信息）':''),'mini outline',x.id)).join('')+'</div>'+
    (images.length&&canSee()?'<label><input type="checkbox" id="vision81"> 同时向 '+esc(name(slots()[0]))+' 发送 '+images.length+' 张图片，图片内容未遮盖</label>':images.length?'<small>只提交识别文字。需要分析图表时请选择 DS Flash 或 GPT 对话模型。</small>':'')+
    '<div class="line81"><small>仅发送本轮问题和所选材料，会保存问答。请先检查敏感信息。</small>'+btn('a-confirm','确认解读','primary mini')+'</div>'
  review.dataset.model=slots()[0]
  review.dataset.ask=$('prompt').value
 }
 async function confirmRead(){
  if(review.hidden||submitting||input80.active()||offline||list().some(busy))return
  const target=thread,items=files(),slot=slots()[0],ask=$('prompt').value
  if(slot!==review.dataset.model||ask!==review.dataset.ask)return send()
  const vision=!!(canSee()&&items.some(x=>x.png)&&$('vision81')?.checked)
  const empty=items.find(x=>!x.text.trim()&&!(vision&&x.png))
  if(empty)return notify('有附件没有可读文字，请补充文字或勾选图片分析。')
  if(!items.length||items.some(x=>x.pending))return
  submitting=true;$('send').disabled=true
  try{
   const result=await api('material81',{thread:target,text:ask.trim()||'逐份归纳材料的核心内容、证据和需要核对的地方。',chat:slot,chatEffort:pro.spec().chatEffort,
      items:items.map(x=>({text:x.text,...(vision&&x.png?{png:x.png}:{})})),vision,consent:true,offline:false})
   byThread.delete(target)
   if(target===thread){render();if($('prompt').value===ask)$('prompt').value='';topic='';focused=result.id}
   else if(drafts.get(target)===ask)drafts.delete(target)
   pro.reset();await refresh(true)
  }finally{submitting=false;$('send').disabled=list().some(busy)}
 }
 function act(a,id){
  if(a==='add')return menu()
  if(a==='photo'||a==='file'){pro.dismiss();return $(a==='file'?'files81':'photos81').click()}
  if(a==='remove'){byThread.set(thread,files().filter(x=>x.id!==id));return render()}
  if(a==='review')return inspect(id)
  if(a==='done')return render()
  if(a==='confirm')return confirmRead()
 }
 for(const id of ['files81','photos81'])$(id).addEventListener('change',e=>{add([...e.target.files]);e.target.value=''})
 $('box').addEventListener('dragover',e=>{if(e.dataTransfer?.types.includes('Files'))e.preventDefault()})
 $('box').addEventListener('drop',e=>{if(e.dataTransfer?.files.length){e.preventDefault();add([...e.dataTransfer.files])}})
 $('box').addEventListener('paste',e=>{if(!e.defaultPrevented&&e.clipboardData?.files.length){e.preventDefault();add([...e.clipboardData.files])}})
 $('chat').addEventListener('change',render)
 window.addEventListener('pagehide',()=>byThread.clear())
 return {act,send,render,has:()=>files().length>0,add,loaded:()=>reading}
})()
