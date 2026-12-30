"""Federated public retrieval. A model cannot supply a URL, mailbox or author record."""
import re
from concurrent.futures import ThreadPoolExecutor,as_completed
from . import field80
from itertools import zip_longest
from urllib.parse import urlsplit
from .contracts import Problem
from .boolean73 import Expression,contains
from .providers import clean,dates
from .discovery import norm,public_query_part,normalize_text,MAIL
from .papers import addresses,associate
from .directions74 import expand

# Display assumptions in the result, including uncertain short forms.
ORG=[
 (r'(?<![A-Za-z])open\s*ai(?![A-Za-z])','OpenAI','openai.com'),
 (r'(?<![A-Za-z])anthropic(?![A-Za-z])','Anthropic','anthropic.com'),
 (r'英灵殿(?:科技)?|Valhalla Technology','Valhalla Technology','valhalla.science'),
 (r'(?:Google\s*)?DeepMind','Google DeepMind','deepmind.google'),
 (r'DeepSeek|深度求索','DeepSeek','deepseek.com'),
 (r'NVIDIA|英伟达','NVIDIA','nvidia.com')]
LATEST=re.compile(r'最新|近期|最近|latest|newest|recent',re.I)
PAPERS=re.compile(r'论文|作者|paper|publication|研究成果|文献',re.I)

def organisations(text,task):
    if not PAPERS.search(text) or not re.search(r'最新|公司|发表|发布|机构|各|最新|出品|最近|论文作者|published|latest|papers? by',text,re.I):
        return []
    result=[(name,site) for pat,name,site in ORG if re.search(pat,text,re.I)]
    if isinstance(task.get('organizations'),list):
        for org in task['organizations']:
            if isinstance(org,str) and re.fullmatch(r'[\w. -]{2,55}',org) and org.casefold() in text.casefold():
                if not any(re.search(pat,org,re.I) for pat,_,_ in ORG) and public_query_part(org,55)==org:
                    result.append((org,''))
    return list(dict.fromkeys(result))[:4]

def balance(groups):
    for chunk in zip_longest(*groups):
        for item in chunk:
            if item is not None:yield item

def prepare(row):
    # Strip contact strings before ranking, logging, and any outgoing follow-up query.
    aff={}
    evidence=dict(row.get('printed',{}))
    for pos,org in row.get('affiliations',{}).items():
        value=normalize_text(org or '')
        aff[pos]=MAIL.sub('',value).replace('@',' ').strip(' ,;/')
        if '@' not in value:continue
        matches=associate(row['authors'],addresses(value))
        entries=[(addr,row['url']) for i,addr in matches if str(i)==pos]
        if entries:evidence[pos]=entries[:8]
    return dict(row,affiliations=aff,printed=evidence)

def merge(a,b):
    # Keep the richer author list. Never copy positions between different author orders.
    def weight(x):
        return (bool(x.get('authors')),not x.get('web'),sum(bool(v) for v in x.get('affiliations',{}).values()),
                len(x.get('authorIds',{})),len(x['authors']))
    best,other=sorted([a,b],key=weight,reverse=True)
    out=dict(best)
    pdfs=[]
    for work in (best,other):
        pdfs.extend(work.get('pdfs',[]))
        if work['url'].startswith('https://arxiv.org/abs/'):
            out['arxiv']=work['url']
            pdfs.append(re.sub(r'v\d+$','',work['url'].replace('/abs/','/pdf/')))
        elif work.get('arxiv'):out['arxiv']=work['arxiv']
    if pdfs:out['pdfs']=list(dict.fromkeys(pdfs))
    for field in ('affiliations','authorIds','orcids'):
        vals=dict(out.get(field,{}))
        names=[norm(n) for n in other['authors']]
        for i,n in enumerate(best['authors']):
            if names.count(norm(n))!=1:continue
            v=other.get(field,{}).get(str(names.index(norm(n))))
            if v and not vals.get(str(i)):vals[str(i)]=v
        if vals:out[field]=vals
    printed=dict(best.get('printed',{}))
    for pos,items in other.get('printed',{}).items():
        name=norm(other['authors'][int(pos)])
        names=[norm(x) for x in best['authors']]
        if names.count(name)==1:
            k=str(names.index(name))
            printed[k]=list(dict.fromkeys(tuple(item) for item in printed.get(k,[])+items))[:8]
    out['printed']=printed
    if len(other['note'])>len(best['note']):out['note']=other['note']
    return out

def identity(work):
    # Personal homepages often have identical titles.
    return work['url'] if work.get('web') else norm(work['title']) or work['url']

def facts(row):
    return ' | '.join([row['title'],row['venue'],row['note'],*row['authors'],*row.get('affiliations',{}).values()])

def affinity(org,row):
    key=org.casefold().removeprefix('google ')
    for value in row.get('affiliations',{}).values():
        if contains(value,key) or key=='openai' and contains(value,'open ai'):return True
    return False

def score(row,queries):
    text=row['title']+' '+row['note']
    scores=[]
    for q in queries:
        terms=set(re.findall(r'[a-z0-9+#]+|[\u4e00-\u9fff]{2,}',q.lower()))-set(
            'an a of for and the recent newest latest research papers author authors paper publication'.split())
        if not terms or terms<=set('ai ml gpu model llm systems learning training computing infra infrastructure models data research'.split()):continue
        hit=sum(contains(text,w) for w in terms)
        scores.append(hit/len(terms) if hit>=min(2,len(terms)) else 0)
    return max(scores,default=0)

def retrieve(j,task,tools,step,active=lambda:True):
    text=j['text']
    boolean=Expression(text) if j['strategy']=='boolean' else None
    spec=j.get('scope80',{})
    if spec.get('login'):
        step('核对公开 GitHub 档案',query='GitHub · '+spec['login'])
        rows=tools.search('github','',dict(login=spec['login']))
        n=len(rows)
        step('公开账号核对完成',diagnostics=dict(raw=n,unique=n,filtered=n,channels=dict(github=dict(count=n,failed=0))))
        return rows,'核对指定的 GitHub 公开个人档案，未按同名合并其他身份。' if rows else '未取得可核对的公开个人档案。',True
    terms=spec.get('terms',[])
    person=spec.get('name')
    orgs=[] if boolean or person or terms else organisations(text,task)
    newest=bool(LATEST.search(text))
    if orgs:
        queries=[name for name,_ in orgs]
    elif boolean:queries=boolean.queries
    elif person:queries=[person]
    elif terms:queries=[' '.join(terms)]
    else:
        queries=[]
        for value in [task.get('query'),task.get('alternate')]:
            if isinstance(value,str):
                value=public_query_part(value,130).strip()
                if value and not any(norm(value)==norm(q) for q in queries):queries.append(value)
        queries=expand(text,queries)
        if not queries:raise Problem('没有可公开检索的关键词，请补充技术方向。')
    label=' / '.join(queries)
    step('并行检索 · '+label,query=label)
    base=dict(period=j['period'],journal=False,deep=False,unified=True,latest=newest)
    tasks=[]
    if not (orgs or person or terms or boolean) and 'github' in tools.sources:
        for repo,term in field80.projects(text):
            if repo in ('sgl-project/sglang','vllm-project/vllm'):
                if re.search(r'KV\s*cache',text,re.I):term='KV cache'
                elif re.search(r'连续批处理|batching',text,re.I):term='batching'
                elif re.search(r'调度|schedul',text,re.I):term='scheduler'
            tasks.append(('github',term,dict(base,repo=repo,page=spec.get('page',1))))
    for i,q in enumerate(queries):
        org,domain=orgs[i] if orgs else ('','')
        def add(source,query,**extra):
            if source in tools.sources:
                tasks.append((source,query,dict(base,**extra)))
        if person:
            add('alex',q,person=q)
            add('crossref',q,person=q,org=spec.get('org',''))
            if 'web' in tools.sources and getattr(tools.sources['web'],'keys',{'tools':[1]}).get('tools'):
                add('web','"'+q+'" '+spec.get('org','')+' research profile')
            continue
        page=spec.get('page',1) if not orgs else 1
        add('alex',q,affiliation=org,deep=bool(i==0 and j['deep'] and not orgs and page==1),page80=page)
        add('crossref',q,affiliation=org,offset80=(page-1)*15)
        add('epmc',q,affiliation=org)
        if re.search(r'[a-z0-9]',q,re.I):add('arxiv',q,wait=True)
        if 'web' in tools.sources and getattr(tools.sources['web'],'keys',{'tools':[1]}).get('tools'):
            if org:
                add('web',(f'site:{domain} research publications' if domain else f'"{org}" research papers'))
                add('web',f'"{org}" site:arxiv.org research')
            else:add('web',q+' research publications' if not boolean else q)
    def fetch(t):
        source,q,opts=t
        if not active():return [],source+' · 已停止'
        try:
            rows=tools.search(source,q,opts)
            return rows,source+' '+str(len(rows))
        except Problem as exc:return [],source+' · '+str(exc)[:100]
        except Exception:return [],source+' · 响应异常'
    # Serialise repeated queries to each adapter (mutable channel logs & provider quotas).
    def run(group):return [fetch(t) for t in group]
    groups=[[t for t in tasks if t[0]==k] for k in dict.fromkeys(t[0] for t in tasks)]
    with ThreadPoolExecutor(max_workers=5) as pool:
        pending={pool.submit(run,group):i for i,group in enumerate(groups)}
        batches=[[] for _ in groups]
        complete={}
        for future in as_completed(pending):
            slot=pending[future]
            batches[slot]=future.result()
            source=groups[slot][0][0]
            n=sum(len(items) for items,msg in batches[slot])
            failed=sum(' · ' in msg for _,msg in batches[slot])
            complete[source]=dict(count=n,failed=failed)
            step(source+' · '+str(n)+' 条'+(' · 部分请求失败' if failed else ''),live80=dict(complete),total80=len(groups))
    results=list(balance(batches))
    logs=[v for _,v in results]
    web=tools.sources.get('web')
    if web:
        notes=getattr(web,'notes',[])
        logs.extend(notes)
    channels={}
    for hits,msg in results:
        name=msg.split()[0]
        data=channels.setdefault(name,dict(count=0,failed=0))
        data['count']+=len(hits)
        if ' · ' in msg:data['failed']+=1
    if web and 'web' in channels:
        channels['web']['failed']+=sum(1 for msg in notes if not msg.endswith(' 条'))
    github=tools.sources.get('github')
    if github and 'github' in channels and getattr(github,'notes',[]):
        logs.append('GitHub 档案 · '+github.notes[0])
        channels['github']['failed']+=len(github.notes)
    step('渠道 · '+' / '.join(logs)[:1000])
    start,end=dates(j['period'])
    dedup={}
    raw=0
    for w in balance([hits for hits,_ in results]):
        raw+=1
        if not w.get('title'):continue
        date=w.get('date','')[:10]
        if re.fullmatch(r'\d{4}-\d\d-\d\d',date) and (date>end.isoformat() or start and date<start.isoformat()):continue
        if start and (terms or spec.get('goal') or boolean):
            from datetime import date as calendar_date
            try:calendar_date.fromisoformat(date)
            except (ValueError,TypeError):continue
        w=prepare(w)
        k=identity(w)
        dedup[k]=merge(dedup[k],w) if k in dedup else w
    records=list(dedup.values())
    reasons=[]
    groups80=[]
    if person:
        records=field80.author_filter(records,spec)
        reasons.append('目标署名 '+person+' · '+str(len(records))+' 条'+('，须与指定机构同一署名' if spec.get('org') else '，同名者单独核对'))
    if terms:
        def matches(w,term):
            scope=re.split(r'(?i)\breferences\b|参考文献',w['title']+' '+w['note'])[0]
            return contains(scope,term)
        records=[w for w in records if not w.get('web') and w.get('authors')]
        reasons.append('同篇题名或摘要 · '+' / '.join(t+' '+str(sum(matches(w,t) for w in records)) for t in terms))
        records=[w for w in records if all(matches(w,t) for t in terms)]
        reasons.append('全部同时命中 '+str(len(records))+' 条，未放宽限制')
    if boolean:records=[w for w in records if boolean.matches(facts(w))]
    for w in records:w['localScore']=score(w,queries)
    records.sort(key=lambda w:(bool(w.get('project')),bool(w['authors']),w['localScore'],w.get('date','') if newest else ''),reverse=True)
    detail=[f'原始 {raw} 条，去重及日期过滤后 {len(dedup)} 条']
    detail.extend(reasons)
    if boolean:detail.append(f'布尔式匹配 {len(records)} 条')
    if orgs:
        groups=[]
        official=[]
        for org,domain in orgs:
            if domain:
                for w in records:
                    if not w.get('web') or (urlsplit(w['url']).hostname or '').removeprefix('www.')!=domain:continue
                    if any(k['url']==w['url'] for k in official):continue
                    official.append(dict(org=org,url=w['url'],title=w['title'][:100]))
                    if sum(k['org']==org for k in official)>=2:break
            hits=[w for w in records if not w.get('web') and w['authors'] and affinity(org,w)]
            if newest:hits.sort(key=lambda w:w['date'],reverse=True)
            if newest and re.search(r'(?:各|最新的?|最近的?)\s*[一1]\s*篇',text):
                hits=[w for w in hits if w.get('date')][:1]
            detail.append(org+('（英灵殿科技，待确认）' if '英灵殿' in text and org=='Valhalla Technology' else '')+
                          (' · 本轮最新 '+hits[0]['date'] if newest and hits and hits[0]['date'] else ' · 署名单位匹配 '+str(len(hits))+' 篇'))
            groups80.append(dict(org=org,count=len(hits),url=hits[0]['url'] if hits else ''))
            groups.append(hits)
        if official:step('另有官网线索，尚未作为论文认定',official=official)
        records=list({identity(w):w for w in balance(groups)}.values())
    if len(records)>100:detail.append('保留前 100 条')
    if not records:
        if any(x['failed'] for x in channels.values()):detail.append('部分渠道失败，覆盖不完整。可检查权限后重试。')
        if not raw:detail.append('本轮未取得来源。')
        elif terms:detail.append('可仅放宽时间重试。未索引的正文无法据此排除。')
        elif person:detail.append('未取得相符署名，建议补充英文单位或项目。')
        elif orgs:detail.append('未取得带目标机构署名的论文。请补充官网、英文全名或论文题名。')
        elif boolean:detail.append('没有记录同时满足条件，可用 OR 补充同义词。')
    step('检索统计 · '+str(raw)+' 条来源',diagnostics=dict(channels=channels,raw=raw,unique=len(dedup),filtered=len(records),groups80=groups80,period=j['period']))
    return records[:100], ' · '.join(detail), bool(boolean or orgs or terms or person)

def select(rows,ranked,strict):
    selected={}
    for p in ranked['picks'] if isinstance(ranked.get('picks'),list) else []:
        if not isinstance(p,dict) or type(p.get('id'))!=int:continue
        idx=p['id']-1
        if 0<=idx<min(56,len(rows)):
            selected[idx]=clean(p.get('reason'),200) or '模型主题匹配'
    for i in selected:rows[i]['pickedBy']='model'
    if not strict:
        for i,r in enumerate(rows):
            if r.get('project'):
                if field80.auxiliary_pr(r['title'].split(' · ',1)[-1]):
                    selected.pop(i,None)
                    r.pop('reason',None)
                    r['pickedBy']='auxiliary'
                    r['review91']='标题提示测试、文档、部署或示例，未核对代码，不计入核心贡献'
                    continue
                selected[i]='已合并 PR 标题匹配技术词，具体贡献待查看代码'
                r['pickedBy']='project'
            elif r['authors'] and r.get('localScore',0)>=.99:
                selected.setdefault(i,'检索词完整匹配，待核对主题')
    else:
        for i in range(len(rows)):selected.setdefault(i,'指定 GitHub 账号，身份待核实' if rows[i].get('direct80') else '满足本地检索条件')
    for i,reason in selected.items():
        rows[i]['reason']=reason
        rows[i].setdefault('pickedBy','rule' if strict else 'local')
    return [rows[i] for i in selected]+[r for i,r in enumerate(rows) if i not in selected],len(selected)
