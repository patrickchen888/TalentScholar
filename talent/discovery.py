"""Bounded searches of publicly indexed academic/professional contact pages."""
import re
import unicodedata
from urllib.parse import urlsplit
from html import unescape
from .contracts import Problem
from .providers import BASE,request,clean,valid_link

MAIL=re.compile(r"(?<![\w.+%-])([a-zA-Z0-9._%+\-]{1,64}@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,24})(?![\w-])")
GENERIC=set('admin careers support webmaster contact info hr jobs hiring press admissions office recruiting recruitment team hello noreply donotreply editor editorial journal privacy help service sales correspondence'.split())
EXCLUDE=('rocketreach.co','signalhire.com','zoominfo.com','apollo.io','lusha.com','hunter.io','contactout.com','email-format.com','lead411.com','peoplefinders.com','skymem.info','leadiq.com','theorg.com','epieos.com','example.com','example.org')
PRO=re.compile(r'\b(?:research\w*|professor|publication\w*|institute|lab|ph\.?d|university|department|faculty|scientist|engineer|academic|doctoral|scholar|corresponding|author\w*|arxiv|conference)\b|论文|研究|大学|实验室|教授|作者',re.I)
RESTRICTED=re.compile(r'do not (?:contact|email|recruit)|no (?:recruiters|solicitation)|谢绝猎头|勿扰|不接受招聘',re.I)
def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if c.isalnum())

def normalize_text(s):
    s=unescape(s)
    def grouped(m):
        # Expand only an explicit shared-domain list printed on one line.
        return ' '.join(v.strip()+'@'+m[2] for v in m[1].split(','))
    s=re.sub(r'\{([a-zA-Z0-9_.+-]+(?:,\s*[a-zA-Z0-9_.+-]+){1,14})\}\s*@([\w.-]+\.[a-zA-Z]{2,20})',grouped,s)
    s=re.sub(r'(?i)\b([a-z0-9._+-]+)\s+at\s+([a-z0-9.-]+)\s+dot\s+([a-z]{2,12})\b',r'\1@\2.\3',s)
    s=re.sub(r'\s*[\[(]\s*at\s*[\])]\s*','@',s,flags=re.I)
    s=re.sub(r'\s*[\[(]\s*dot\s*[\])]\s*','.',s,flags=re.I)
    return re.sub(r'\s+',' ',s.replace('＠','@').replace('mailto:','').replace('&#64;','@')).strip()

def public_query_part(text,limit):
    text=clean(text,limit)
    if re.search(r'@|sk-[A-Za-z0-9]+|https?://|\d{10,}',text,re.I):
        return ''
    return re.sub(r'["<>:{}\\]',' ',text)

def plausible(domain):
    # Reject fused domain/footer tokens. Never invent a shorter replacement.
    t=domain.rsplit('.',1)[-1].lower()
    if len(t)==2 or t in ('edu','com','net','org','education','company','community','computer','network','systems','engineering'):return True
    return not t.startswith(('hk','edu','cn','com','uk','org','net','jp','sg','tw','kr','de','us','io','ai'))

def proof(h):
    return (bool(h.get('strong')),h.get('score',0))

def retain(hits,h):
    addr=h['email'].casefold()
    if addr not in hits or proof(h)>proof(hits[addr]):hits[addr]=h

def strongest(rows):
    hits={}
    for h in rows:retain(hits,h)
    return dict(sorted(hits.items(),key=lambda item:proof(item[1]),reverse=True))

def evidence(item,name,title,org):
    link=item.get('url') or ''
    if not isinstance(link,str) or len(link)>1500 or not valid_link(link) or not link.isascii() or '@' in link:
        return []
    if re.search(r'(?:/|[?&])(?:share|sharing|sharer|sharearticle)(?:[./?=#&]|$)',link,re.I):return []
    host=urlsplit(link).hostname.lower().strip('.')
    if '.' not in host or host.endswith(('.local','.internal','.invalid')) or re.fullmatch(r'[\d.]+',host):
        return []
    if any(host==x or host.endswith('.'+x) for x in EXCLUDE):
        return []
    heading=clean(item.get('title'),240)
    terms=name.split()
    if not terms or len(norm(name))<3:
        return []
    variants=[name]
    if len(terms)>1:
        variants.append(terms[-1]+' '+' '.join(terms[:-1]))
    def present(s):
        return any(re.search(r'(?<![a-z0-9])'+r'[\s,.-]+'.join(re.escape(t) for t in v.split())+r'(?![a-z0-9])',s,re.I) for v in variants)
    identifiers={norm(v) for v in variants}
    initials=set()
    if len(terms)>1:
        initials={norm(terms[0][0]+terms[-1]),norm(terms[0]+terms[-1][0]),norm(terms[-1]+terms[0][0])}
        identifiers.add(norm(terms[0]+terms[-1]))
        identifiers.add(norm(terms[-1]+terms[0]))
    orgpart=norm(org.split('/')[0].split(',')[0])
    work=norm(title)[:40]
    matches=[]
    full=normalize_text(clean(item.get('content'),55000))
    if RESTRICTED.search(full+' '+heading):
        return []
    for part in ('content','snippet','summary'):
        body=full if part=='content' else normalize_text(clean(item.get(part),1500))
        context=heading+' '+body
        if not body or not present(context) or not PRO.search(context) or RESTRICTED.search(context):
            continue
        paper=len(work)>=12 and work in norm(context)
        aff=len(orgpart)>=6 and orgpart in norm(context)
        individual=present(heading)
        found=list(MAIL.finditer(body))[:60]
        # One person's profile or a nearby author block. Never assign a sole
        # corresponding address to a whole roster.
        for m in found:
            address=m[1]
            local,domain=address.lower().split('@')
            username=norm(local)
            if username.startswith(('noreply','donotreply','recruiting','support','postmaster','webmaster')):
                continue
            if not plausible(domain) or len(address)>254 or '..' in address or username in GENERIC or domain.endswith(('.invalid','.example','.test','.png','.jpg','.svg','.gif')) or domain in ('example.com','example.org'):
                continue
            near=body[max(0,m.start()-100):m.end()+70]
            same=bool(len(username)>=5 and username.rstrip('0123456789') in identifiers)
            adjacent=present(near)
            short=username.rstrip('0123456789') in initials and len(username)>=4
            if not same and not (short and (paper or aff) and (individual or adjacent)):
                continue
            if not (individual or paper or aff):
                continue
            strong=part=='content' and same and (paper or aff) and (individual or adjacent)
            score=4*strong+2*paper+2*aff+individual+same+(part=='content')
            reasons=[v for ok,v in ((paper,'同篇论文'),(aff,'机构相符'),(individual,'页面标题署名'),(same,'地址与署名相符'),(adjacent,'相邻署名')) if ok]
            channel=next((v for k,v in [('arxiv.org','arXiv 论文'),('openreview.net','OpenReview'),('github.io','研究主页'),('aclanthology.org','ACL 论文'),('mlr.press','PMLR'),('cv-foundation.org','CVF'),('thecvf.com','CVF'),('usenix.org','USENIX'),('dl.acm.org','ACM'),('scholar.google','学术档案'),('.edu','高校主页'),('.ac.','高校主页'),('orcid.org','ORCID')] if k in host),host)
            matches.append(dict(channel=channel,email=address,url=link,title=heading or host,score=score,strong=bool(strong),
                why='、'.join(reasons),part='原网页正文' if part=='content' else '搜索摘要',
                excerpt=MAIL.sub(lambda hit:hit[1] if hit[1].lower()==address.lower() else '…',near)))
    return matches

def lookup(key,source,n,stop,deep=False,page=None,extension=False):
    name=public_query_part(source['authors'][n],100)
    title=public_query_part(source['title'],170)
    org=public_query_part(source.get('affiliations',{}).get(str(n),''),90)
    if not name or not title:
        return dict(status='skipped',hits=[],calls=0)
    # Only immutable public metadata from the source adapter. Never notes,
    # private contact data, job descriptions, raw conversation or SMTP data.
    stopwords=set('the and with from for beyond through via towards into using over under its are toward this you your how new that can'.split())
    topic=' '.join([t for t in re.findall(r'[a-zA-Z][a-zA-Z0-9-]+',title) if t.lower() not in stopwords][:3])
    focus=' '.join(title.split()[:8])
    queries=[f'"{name}" "{focus}" email',
             f'"{name}" {org[:55] or topic} research homepage email']
    if deep:
        # Spend the last request on a venue or region specific source.
        venue=source.get('venue','').lower()
        domain=next((domain for tags,domain in [
            (('acl','linguistics','emnlp','naacl'),'aclanthology.org'),
            (('icml','aistats','machine learning research'),'proceedings.mlr.press'),
            (('cvpr','iccv','computer vision'),'openaccess.thecvf.com'),
            (('iclr','neurips','learning representations'),'openreview.net'),
            (('usenix',),'usenix.org'),
            (('association for computing machinery','acm '),'dl.acm.org')]
            if any(token in venue for token in tags)),None)
        if not domain:
            domain=next((suffix for hint,suffix in [
                ('beijing|shanghai|china|tsinghua|peking|zhejiang|fudan|北京|清华|上海|中国','edu.cn'),
                ('singapore|nanyang','edu.sg'),('oxford|cambridge|london|united kingdom','ac.uk'),
                ('hong kong|hkust','edu.hk'),('tokyo|kyoto|japan','ac.jp')]
                if re.search(hint,org,re.I)),'edu')
        queries.extend([f'"{name}" {topic} email site:github.io',
                        f'"{name}" {topic} email site:{domain}'])
    if deep and extension and not isinstance(key,dict):queries=queries[2:]
    hits=strongest(evidence(page,name,title,org)) if page else {}
    calls=0
    if isinstance(key,dict):
        from .network7 import webrows,read_public
        if source.get('seed'):
            for h in evidence(dict(url=source['url'],title=title,content=source['seed']),name,title,org):
                h['strong']=False
                retain(hits,h)
        done=set(key.get('skip',[])); error=''
        pointers={}
        from .profiles74 import follow,kind
        pages=[page] if page else []
        if source.get('seed'):pages.append(dict(url=source['url'],title=title,content=source['seed']))
        plan=[(tool,i,q) for i,q in enumerate(queries) for tool in key['tools'] if tool=='deepseek' or i<2 and (tool!='x' or i==1)]
        if 'allowance' in key:plan.sort(key=lambda t:(1,0,2,3).index(t[1]))
        for tool,i,q in plan:
            label=tool+str(i)
            if label in done:continue
            if tool in key.get('disabled',{}):
                error=key['disabled'][tool]
                continue
            if stop.is_set() or key['remaining']<=0 or calls>=key.get('allowance',999):break
            key['remaining']-=1; calls+=1
            try:
                rows=webrows(key,tool,q,request)
                for item in rows:
                    if stop.is_set():break
                    if not isinstance(item.get('url'),str) or not valid_link(item['url']):continue
                    if tool!='deepseek' and not stop.is_set():
                        pointers[item['url']]=item['title'][:140]
                        item=read_public(item,key['cache'])
                    if deep and 'allowance' in key:
                        profile=kind(item['url'])
                        if profile and norm(name) in norm(clean(item.get('title'),240)):
                            pointers[item['url']]=profile+' · '+clean(item.get('title'),100)
                        pages.append(item)
                    for h in evidence(item,name,title,org):
                        addr=h['email'].casefold()
                        retain(hits,h)
                done.add(label)
            except Problem as e:
                error=str(e)
                if 'allowance' in key and re.search(r'HTTP (401|402|403|429)\b',error):
                    key.setdefault('disabled',{})[tool]=error
            if not deep and any(h['strong'] for h in hits.values()):break
        if deep and 'allowance' in key and key['tools']:
            def load(item):return read_public(item,key.setdefault('cache',{}))
            if not any(h.get('strong') for h in hits.values()) and not stop.is_set() and 'deepseek' in key['tools']:
                # Search extracts can omit href attributes (especially icon-only mailto).
                for candidate in pages:
                    u=candidate.get('url') or ''
                    if kind(u) not in ('机构页面','研究主页','GitHub'):continue
                    if norm(name) not in norm(clean(candidate.get('title'),240)):continue
                    if candidate.get('links') or stop.is_set():continue
                    actual=load(dict(url=u,title=''))
                    if actual.get('content'):
                        pages.append(actual)
                        key['profilesRead']=key.get('profilesRead',0)+1
                        for h in evidence(actual,name,title,org):
                            h['channel']='主页复核 · '+h['channel']
                            retain(hits,h)
                    break
            for profile in follow(pages,name,load,stop,pointers):
                key['profilesRead']=key.get('profilesRead',0)+1
                for h in evidence(profile,name,title,org):
                    addr=h['email'].casefold()
                    h['channel']='署名链接 · '+h['channel']
                    retain(hits,h)
        left=[t+str(i) for t,i,_ in plan if t+str(i) not in done]
        found=sorted(hits.values(),key=proof,reverse=True)[:8]
        return dict(hits=found,pointers=list(pointers.items())[:10],completed=sorted(done),remaining=left,error=error,calls=calls,
            status='match' if len(found)==1 and found[0]['strong'] else 'review' if found else 'error' if error else 'none')
    for q in queries:
        if stop.is_set():
            break
        calls+=1
        try:
            payload=request(BASE+'/v1/tools/search',key=key,payload={'query':q,'count':8,'need_content':True})
            rows=payload.get('results')
            if not isinstance(rows,list):
                raise Problem('网页搜索没有返回结果列表。')
            for item in rows[:8]:
                if not isinstance(item,dict):
                    continue
                for hit in evidence(item,name,title,org):
                    retain(hits,hit)
        except Problem as e:
            return dict(status='review' if hits else 'error',hits=list(hits.values())[:8],calls=calls,error=str(e))
        if not deep and any(x['strong'] for x in hits.values()):
            break
    ordered=sorted(hits.values(),key=proof,reverse=True)[:8]
    status='match' if len(ordered)==1 and ordered[0]['strong'] else 'review' if ordered else 'none'
    return dict(status=status,hits=ordered,calls=calls)
