'use strict'
const input80=(()=>{
 let active=null,clip=null,lang='zh'
 const overflow=$('overflow81')
 overflow.oninput=()=>{if(!overflow.value)overflow.hidden=true}
 const mic=$('mic80'),normal=mic.innerHTML
 const square='<svg viewBox="0 0 24 24" fill="currentColor"><rect x="5" y="5" width="14" height="14" rx="2.5"/></svg>'
 const current=s=>active===s&&s.owner===thread
 function sync(){
  if(active)return
  mic.title=state.v7?.voice81?'开始本地听写 · Whisper':'开始听写 · 浏览器可能联网识别'
  mic.setAttribute('aria-label',mic.title)
 }
 function paint(mode){
  $('compose81').dataset.voice=mode
  $('plus81').hidden=!!mode
  $('discard81').hidden=$('sound81').hidden=!mode
  mic.innerHTML=!mode?normal:mode==='listen'?square:'<span class="spin81"></span>'
  mic.setAttribute('aria-pressed',String(!!mode))
  const tip=({wait:'正在打开麦克风',listen:'停止听写',decode:'转写中'})[mode]
  $('status81').textContent=tip||''
  if(tip){mic.title=tip;mic.setAttribute('aria-label',tip)}else sync()
  $('send').setAttribute('aria-disabled',String(!!mode))
 }
 function release(s){
  clearTimeout(s.timer)
  if(s.frame)window.cancelAnimationFrame(s.frame)
  if(s.node){s.node.onaudioprocess=null;s.node.disconnect()}
  s.stream?.getTracks().forEach(t=>t.stop())
  s.ctx?.close().catch(()=>{})
  s.ctx=s.stream=s.node=null
 }
 function clear(){
  const s=active
  if(!s)return
  active=null;release(s);clearTimeout(s.guard)
  try{s.rec?.abort()}catch{}
  s.chunks=[];paint('')
 }
 function fail(s,text){if(current(s)){clear();notify(text)}}
 function finish(s,t){
  if(!current(s))return
  clear()
  t=t.trim()
  if(!t)return notify('未听清语音，请重试。')
  const p=$('prompt'),from=p.value===s.value?s.a:p.value.length,to=p.value===s.value?s.b:from
  if(p.value.length+t.length-(to-from)>3000){
   $('overflow81').hidden=false;$('overflow81').value=t
   return notify('听写超过输入上限。请复制需要的片段。')
  }
  p.value=p.value.slice(0,from)+t+p.value.slice(to)
  p.focus();p.setSelectionRange?.(from+t.length,from+t.length)
 }
 function wave(s){
  const c=$('wave81'),g=c.getContext?.('2d')
  if(!g||!window.requestAnimationFrame)return
  const hist=[],data=new Float32Array(1024)
  let last=-100
  function draw(now){
   if(!current(s)||s.stopping)return
   if(now-last>40){
    last=now
    if(s.analyser)s.analyser.getFloatTimeDomainData(data)
    hist.push(Math.min(1,5*Math.sqrt(data.reduce((v,x)=>v+x*x,0)/data.length)))
    if(hist.length>400)hist.shift()
    c.width=Math.max(60,c.clientWidth*2);g.fillStyle=getComputedStyle(c).color
    for(let x=c.width-5,i=hist.length-1;x>=0;x-=8,i--){
     const v=hist[i]||0,h=4+v*48
     g.globalAlpha=.24+.76*Math.min(1,v*5)
     g.beginPath();g.roundRect(x,30-h/2,4,h,2);g.fill()
    }
   }
   s.frame=window.requestAnimationFrame(draw)
  }
  draw(0)
 }
 function pack(blocks,rate){
  const total=blocks.reduce((n,x)=>n+x.length,0),pcm=new Float32Array(total)
  let off=0
  for(const samples of blocks){pcm.set(samples,off);off+=samples.length}
  const step=rate/16000,n=Math.min(1920000,Math.floor(total/step)),bytes=new Uint8Array(44+2*n),v=new DataView(bytes.buffer)
  const tag=(i,t)=>{for(let k=0;k<t.length;k++)bytes[i+k]=t.charCodeAt(k)}
  tag(0,'RIFF');tag(8,'WAVEfmt ');tag(36,'data')
  for(const [i,x] of [[4,36+2*n],[16,16],[24,16000],[28,32000],[40,2*n]])v.setUint32(i,x,true)
  for(const [i,x] of [[20,1],[22,1],[32,2],[34,16]])v.setUint16(i,x,true)
  for(let i=0;i<n;i++){
   const a=Math.floor(i*step),b=Math.max(a+1,Math.floor((i+1)*step))
   let sum=0
   for(let j=a;j<b;j++)sum+=pcm[j]
   v.setInt16(44+2*i,32767*Math.max(-1,Math.min(1,sum/(b-a))),true)
  }
  let raw=''
  for(let i=0;i<bytes.length;i+=16384)raw+=String.fromCharCode(...bytes.subarray(i,i+16384))
  return btoa(raw)
 }
 async function stop(){
  const s=active
  if(!s||s.stopping||!s.started)return
  s.stopping=true;paint('decode');release(s)
  try{
   if(s.rec){
    s.guard=setTimeout(()=>finish(s,s.words),12000)
    s.rec.stop();return
   }
   if(s.samples<s.rate*.2)return fail(s,'录音太短，请重试。')
   const audio=pack(s.chunks,s.rate)
   s.chunks=[]
   const result=await api('transcribe81',{audio,lang})
   finish(s,result.text)
  }catch(e){fail(s,e.message||'转写失败，请重试。')}
 }
 function listen(s){
  if(!current(s)||s.started)return
  s.started=true;paint('listen')
  s.timer=setTimeout(stop,120000)
 }
 async function start(){
  pro.dismiss()
  const p=$('prompt'),local=state.v7?.voice81
  const s=active={owner:thread,value:p.value,a:p.selectionStart??p.value.length,b:p.selectionEnd??p.value.length,
    chunks:[],samples:0,words:''}
  const canvas=$('wave81')
  canvas.getContext?.('2d')?.clearRect(0,0,canvas.width,canvas.height)
  paint('wait')
  try{
   const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition
   if(!local&&!Recognition)return fail(s,'浏览器不支持听写。请使用系统听写。')
   const Audio=window.AudioContext||window.webkitAudioContext
   if(Audio&&window.navigator?.mediaDevices?.getUserMedia){
    const ctx=s.ctx=new Audio()
    const resume=ctx.resume().catch(()=>{})
    const stream=await window.navigator.mediaDevices.getUserMedia({audio:{channelCount:1,noiseSuppression:true},video:false})
    if(!current(s)){stream.getTracks().forEach(t=>t.stop());return}
    s.stream=stream;await resume
    if(!current(s))return
    const src=ctx.createMediaStreamSource(stream)
    s.analyser=ctx.createAnalyser();s.analyser.fftSize=1024;src.connect(s.analyser)
    stream.getAudioTracks()[0].onended=()=>{if(current(s)&&!s.stopping)fail(s,'麦克风已断开。')}
    if(local){
     s.rate=ctx.sampleRate
     s.node=ctx.createScriptProcessor(4096,1,1)
     s.node.onaudioprocess=e=>{
      if(!current(s)||s.stopping)return
      const samples=e.inputBuffer.getChannelData(0).slice()
      s.chunks.push(samples);s.samples+=samples.length
      if(s.samples>=120*s.rate)stop()
     }
     src.connect(s.node);s.node.connect(ctx.destination)
    }
   }else if(local)return fail(s,'本地录音不可用，请检查当前浏览器和麦克风。')
   wave(s)
   if(local)return listen(s)
   const r=s.rec=new Recognition()
   r.lang=lang==='en'?'en-US':'zh-CN';r.continuous=true;r.interimResults=true
   r.onresult=e=>{
    if(!current(s))return
    const words=[]
    for(let i=0;i<e.results.length;i++)words.push(e.results[i][0].transcript)
    s.words=words.join(lang==='en'?' ':'')
   }
   r.onerror=e=>fail(s,({network:'联网听写失败，请使用系统听写。','not-allowed':'请允许麦克风权限','no-speech':'没有检测到语音。'})[e.error]||'听写中断，请重试。')
   r.onend=()=>finish(s,s.words)
   r.start();listen(s)
  }catch(e){fail(s,e.name==='NotAllowedError'?'请在浏览器中允许麦克风权限。':'无法启动听写，请检查麦克风或使用系统听写。')}
 }


 function preview(text){
   let data
   try{data=JSON.parse(text.slice(5))}catch{return notify('摘录格式有误，请从浏览器助手重新复制。')}
   if(!data||!data.name||typeof data.url!=='string'||!data.url.startsWith('https://'))return notify('未识别公开档案。')
   clip={...data,thread}
   const field=(k,t)=>'<label>'+t+'<input id="clip80'+k+'" value="'+esc(data[k]||'')+'"></label>'
   modal('核对档案摘录',field('name','姓名')+field('org','单位')+field('email','公开职业邮箱 · 可留空')+
   '<p class="pre">'+esc(data.url)+'</p><p>'+esc(Array.isArray(data.metrics)?data.metrics.join(' · '):'')+'</p><p class="muted">仅存入当前本机账号。请核对姓名、页面归属和公开用途。</p>'+btn('i-save','确认收录','primary'))
 }
 $('prompt').addEventListener('paste',e=>{
   const text=e.clipboardData?.getData('text/plain')?.trim()||''
   if(!text.startsWith('TS80:'))return
   e.preventDefault()
   if(offline)return notify('请先退出演练模式。')
   preview(text)
 })
 async function act(a){
  if(a==='mic')return active?stop():start()
  if(a==='stop')return stop()
  if(a==='cancel')return clear()
  if(a==='zh'||a==='en'){if(!active){lang=a;pro.dismiss();notify('听写语种已切换为'+(lang==='zh'?'中文':'英语'))}return}
  if(a==='help')return modal('浏览器助手','<p>打开 Chrome 扩展程序管理页，开启开发者模式，点击「加载已解压的扩展程序」，选择本版本中的 browser-helper 文件夹。</p><p>在公开学者或工程师档案页点扩展图标，预览并复制档案卡，再粘贴到会话输入框。仅在你点击后读取当前页，不登录、不自动发消息。</p>')
   if(a==='save'&&clip&&thread===clip.thread){
    const d={thread,url:clip.url,metrics:clip.metrics||[],confirm:true}
    for(const k of ['name','org','email'])d[k]=$('clip80'+k).value.trim()
    const out=await api('v7-clip',d)
    clip=null;$('modal').close();topic='';focused=out.id;await refresh(true)
   }
 }
 window.addEventListener('pagehide',clear)
 return {act,clear,sync,pack,language:()=>lang,active:()=>!!active}
})()
