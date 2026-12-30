"""Deterministic scope, public project evidence and author disambiguation."""
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
from datetime import date
import re
from .contracts import MODELS, Problem
from .providers import request,dates,clean
from .discovery import norm,MAIL,GENERIC,plausible,RESTRICTED
from .directions74 import requested

REPOS=[
 (r'vllm|推理服务|llm inference|model serving|连续批处理','vllm-project/vllm','KV cache'),
 (r'sglang|推理服务|连续批处理','sgl-project/sglang','cache'),
 (r'triton|GPU 算子|GPU kernel','triton-lang/triton','kernel'),
 (r'flashattention|flash attention','Dao-AILab/flash-attention','attention'),
 (r'分布式训练|megatron','NVIDIA/Megatron-LM','parallel'),
 (r'强化学习训练|verl\b|rl infra','verl-project/verl','rollout'),
 (r'kubernetes|k8s','kubernetes/kubernetes','scheduler'),
 (r'mlir|llvm','llvm/llvm-project','MLIR')]
def period(text,default):
    for pat,val in [(r'本周','week'),(r'近\s*(?:7|七)\s*天|近一周','7'),
                    (r'近\s*(?:30|三十)\s*天|近一个月','30'),(r'(?:近|至|到)\s*(?:一|1)\s*年','365'),
                    (r'(?:近|至|到)\s*(?:两|二|2)\s*年','730')]:
        if re.search(pat,text):return val
    return default

def scope(store,r):
    if r.get('focus75') or r['offline'] or r['source']!='all' or r['strategy']=='boolean' or r['mode'] in ('draft','chat'):return
    text=r['text']
    spec=dict(goal=requested(text),base=text)
    if not r.get('scheduled') and re.search(r'上轮|上一轮|保留.*条件|接着找|再找|再来|只把时间|只放宽|时间放宽|继续找|换一批|沿用刚才|还是刚才的|还是之前的',text):
        last=next((x for x in store.recent(r['thread'],80,False) if x.get('intent')=='search' and x['state']=='done' and not x.get('local75')
                   and x.get('strategy')!='boolean' and x.get('opening','')==r['opening'] and x.get('chat') in MODELS
                   and MODELS[x['chat']].provider==MODELS[r['chat']].provider),None)
        if last:
            prev=last.get('scope80',{})
            fresh=bool(re.search(r'排除|再找|再来|接着找|继续找|换一批|不同|别重复|不重复|不要重复|未出现过',text))
            spec.update(base=prev.get('base',last['text']),parent=last['id'],fresh=fresh,
                        goal=spec['goal'] or prev.get('goal',0),page=min(5,prev.get('page',1)+1) if fresh else 1)
            r['period']=last['period']
    r['period']=period(text,r['period'])
    base=spec['base']
    direct=re.search(r'(?<![\w/])https://github\.com/([a-zA-Z0-9-]{1,39})/?(?=$|[\s。，、）)])',text)
    if direct and not re.search(r'不要查|别查|仅解释',text):
        spec['login']=direct[1]
    if re.search('同时包含|同时涉及|同时满足|同时出现|同时具备|缺一不可|全部包含',base):
        part=re.split('同时包含|同时涉及|同时满足|同时出现|同时具备|缺一不可|全部包含',base)[-1].split('。')[0]
        terms=list(dict.fromkeys(re.findall(r'(?<![a-zA-Z0-9])[A-Za-z][A-Za-z0-9+-]{1,29}',part)))
        if 2<=len(terms)<=8:spec['terms']=terms
    if re.search('核对|核实|同名|作者档案|个人主页',base):
        m=re.search(r'(?:的|核对|核实|姓名[：:])\s*([A-Z][a-zA-Z-]+(?: [A-Z][a-zA-Z.-]+){1,3})(?=[。 ，,、\n（(]|$)',base)
        if m:
            spec['name']=m[1]
            org=re.search(r'[(（]([a-zA-Z &.-]{4,100})[)）]\s*的',base)
            cn=re.search(r'(?:核对|核实|查找)\s*([\u4e00-\u9fff]{2,18}大学)的',base)
            if org or cn:spec['org']=(org or cn)[1]
    if re.search('在输入框里补上|在竞品输入框里补上|第\\s*3\\s*项的公开作者页网址',text) and 'https://' not in text:
        spec['missing']=True
    r['scope80']=spec

def projects(text):
    if re.search(r'仅限论文|只(?:查|搜|看|要)论文|不要开源|不要项目|排除开源',text):return []
    if not re.search(r'开源|贡献者|项目|工程师|github|vllm|sglang|仓库|pull request',text,re.I):return []
    matches=[(repo,term) for pat,repo,term in REPOS if re.search(pat,text,re.I)]
    specified=[x for x in matches if x[0].split('/')[-1].lower() in text.lower()]
    return (specified or matches)[:2]

def allowed_email(value):
    if not isinstance(value,str) or not MAIL.fullmatch(value) or len(value)>254:return False
    local,domain=value.lower().split('@')
    return (plausible(domain) and norm(local) not in GENERIC and '..' not in value and
            not re.search(r'no.?reply|donotreply|users\.noreply|@example\.(?:com|org)|\.(?:invalid|test)$',value,re.I))

def auxiliary_pr(title):
    # Conservative title hint only. A test change is not proof of a kernel implementation.
    return bool(re.search(r"(?i)(?:^|[\[ (:/_-])(?:ci|tests?|testing|mock|examples?|samples?|docs?|documentation|deployment|deploy)(?:$|[\] ):/_-])|部署脚本|单元测试|测试用例|示例代码",title))

class Forge:
    """No token, login, commit email extraction or guessed contact data."""
    def __init__(self):
        self.notes=[]
    def search(self,q,opts):
        if opts.get('login'):
            person=github_profile(opts['login'])
            if not person:return []
            return [dict(person,title=person['authors'][0]+' · GitHub',url=person['profile'],date='',note='公开个人档案',venue='GitHub',direct80=True)]
        repo=opts['repo']
        if repo not in [r for _,r,_ in REPOS]:raise Problem('未支持的项目。')
        start,end=dates(opts['period'])
        period=' merged:'+str(start)+'..'+str(end) if start else ''
        query=f'repo:{repo} is:pr is:merged in:title {q}'+period
        data=request('https://api.github.com/search/issues?'+urlencode(dict(q=query,sort='updated',order='desc',per_page=30,page=opts.get('page',1))))
        if not isinstance(data.get('items'),list):raise Problem('项目结果格式不可用')
        authors={}
        for hit in data['items']:
            user=hit.get('user') or {}
            who=user.get('login','')
            merged=(hit.get('pull_request') or {}).get('merged_at','') or ''
            if not re.fullmatch('[a-zA-Z0-9-]{1,39}',who) or user.get('type')!='User' or not merged:continue
            try:when=date.fromisoformat(merged[:10])
            except ValueError:continue
            if when>end or start and when<start or not isinstance(hit.get('number'),int):continue
            title=clean(hit.get('title'),220)
            if not title or MAIL.search(title) or not all(w in norm(title) for w in q.lower().split()):continue
            authors.setdefault(who,[]).append(dict(title=title,url=f'https://github.com/{repo}/pull/'+str(hit['number']),date=str(when)))
        def get(login):
            try:
                person=github_profile(login)
                if not person:return
                links=sorted(authors[login],key=lambda r:(not auxiliary_pr(r['title']),r['date']),reverse=True)
                return dict(person,title=repo+' · '+links[0]['title'],venue=repo,date=links[0]['date'],
                    url=links[0]['url'],note='已合并的公开 PR · '+login,project=True,changes=links[:5])
            except Problem as exc:
                self.notes.append(str(exc)[:90])
        with ThreadPoolExecutor(max_workers=3) as pool:
            rows=[r for r in pool.map(get,list(authors)[:9]) if r]
        return sorted(rows,key=lambda r:bool(r['public80']),reverse=True)

def github_profile(login):
    if not re.fullmatch('[a-zA-Z0-9-]{1,39}',login):raise Problem('GitHub 用户名不符合格式')
    info=request('https://api.github.com/users/'+login)
    if str(info.get('login','')).lower()!=login.lower() or info.get('type')!='User':return
    name=clean(info.get('name'),80) or login
    if MAIL.search(name) or RESTRICTED.search(str(info.get('bio') or '')):return
    email=info.get('email')
    return dict(authors=[name],web=True,github=login,profile='https://github.com/'+login,
                affiliations={'0':MAIL.sub('',clean(info.get('company'),90))},
                public80=email.lower() if allowed_email(email) else '')

def author_filter(rows,spec):
    name=norm(spec['name'])
    org=norm(spec.get('org',''))
    out=[]
    for w in rows:
        found=[]
        for i,a in enumerate(w['authors']):
            if norm(a)!=name:continue
            affiliation=norm(w.get('affiliations',{}).get(str(i),''))
            if org and org not in affiliation:continue
            found.append(i)
        if len(found)==1:
            w['target80']=found[0]
            out.append(w)
    return out

def public_hit(work):
    email=work.get('public80')
    if not email:return []
    return [dict(email=email,url=work['profile'],title='GitHub · '+work['github'],channel='GitHub 公开档案',
            part='本人公开邮箱字段',strong=True,score=10,excerpt=work['github']+' · '+email,
            why=('同一 GitHub 账号提交已合并 PR 并公开该邮箱' if work.get('project') else '指定账号公开展示该邮箱')+'，任职与投递状态待核对')]


def clip(app,d):
    """Manual public profile card. Never visit a supplied URL or auto-send."""
    from .profiles74 import kind
    from .pipeline import read
    from .engine import checked,PRIVATE
    from urllib.parse import urlsplit
    url=d.get('url','')
    label=kind(url)
    if not label and isinstance(url,str) and re.fullmatch(r'https://scholar\.google\.(?:de|fr|ca|com\.tw|com\.sg)/citations\?user=[\w-]{1,50}',url):
        label='Google Scholar'
    if label not in ('机构页面','研究主页','GitHub','Google Scholar','ACM 作者档案') or urlsplit(url).fragment:
        raise Problem('请核对公开档案出处。')
    name=clean(d.get('name'),80)
    org=clean(d.get('org'),160)
    email=d.get('email','')
    if not name or PRIVATE.search(name+' '+org) or (email and not allowed_email(email)):
        raise Problem('姓名、单位或公开邮箱格式有误。')
    if d.get('confirm') is not True:raise Problem('请核对档案来源。')
    metrics=[clean(v,48) for v in d.get('metrics',[])[:3] if isinstance(v,str) and not PRIVATE.search(v)]
    req=checked(dict(thread=d['thread'],text='核对公开档案 · '+name,chat='flash',exec='flash',
                     offline=False,journal=False,period='all',source='all',mode='search'))
    req.update(local75=True)
    work=dict(title=name+' · '+label,venue=label,authors=[name],date='',note='手动摘录',web=True,
              url=url,clip80=True,affiliations={'0':org},metrics80=metrics,reason='浏览器提供的公开档案，身份与时效待人工核对')
    with app.db.lock:
        if read(app.db.db,'rehearsal72',False) or app.hidden(req) or req['thread'].startswith('side_'):
            raise Problem('请选择正式会话。')
        ident=app.db.new(req)
        app.db.update(ident,'done','本机收录',intent='search',results=[work],answer='已保存公开档案。可查看原页或补查相关出处。')
        if email:
            hit=dict(email=email.lower(),url=url,channel=label,part='手动摘录',title=name,strong=False,score=3,
                     why='用户提交的公开档案地址，待核实',excerpt=name+' · '+email)
            app.db.save_research(ident,dict(state='done',done=1,total=1,calls=0,message='手动摘录'),
               [('0.0',dict(status='review',hits=[hit],calls=0))])
        return dict(id=ident)
