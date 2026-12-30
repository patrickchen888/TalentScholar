"""Opt-in connectors for official endpoints. Never accept model-generated email addresses."""
import json,re
from urllib.parse import urlencode,urlsplit
from .contracts import Problem,Reply,MODELS,EFFORTS
from .providers import request,clean,valid_link,dates,DeepSeek,BASE,RESPONSES_ENDPOINTS

def options(d):
    out={}
    for r in ('chat','exec'):
        m=d.get(r)
        if m not in MODELS:raise Problem('请选择有效模型。')
        e=d.get(r+'Effort',EFFORTS[m][0] if m!='grok4.3' else 'low')
        if e not in EFFORTS[m]:raise Problem('模型不支持所选强度。')
        out[r]=m
        out[r+'Effort']=e
    tool=d.get('tool','auto')
    if tool not in ('auto','deepseek','grok','openai','both','indexes'):raise Problem('不支持的搜索工具。')
    return dict(out,tool=tool,xsearch=d.get('xsearch') is True)

def context(keys,j):
    cfg=options(j)
    tool=cfg['tool']
    if tool=='auto':tool=MODELS[cfg['exec']].provider
    tools=['deepseek','grok'] if tool=='both' else [] if tool=='indexes' else [tool]
    if cfg['xsearch']:tools.append('x')
    if j.get('source')=='web' and not tools:raise Problem('请先选择网页检索工具。')
    required={MODELS[cfg[r]].provider for r in ('chat','exec')}
    if j.get('mode') not in ('chat','draft') and (j.get('source') in ('web','all') or j.get('contactLimit')):
        required.update('grok' if x=='x' else x for x in tools)
    for p in required:
        if not keys.get(p):raise Problem('请先设置 '+p+' 的独立 API Key。')
    return dict(keys,tools=tools,openai_model=next((MODELS[cfg[r]].model for r in ('exec','chat')
            if MODELS[cfg[r]].provider=='openai'),'gpt-5.4-mini'),model=next((MODELS[cfg[r]].model for r in ('exec','chat')
            if cfg[r].startswith('grok')),'grok-4.3'))

def openai(keys,model,prompt,effort='low',tool=None):
    data=dict(model=model,input=prompt,store=False,reasoning={'effort':effort},max_output_tokens=8192)
    if tool:
        if tool!='web_search':raise Problem('该工具不适用于 OpenAI。')
        data.update(tools=[{'type':tool}],tool_choice='required',max_tool_calls=2)
    else:data['text']={'format':{'type':'json_object'}}
    res=request(RESPONSES_ENDPOINTS['openai'][0],openai=keys['openai'],payload=data)
    return parse_response(res,'OpenAI')

def grok(keys,model,prompt,effort='low',tool=None):
    endpoint=RESPONSES_ENDPOINTS['grok'][int(keys.get('host')=='grok')]
    data=dict(model=model,input=prompt,store=False,reasoning={'effort':effort},max_output_tokens=8192)
    if tool:data.update(tools=[{'type':tool}],max_tool_calls=2)
    res=request(endpoint,grok=keys['grok'],payload=data)
    return parse_response(res,'Grok')

def parse_response(res,label):
    if res.get('status') in ('failed','incomplete','cancelled'):raise Problem(label+' 输出未完成。请缩小范围。')
    chunks=[]; refs={}
    for node in res.get('output',[]):
        if node.get('type')!='message':continue
        for part in node.get('content',[]):
            if part.get('type')!='output_text':continue
            chunks.append(part.get('text',''))
            for a in part.get('annotations',[]):
                u=a.get('url','')
                if a.get('type')=='url_citation' and valid_link(u) and len(u)<=1500:
                    refs[u]=clean(a.get('title')) or urlsplit(u).hostname
    return ''.join(chunks),refs,res

def responses_provider(provider):
    # Future gateways implement this adapter with their own credential slot and allowlisted endpoint.
    adapters={'grok':grok,'openai':openai}
    if provider not in adapters:raise Problem('模型供应商尚未接入。')
    return adapters[provider]

class Router:
    def __init__(self,keys):self.keys=keys
    def call(self,slot,system,payload,effort=None):
        b=MODELS[slot]; k=self.keys
        if b.provider=='deepseek':
            ds=DeepSeek(k['deepseek'])
            ds.effort=effort or 'none'
            return ds.complete(b.model,system,payload)
        prompt=system+'\nOnly output one JSON object, no markdown. Input data:\n'+json.dumps(payload,ensure_ascii=False)
        text,_,res=responses_provider(b.provider)(k,b.model,prompt,effort or 'low')
        try:
            data=json.loads(re.sub(r'^\x60{3}(?:json)?\s*|\s*\x60{3}$','',text.strip()))
            if not isinstance(data,dict):raise ValueError()
            return Reply(data,int((res.get('usage') or {}).get('total_tokens',0)),clean(res.get('model') or b.model))
        except (ValueError,TypeError):raise Problem(b.provider+' 结构化响应异常，请重试。') from None

def webrows(keys,tool,q,send):
    if tool=='deepseek':
        data=send(BASE+'/v1/tools/search',key=keys['deepseek'],payload=dict(query=q,count=12,need_content=True))
        if not isinstance(data.get('results'),list):raise Problem('网页搜索没有返回结果列表。')
        return [x for x in data['results'][:12] if isinstance(x,dict)]
    provider='grok' if tool=='x' else tool
    model=keys['model'] if provider=='grok' else keys[provider+'_model']
    _,refs,_=responses_provider(provider)(keys,model,'Find public professional or academic author pages and publications about '+q+
                  '. Cite each URL. Do not guess addresses. Return links and page titles only.',
                  tool='x_search' if tool=='x' else 'web_search')
    return [dict(url=u,title=t) for u,t in list(refs.items())[:8]]

class Alex:
    def __init__(self,key=''):self.key=key;self.partial=''
    def search(self,q,opts):
        start,end=dates(opts.get('period','all'))
        params={'per_page':25,'select':'id,title,publication_date,doi,authorships,primary_location,locations,cited_by_count,type'}
        filters=[]
        if start:filters.extend(['from_publication_date:'+str(start),'to_publication_date:'+str(end)])
        if opts.get('journal'):filters.append('primary_location.source.type:journal')
        if opts.get('latest'):params['sort']='publication_date:desc'
        if opts.get('person'):
            params_auth={'search':opts['person'],'per_page':10,'select':'id,display_name'}
            if self.key:params_auth['api_key']=self.key
            from .discovery import norm
            people=request('https://api.openalex.org/authors?'+urlencode(params_auth)).get('results',[])
            ids=[x['id'].split('/')[-1] for x in people if norm(x.get('display_name') or '')==norm(opts['person']) and re.fullmatch('A[0-9]+',str(x.get('id')).split('/')[-1])]
            if not ids:return []
            filters.append('author.id:'+'|'.join(ids))
        elif opts.get('affiliation'):
            org=re.sub(r'[^\w .-]',' ',opts['affiliation']).strip()
            filters.append('raw_affiliation_strings.search.exact:'+org)
        elif opts.get('aid'):
            if not re.fullmatch('A[0-9]+',opts['aid']):return []
            filters.append('author.id:'+opts['aid'])
            params.update(per_page=5,sort='publication_date:desc')
        else:params['search']=q
        if opts.get('page80'):params['page']=opts['page80']
        if filters:params['filter']=','.join(filters)
        if self.key:params['api_key']=self.key
        out=[]
        data=request('https://api.openalex.org/works?'+urlencode(params))
        if not isinstance(data.get('results'),list):raise Problem('OpenAlex 返回异常，请检查授权。')
        more=[]
        if opts.get('deep') and not opts.get('aid') and len(data['results'])==25 and (data.get('meta') or {}).get('count',0)>25:
            try:
                extra=request('https://api.openalex.org/works?'+urlencode(dict(params,page=2)))
                more=extra.get('results') or []
            except Problem as exc:
                self.partial=str(exc)
        for x in data['results']+more:
            names=[]; ids={}; org={}; orcids={}
            for a in (x.get('authorships') or [])[:120]:
                person=a.get('author') or {}
                name=clean(person.get('display_name'),120)
                if not name or '@' in name:continue
                i=str(len(names)); names.append(name)
                oid=str(person.get('orcid') or '').split('/')[-1]
                if re.fullmatch(r'(?:\d{4}-){3}\d{3}[\dX]',oid):orcids[i]=oid
                aid=str(person.get('id') or '').split('/')[-1]
                if re.fullmatch(r'A\d+',aid):ids[i]=aid
                org[i]=' / '.join(clean(v.get('display_name'),100) for v in (a.get('institutions') or [])[:2])
                raw=[clean(s,400) for s in (a.get('raw_affiliation_strings') or [])[:2] if isinstance(s,str) and (opts.get('unified') or '@' not in s)]
                if not org[i] or opts.get('affiliation') or opts.get('unified'):org[i]=' / '.join(filter(None,[org[i],*raw]))
            link=x.get('doi') or x.get('id')
            if not link or not valid_link(link) or not names or not x.get('title'):continue
            src=(x.get('primary_location') or {}).get('source') or {}
            pdfs=[v['pdf_url'] for v in (x.get('locations') or []) if v.get('is_oa') and v.get('pdf_url') and valid_link(v['pdf_url'])]
            out.append(dict(title=clean(x['title'],350),authors=names,url=link,authorIds=ids,orcids=orcids,affiliations=org,pdfs=pdfs[:5],
                 venue=clean(src.get('display_name')) or 'OpenAlex',date=clean(x.get('publication_date')),
                 citations=x.get('cited_by_count') or 0,note=clean(x.get('type'))))
        return out

class Web:
    def __init__(self,keys):
        self.keys=keys
        self.notes=[]
    def search(self,q,opts):
        from .discovery import PRO,MAIL
        out={}
        cache={}
        for tool in self.keys['tools']:
            if tool in self.keys.get('disabled',{}):continue
            try:
                items=webrows(self.keys,tool,q,request)
                self.notes.append(tool+' · '+str(len(items))+' 条')
            except Problem as e:
                if opts.get('unified') and re.search(r'HTTP (401|402|403|429)\b',str(e)):
                    self.keys.setdefault('disabled',{})[tool]=str(e)
                self.notes.append(str(e));continue
            for x in items:
                if tool!='deepseek':x=read_public(x,cache)
                link=x.get('url','')
                if not valid_link(link) or '@' in link:continue
                title=clean(x.get('title')) or urlsplit(link).hostname
                text=clean(x.get('content'),45000)
                names=[]
                candidate=re.split(r'\s+[|–—·-]\s+|[|｜]',title)[0].strip()
                if PRO.search(title+' '+text) and candidate.casefold() in text.casefold() and re.fullmatch(
                    r'(?:[A-Z][a-zA-Z.\-]+ ){1,3}[A-Z][a-zA-Z\-]+|[\u4e00-\u9fff]{2,5}',candidate) and not re.search(
                    r'Lab|Group|Center|University|Institute|Research|School|Home|Profile|Project|大学|学院|实验室',candidate,re.I):
                    names=[candidate]
                out[link]=dict(title=MAIL.sub('…',title),url=link,authors=names,venue=urlsplit(link).hostname,
                  note=MAIL.sub('…',clean(x.get('snippet') or x.get('summary'),350)),date=clean(x.get('publish_time'),24),
                  web=True,seed=text[:18000] if names else '')
        if opts.get('unified'):return list(out.values())
        try:
            works=Alex(self.keys.get('alex','')).search(q,opts)
            self.notes.append('OpenAlex 关联检索 '+str(len(works))+' 条')
            for w in works[:12]:out.setdefault(w['url'],w)
        except Problem as e:self.notes.append(str(e))
        if not out and self.notes:raise Problem(' / '.join(self.notes))
        return list(out.values())

def read_public(item,cache):
    # Public HTTPS allowlist only, no redirects, cookies, private addresses or provider tokens.
    import ipaddress,socket,urllib.request
    from .sources import PublicText
    from .providers import NoRedirect
    u=item['url']
    if u in cache:return cache[u]
    if len(cache)>=32:return item
    try:
        p=urlsplit(u); h=p.hostname or ''
        if p.scheme!='https' or p.port not in (None,443) or not re.fullmatch(r'[a-z0-9.-]+',h):return item
        from .profiles74 import kind
        if not (kind(u) in ('GitHub','研究主页','机构页面') or h in
            ('arxiv.org','openreview.net','www.anthropic.com','openai.com','deepmind.google','www.valhalla.science','aclanthology.org','proceedings.mlr.press','openaccess.thecvf.com','www.usenix.org','proceedings.mlsys.org')):return item
        cache[u]=item
        if any(not ipaddress.ip_address(v[4][0]).is_global for v in socket.getaddrinfo(h,443)):return item
        with urllib.request.build_opener(NoRedirect()).open(u,timeout=7) as f:
            if f.headers.get_content_type()!='text/html':return item
            html=f.read(400000).decode('utf8','ignore')
        parser=PublicText(); parser.feed(html)
        title=re.search(r'<title[^>]*>([^<]+)',html,re.I)
        cache[u]=dict(url=u,title=clean(title[1]) if title else h,links=parser.links,content=clean(' '.join(parser.words),45000))
    except (OSError,Problem,ValueError,UnicodeError):pass
    return cache.get(u,item)
