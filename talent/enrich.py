"""User-scoped background contact lookup. Durable partial results, no sending."""
from concurrent.futures import ThreadPoolExecutor
import threading,json,re
from .contracts import Problem
from .sources import paper_page,paper_pdf
from . import pipeline,papers,field80
from .discovery import lookup,norm,strongest

def printed(work,n):
    return [dict(email=email,url=url,channel='论文机构署名',strong=False,score=5,
        part='论文署名',title=work['title'],excerpt=work['authors'][n]+' · '+email,
        why='题录在该署名的机构栏列出，地址仅匹配此署名，请核验原文')
        for email,url in work.get('printed',{}).get(str(n),[])]

def signature(work,n):
    if work.get('github'):return ('github',work['github'].lower())
    oid=work.get('orcids',{}).get(str(n))
    if oid:return ('orcid',oid)
    aid=work.get('authorIds',{}).get(str(n))
    org=work.get('affiliations',{}).get(str(n),'')
    return ('id',aid) if aid else ('name',norm(work['authors'][n]),norm(org))

def targets(j,notes,leads,refs,limit,deep=False,exclude=()):
    valid={}
    for i,work in enumerate(j['results']):
        for n,a in enumerate(work['authors']):
            valid[f'{i}.{n}']=(work,n,i)
    if refs is not None:
        if not isinstance(refs,list) or not refs or len(refs)>450 or any(not isinstance(x,str) or x not in valid for x in refs):
            raise Problem('请重新选择本任务的作者。')
        order=list(dict.fromkeys(refs))
    else:
        # Round robin across selected papers, not every author of the first paper.
        order=sorted(valid,key=lambda ref:(valid[ref][1],valid[ref][2]))
    unified=j.get('source')=='all' and refs is None
    if unified:
        previous={signature(valid[k][0],valid[k][1]) for k,v in leads.items() if k in valid and v.get('deep')}
        order.sort(key=lambda ref:(signature(valid[ref][0],valid[ref][1]) in previous,
            bool(leads.get(ref,{}).get('deep')),
            not (valid[ref][0].get('public80') or valid[ref][0].get('printed',{}).get(str(valid[ref][1]))),
            valid[ref][1],-valid[ref][0].get('score92',0)))
    chosen=[]
    names=set()
    for ref in order:
        work,n,i=valid[ref]
        if refs is None and 'target80' in work and n!=work['target80']:continue
        if not deep and notes.get(ref,{}).get('email'):
            continue
        if refs is None:
            old=leads.get(ref,{})
            retry=deep and (not old.get('deep') or bool(old.get('remaining')))
            if not work.get('reason') or (not retry and old.get('status') in ('none','match','review','skipped')):
                continue
            name=(work.get('url') or i,n,norm(work['authors'][n]),work.get('affiliations',{}).get(str(n)))
            if unified:
                who=signature(work,n)
                if who in exclude:continue
                if who[0]=='id' or who[-1]:name=who
            if name in names:
                continue
            names.add(name)
        chosen.append(ref)
        if len(chosen)>=limit:
            break
    return chosen

class Enrichment:
    def __init__(self,store):
        self.db=store
        self.lock=threading.RLock()
        self.pool=ThreadPoolExecutor(max_workers=2,thread_name_prefix='public-mail')
        self.generation=0
        self.active={}

    def stop(self,id=None):
        with self.lock:
            if id is None:
                self.generation+=1
            for job,event in self.active.items():
                if id is None or id==job:
                    event.set()

    def start(self,id,key,limit=8,refs=None,generation=None,deep=None):
        with self.lock:
            if generation is not None and generation!=self.generation:
                return
            if not key:
                raise Problem('请先配置模型与检索工具。')
            if type(limit)!=int or limit not in (4,8,16,32,64):
                raise Problem('批量大小应为 4、8、16、32 或 64。')
            if id in self.active or len(self.active)>=5:
                raise Problem('邮箱查询正在执行或已排满。')
            j=self.db.get(id)
            if j['offline'] or j['state'] in ('queued','running') or j['source'] not in ('crossref','arxiv','fusion','alex','web','all'):
                raise Problem('请用已完成的在线论文结果。')
            _,leads=self.db.research(id)
            if deep is None:deep=j.get('deep',False)
            exclude=set()
            known=set()
            fresh=j.get('scope80',{}).get('fresh')
            if refs is None and j['source']=='all' and (fresh or re.search(r'别重复|不重复|去重|不要重复|再来|换一批|不重样',j['text'])):
                with self.db.lock:
                    for email,raw in self.db.db.execute('SELECT email,content FROM contacts4 WHERE job<>?',(id,)):
                        c=json.loads(raw)
                        if c.get('trial'):continue
                        known.add(email.casefold())
                        if c.get('github'):exclude.add(('github',c['github'].lower()))
                        if c.get('orcid'):exclude.add(('orcid',c['orcid']))
                        if c.get('aid'):exclude.add(('id',c['aid']))
                        if c.get('org') and c.get('name'):exclude.add(('name',norm(c['name']),norm(c['org'])))
            batch=targets(j,self.db.notes(id),leads,refs,limit,deep,exclude)
            if fresh and exclude and refs is None:
                old=[ref for ref in targets(j,self.db.notes(id),leads,None,450,deep) if ref not in batch]
                old=old[:max(0,min(4,limit-len(batch)))]
                # Capture already-fetched alternate public addresses before stopping at goal.
                direct=[ref for ref in old if j['results'][int(ref.split('.')[0])].get('public80')]
                batch=direct+batch+[ref for ref in old if ref not in direct]
            if j.get('incremental') and refs is None:
                from .pipeline import read
                import time
                with self.db.lock:
                    previous=read(self.db.db,'seen7',{})
                def fresh(ref):
                    i,n=map(int,ref.split('.'))
                    w=j['results'][i]
                    return time.time()-previous.get(w['url']+'#'+str(n)+norm(w['authors'][n]),0)>7*86400
                batch=[r for r in targets(j,self.db.notes(id),leads,None,450,deep,exclude) if fresh(r)][:limit]
                if not batch:
                    self.db.save_research(id,dict(state='done',done=0,total=0,calls=0,message='暂无新增署名'))
                    return dict(count=0)
            if not batch:
                raise Problem('暂无待查的相关署名。可开启深搜重查普通检索未命中的署名，或从论文详情单独补查。')
            event=threading.Event()
            progress=dict(state='running',deep=deep,refs=batch,total=len(batch),done=0,calls=0,message='正在检索公开学术和职业页面')
            if j['source']=='all' and refs is None and (generation is not None or j.get('scope80',{}).get('goal')) and j.get('strategy')!='boolean':
                from .directions74 import requested
                progress['goal']=j.get('scope80',{}).get('goal',requested(j['text']))
            if refs is None and j['source']=='all':
                progress['priorRefs91']=len(leads)
            self.db.save_research(id,progress)
            self.active[id]=event
            self.pool.submit(self.run,j,key,event,progress,leads,known,exclude,refs is None,generation is not None)
            return dict(count=len(batch))

    def run(self,j,key,event,progress,leads,known=(),exclude=(),automatic=False,stop_at_goal=False):
        unified=j['source']=='all'
        scanned=set()
        id=j['id']
        cache={}
        pdfs={}
        older={}
        progress.update(fallback=True,pdfLimit=16)
        if isinstance(key,dict):
            key=dict(key,remaining=j.get('budget',64),cache={})
            if unified:key['disabled']=dict(key.get('disabled',{}))
        try:
            with self.db.lock:
                pdf_mode=progress['deep'] and pipeline.read(self.db.db,'grobid6',False)
            progress['pdfMode']='enabled' if pdf_mode else 'disabled' if progress['deep'] else 'shallow'
            for ref in progress['refs']:
                if event.is_set():
                    break
                if not progress['deep'] and self.db.notes(id).get(ref,{}).get('email'):
                    progress['done']+=1
                    continue
                i,n=map(int,ref.split('.'))
                work=j['results'][i]
                if isinstance(key,dict):
                    if unified:
                        key['allowance']=min(4,max(1,key['remaining']//max(1,progress['total']-progress['done'])))
                    key['skip']=set(leads.get(ref,{}).get('completed',[])) if progress['deep'] else set()
                parsed,url=paper_pdf(work,pdfs,event,progress) if pdf_mode else (None,'')
                page=paper_page(work,cache,event) if progress['deep'] and not (unified and parsed) else None
                extra=papers.deep_hits(work,n,page,parsed,url) if progress['deep'] else []
                extra+=printed(work,n)
                # A paper already in memory may disclose several distinct authors' contacts.
                # This pass spends no extra remote lookups and never widens manual selection.
                if automatic and unified and 'target80' not in work and i not in scanned and (parsed or page or work.get('printed')):
                    scanned.add(i)
                    for m in range(len(work['authors'])):
                        if event.is_set():break
                        if m==n or signature(work,m) in exclude:continue
                        other=f'{i}.{m}'
                        hits=[h for h in papers.deep_hits(work,m,page,parsed,url)+printed(work,m) if h['email'].casefold() not in known]
                        if not hits:continue
                        entry=leads.setdefault(other,dict(deep=False,calls=0))
                        joined=strongest(hits+entry.get('hits',[]))
                        entry.update(hits=list(joined.values())[:8],status='review')
                        progress['coauthorHits']=progress.get('coauthorHits',0)+len(hits)
                if event.is_set():break
                prior=leads.get(ref,{})
                extension=prior.get('status')=='none' and not prior.get('deep')
                direct=field80.public_hit(work)
                if direct or work.get('direct80'):
                    result=dict(hits=direct,status='match' if direct else 'none',calls=0)
                else:
                    result=lookup(key,work,n,event,True,page,extension) if progress['deep'] else lookup(key,work,n,event)
                if isinstance(key,dict) and progress['deep'] and work.get('authorIds',{}).get(str(n)) and (
                        not unified or not extra and not result.get('hits') and len(older)<6):
                    from .network7 import Alex
                    aid=work['authorIds'][str(n)]
                    if aid not in older:
                        try:older[aid]=Alex(key.get('alex','')).search('',{'aid':aid})
                        except Problem as e:
                            older[aid]=[]
                            progress['archiveError']=str(e)
                    for past in older[aid]:
                        if norm(past['title'])==norm(work['title']) or event.is_set():continue
                        for pos,v in past['authorIds'].items():
                            if v!=aid or norm(past['authors'][int(pos)])!=norm(work['authors'][n]):continue
                            pg=paper_page(past,cache,event)
                            doc,link=paper_pdf(past,pdfs,event,progress) if pdf_mode else (None,'')
                            for h in papers.deep_hits(past,int(pos),pg,doc,link):
                                h.update(why='其他作品 '+past['date']+' · '+h['why'],strong=False)
                                extra.append(h)
                if extra:
                    progress['paperHits']=progress.get('paperHits',0)+len(extra)
                    unique=strongest(extra+result.get('hits',[]))
                    result.update(hits=list(unique.values())[:8],status='review')
                if known and result.get('hits'):
                    result['hits']=[h for h in result['hits'] if h['email'].casefold() not in known]
                    if not result['hits']:result['status']='none'
                if leads.get(ref,{}).get('pointers'):
                    result['pointers']=list(dict(result.get('pointers',[])+leads[ref]['pointers']).items())[:16]
                result['deep']=progress['deep']
                progress['paperRequests']=len(cache)
                if isinstance(key,dict):progress['profilesRead']=key.get('profilesRead',0)
                if leads.get(ref,{}).get('hits') and result.get('hits'):
                    merged=strongest(leads[ref]['hits']+result['hits'])
                    result['hits']=list(merged.values())[:8]
                    if len(merged)>1:result['status']='review'
                progress['calls']+=result['calls']
                if event.is_set():
                    break
                progress['done']+=1
                if not result.get('hits') and leads.get(ref,{}).get('hits'):
                    result.update(hits=leads[ref]['hits'],status='review')
                if result.get('hits') or not leads.get(ref,{}).get('hits'):
                    leads[ref]=result
                # A shared address or same correspondence address never
                # automatically qualifies for two different signatures.
                owners={}
                for ident,row in leads.items():
                    a,b=map(int,ident.split('.'))
                    for h in row.get('hits',[]):
                        owners.setdefault(h['email'].lower(),set()).add(norm(j['results'][a]['authors'][b]))
                for row in leads.values():
                    if any(len(owners[h['email'].lower()])>1 for h in row.get('hits',[])):
                        row['status']='review'
                self.db.save_research(id,progress,leads.items())
                if j.get('incremental') and not result.get('error') and not result.get('remaining'):
                    from .pipeline import read,write
                    import time
                    with self.db.lock,self.db.db:
                        seen=read(self.db.db,'seen7',{})
                        seen[work['url']+'#'+str(n)+norm(work['authors'][n])]=time.time()
                        write(self.db.db,'seen7',dict(list(seen.items())[-5000:]))
                if progress.get('goal') and any(r.get('hits') for r in leads.values()):
                    from .directory import directory
                    with self.db.lock:
                        records=directory(self.db.db,job=id)
                        existing={r['person'] for r in directory(self.db.db) if r['firstSeen']<j['created']} if j.get('scope80',{}).get('fresh') else set()
                    ready={r['person'] for r in records if r['state']=='new' and not r['conflict'] and not r['stopPerson'] and r['person'] not in existing
                           and (r['verified'] or r['strong'])}
                    progress['ready']=len(ready)
                    if stop_at_goal and len(ready)>=progress['goal']:
                        progress.update(state='done',message='已达到目标人数，请逐一核对出处')
                        break
                if isinstance(key,dict):
                    if result.get('error'):progress['warning']=result['error']
                    if unified and progress['done']<progress['total']:continue
                    if not key['remaining'] and key['tools'] and (progress['done']<progress['total'] or result.get('remaining') and (progress['deep'] or not result.get('hits'))):
                        progress.update(state='paused',message='已到补查请求上限，点击继续补查可增加一轮预算')
                        break
                elif result.get('error'):
                    progress.update(state='error',message='搜索中断 · '+result['error']+' 已保留现有结果。')
                    break
            if progress['state']=='running':
                if event.is_set():
                    progress.update(state='stopped',message='已停止，保留已完成结果')
                else:
                    progress.update(state='error' if progress.get('warning') and not any(r.get('hits') for k,r in leads.items() if k in progress['refs']) else 'done',message=progress.get('warning') or progress.get('archiveError') or '本批完成')
            if progress.get('goal') and progress.get('ready',0)<progress['goal'] and progress['state']=='done':
                progress['message']+=' · 未达到目标，可继续补查'
        except Exception:
            progress.update(state='error',message='检索异常，已停止。请检查后重试。')
        finally:
            with self.lock:
                self.active.pop(id,None)
                self.db.save_research(id,progress)

    def close(self):
        self.stop()
        self.pool.shutdown(wait=True)
