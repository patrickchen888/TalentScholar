'use strict'
function extract(){
 const h=location.hostname
 function pick(q,n=160){return (document.querySelector(q)?.innerText||'').trim().replace(/\s+/g,' ').slice(0,n)}
 let name='',org='',url=location.origin+location.pathname,metrics=[],email=''
 if(h==='github.com'&&/^\/[\w-]+\/?$/.test(location.pathname)){
  name=pick('[itemprop=name]')||pick('[itemprop=additionalName]')
  org=pick('[itemprop=worksFor]')
  email=pick('[itemprop=email]')
 }else if(/^scholar\.google\.(?:com|com\.hk|co\.uk|de|fr|ca|com\.tw|com\.sg)$/.test(h)){
  name=pick('#gsc_prf_in')
  org=pick('#gsc_prf_inw + .gsc_prf_il')||pick('#gsc_prf .gsc_prf_il')
  const user=new URL(location.href).searchParams.get('user')
  if(!user||!/^[\w-]+$/.test(user))return null
  url=location.origin+'/citations?user='+user
  metrics=Array.from(document.querySelectorAll('#gsc_rsb_st tbody tr')).slice(0,3).map(row=>Array.from(row.cells).slice(0,2).map(x=>x.innerText).join(' ')).filter(x=>x.length<48)
 }else if(/\.(?:edu|edu\.cn|edu\.hk|ac\.uk|github\.io)$/.test(h)||h==='dl.acm.org'&&location.pathname.startsWith('/profile/')){
  name=pick('h1',80)
 }
 if(!name||location.protocol!=='https:'||location.port||name.includes('@')||org.includes('@'))return null
 return {name,org,url,metrics,email:email.includes('@')?email:''}
}
const statusBox=document.getElementById('status'),copy=document.getElementById('copy')
async function run(){
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true})
 const [{result:r}]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:extract})
 if(!r)throw Error()
 statusBox.textContent=[r.name,r.org,r.email,...r.metrics,r.url].filter(Boolean).join(' · ')
 copy.disabled=false
 copy.onclick=async()=>{
  try{await navigator.clipboard.writeText('TS80:'+JSON.stringify(r));copy.textContent='已复制 · 返回会话粘贴'}
  catch{copy.textContent='复制失败，请允许剪贴板访问'}
 }
}
run().catch(()=>statusBox.textContent='请在公开的 Google Scholar、GitHub 个人页、ACM 作者页或高校学者主页使用。')
