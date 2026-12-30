import datetime as dt
import json
import re
import ssl
import urllib.parse as url
import urllib.request as http
from urllib.error import HTTPError
from .contracts import Problem, Reply

BASE = 'https://api.deepseek.com'
CROSSREF = 'https://api.crossref.org/works'
MAX_BYTES = 4_000_000

class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise Problem('服务要求跳转，已停止，未转发凭据。')

# Explicit HTTPS destination per Responses credential. Never take these from a prompt or browser.
RESPONSES_ENDPOINTS={'openai':('https://api.openai.com/v1/responses',),
                     'grok':('https://api.x.ai/v1/responses','https://api.grok.com/v1/responses')}

def request(endpoint, *, key=None, payload=None, grok=None,openai=None):
    if openai and (key or grok or endpoint not in RESPONSES_ENDPOINTS['openai']):
        raise Problem('OpenAI 凭据仅供官方接口使用。')
    if grok and (key or endpoint not in RESPONSES_ENDPOINTS['grok']):
        raise Problem('Grok 凭据仅供官方接口使用。')
    if key and endpoint not in (BASE+'/chat/completions', BASE+'/v1/tools/search'):
        raise Problem('该目标不允许接收 DeepSeek 凭据。')
    headers = {'Accept':'application/json','User-Agent':'TalentScholar/1.0.0-rc.4'}
    atom=endpoint.startswith('https://export.arxiv.org/api/query?')
    if atom:
        headers['Accept']='application/atom+xml'
    if openai:headers['Authorization']='Bearer '+openai
    if grok:
        headers['Authorization']='Bearer '+grok
    if key:
        headers['Authorization'] = 'Bearer '+key
    data = None
    if payload is not None:
        data = json.dumps(payload,ensure_ascii=False).encode()
        headers['Content-Type'] = 'application/json'
    site = 'Europe PMC' if endpoint.startswith('https://www.ebi.ac.uk/europepmc/') else 'OpenAI' if openai else 'Grok' if grok else 'GitHub' if endpoint.startswith('https://api.github.com/') else 'OpenAlex' if endpoint.startswith('https://api.openalex.org/') else 'DeepSeek' if key else ('arXiv' if atom else 'Crossref')
    try:
        req = http.Request(endpoint,data=data,headers=headers)
        with http.build_opener(NoRedirect()).open(req,timeout=105 if key or grok or openai else 8 if site=='GitHub' else 25) as res:
            raw = res.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:
                raise Problem(site+' 返回过大，请缩小检索范围。')
            if atom:
                return raw
            value=json.loads(raw)
            if not isinstance(value,dict):
                raise ValueError()
            return value
    except HTTPError as e:
        reason = {400:'参数错误，请检查模型名和请求格式',401:'密钥无效',402:'余额不足',
                  403:'无权限',404:'接口不可用',422:'请求格式错误',429:'限流，请稍后再试',
                  503:'服务繁忙'}.get(e.code,'上游服务异常')
        raise Problem(f'{site} HTTP {e.code} · {reason}') from None
    except (OSError,TimeoutError,ssl.SSLError):
        raise Problem(site+' 连接失败或超时，请检查网络、代理及证书。') from None
    except (TypeError,ValueError):
        raise Problem(site+' 未返回合法 JSON。') from None

class DeepSeek:
    def __init__(self,key):
        self.key=key

    def complete(self, model, system, payload, *, image_parts=None):
        effort=getattr(self,'effort','none')
        res=request(BASE+'/chat/completions',key=self.key,payload={
            'model':model, 'messages':[{'role':'system','content':system+'\nReturn one valid JSON object only.'},
                {'role':'user','content':image_parts if image_parts is not None else json.dumps(payload,ensure_ascii=False)}],
            'stream':False, 'thinking':{'type':'disabled' if effort=='none' else 'enabled'},
            **({} if effort=='none' else {'reasoning_effort':effort}),
            'response_format':{'type':'json_object'}, 'max_tokens':1900 if effort=='none' else 8192})
        try:
            choice=res['choices'][0]
            if choice.get('finish_reason')=='length':
                raise Problem('模型输出被截断，请缩小要求后重试。')
            data=json.loads(choice['message']['content'])
            if not isinstance(data,dict):
                raise ValueError()
            return Reply(data,int((res.get('usage') or {}).get('total_tokens',0)),
                         str(res.get('model') or model)[:90])
        except (TypeError,ValueError,KeyError,IndexError,AttributeError):
            raise Problem('模型没有返回有效的结构化内容。可切换角色模型后重试。') from None

def clean(text,n=300):
    return ' '.join(str(text or '').split())[:n]

def valid_link(link):
    try:
        u=url.urlsplit(link)
        return u.scheme in ('http','https') and bool(u.hostname) and not u.username and not u.password
    except ValueError:
        return False

class WebSearch:
    def __init__(self,key):
        self.key=key

    def search(self, query, options):
        value=request(BASE+'/v1/tools/search',key=self.key,
                      payload={'query':query,'count':10,'need_content':False})
        if not isinstance(value.get('results'),list):
            raise Problem('网页检索响应异常。')
        rows=[]
        seen=set()
        for item in value['results']:
            link=clean(item.get('url'),1500)
            if not valid_link(link) or link in seen:
                continue
            seen.add(link)
            rows.append(dict(title=clean(item.get('title')) or url.urlsplit(link).hostname,
                       authors=[],url=link,venue=url.urlsplit(link).hostname,
                       date=clean(item.get('publish_time') or item.get('date'),30),
                       note=clean(item.get('summary') or item.get('snippet'),460)))
        return rows[:10]

def today():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()

def dates(period):
    end=today()
    if period=='all':
        return None, end
    if period=='week':
        return end-dt.timedelta(days=end.weekday()),end
    return end-dt.timedelta(days=int(period)-1),end

class Crossref:
    def search(self, query, options):
        start,end=dates(options['period'])
        filters=['until-pub-date:'+end.isoformat()]
        if start:
            filters.append('from-pub-date:'+start.isoformat())
        if options['journal']:
            filters.append('type:journal-article')
        args={'query.bibliographic':query,'rows':15,'filter':','.join(filters),
              'select':'DOI,title,author,published,container-title,type,is-referenced-by-count'}
        if options.get('person'):
            args['query.author']=args.pop('query.bibliographic')
            if options.get('org'):args['query.affiliation']=options['org']
        if options.get('offset80'):args['offset']=options['offset80']
        if options.get('affiliation'):
            args['query.affiliation']=args.pop('query.bibliographic')
            args['rows']=30
            if options.get('latest'):args.update(sort='published',order='desc')
        obj=request(CROSSREF+'?'+url.urlencode(args))
        items=(obj.get('message') or {}).get('items')
        if not isinstance(items,list):
            raise Problem('Crossref 响应缺少论文列表。')
        rows=[]
        seen=set()
        for item in items:
            doi=clean(item.get('DOI')).lower()
            title=clean((item.get('title') or [''])[0])
            if not title or doi in seen or not re.fullmatch(r'10\.\d{4,9}/\S+',doi):
                continue
            if options['journal'] and item.get('type')!='journal-article':
                continue
            seen.add(doi)
            authors=[]
            affiliations={}
            orcids={}
            for a in (item.get('author') or [])[:120]:
                name=clean(a.get('name') or ' '.join([a.get('given') or '',a.get('family') or '']),120)
                if name:
                    oid=str(a.get('ORCID') or '').split('/')[-1]
                    if re.fullmatch(r'(?:\d{4}-){3}\d{3}[\dX]',oid):orcids[str(len(authors))]=oid
                    affiliations[str(len(authors))]=' / '.join(clean(t.get('name'),160) for t in (a.get('affiliation') or [])[:3] if isinstance(t,dict) and t.get('name'))
                    authors.append(name)
            parts=((item.get('published') or {}).get('date-parts') or [[]])[0]
            date='-'.join(str(i).zfill(2) for i in parts if i is not None)
            rows.append(dict(title=title,authors=authors,url='https://doi.org/'+url.quote(doi,safe='/'),
                        venue=clean((item.get('container-title') or [''])[0],140),
                        affiliations=affiliations,orcids=orcids,citations=item.get('is-referenced-by-count') if type(item.get('is-referenced-by-count')) is int else '',
                        date=date,note=clean(item.get('type'),50)))
        return rows

class Example:
    def search(self,query,options):
        examples=[('Paged KV Cache for LLM Serving','推理系统','作者甲','作者乙'),
                  ('Tensor Parallelism in Training','训练系统','作者丙','作者丁'),
                  ('GPU Scheduling for LLM Inference','推理系统','作者乙','作者戊')]
        return [dict(title=t,authors=[a,b],url='',venue=v,date='',note='虚构样本')
                for t,v,a,b in examples if not any(k in query.lower() for k in ('推理','inference','kv')) or v=='推理系统']
