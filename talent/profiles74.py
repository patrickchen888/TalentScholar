"""One public link from a named researcher. A link by itself never creates an address."""
import re
from urllib.parse import urljoin,urlsplit
from .discovery import norm,RESTRICTED

SCHOOL=('.edu','.edu.cn','.ac.uk','.edu.sg','.edu.hk','.ac.jp','.ac.kr','.edu.au','.ac.nz','.github.io')
HOMEPAGE=re.compile(r'\b(?:homepage|home page|personal (?:site|website|page)|website|profile|github|faculty|about me|publications|contact)\b|个人主页|个人网站|联系方式',re.I)

def kind(url):
    if not isinstance(url,str) or len(url)>1000 or not url.isascii() or re.search(r'[\s\\@<>]',url):return ''
    try:
        p=urlsplit(url)
        host=p.hostname or ''
        if p.scheme!='https' or p.port not in (None,443) or not re.fullmatch('[a-z0-9.-]+',host):return ''
    except ValueError:return ''
    if p.query:
        if host=='scholar.google.com' and p.path=='/citations' and re.fullmatch(r'user=[\w-]+(?:&hl=[\w-]+)?',p.query):
            return 'Google Scholar'
        return ''
    if re.search(r'(?i)(?:^|/)(?:share|sharing|login|logout|signin|oauth|auth|account|delete|unsubscribe)(?:/|$)',p.path):return ''
    if host in ('www.linkedin.com','linkedin.com') and re.fullmatch('/in/[A-Za-z0-9_.%-]+/?',p.path):return 'LinkedIn'
    if host=='orcid.org' and re.fullmatch(r'/(?:\d{4}-){3}\d{3}[\dX]',p.path):return 'ORCID'
    if host=='github.com' and re.fullmatch(r'/[A-Za-z0-9][\w-]{0,38}/?',p.path):return 'GitHub'
    if host=='dl.acm.org' and p.path.startswith('/profile/'):return 'ACM 作者档案'
    if host.endswith(SCHOOL):return '研究主页' if host.endswith('.github.io') else '机构页面'
    return ''

def destinations(item,name):
    # On a paper page accept only a link labelled with this author. On a profile
    # page also accept clearly labelled homepage links, never generic share icons.
    text=item.get('content') or ''
    if not isinstance(text,str) or RESTRICTED.search(text):return
    target=norm(name)
    if len(target)<4:return
    heading=norm(re.split(r'\s+[|–—·-]\s+|[|｜]',item.get('title') or '')[0])
    own=heading==target and target in norm(text[:2500])
    anchors=list(item.get('links',[])[:160]) if isinstance(item.get('links'),list) else []
    anchors.extend((url,caption) for caption,url in re.findall(r'\[([^\]\n]{1,90})\]\((https://[^\s)]+)\)',text[:25000])[:32])
    for pair in anchors:
        if not isinstance(pair,(list,tuple)) or len(pair)!=2:continue
        raw,label=pair
        if not isinstance(label,str) or not isinstance(raw,str):continue
        if norm(label)!=target and not (own and HOMEPAGE.search(label)):continue
        try:url=urljoin(item.get('url') or '',raw).split('#')[0]
        except ValueError:continue
        label=kind(url)
        if label and url!=item.get('url'):yield url,label

def follow(pages,name,load,stop,pointers):
    visited=set()
    for page in pages:
        for url,label in destinations(page,name):
            if stop.is_set():return
            pointers[url]=label+' · 署名页链接'
            if label not in ('机构页面','研究主页','GitHub') or url in visited or len(visited)>=2:continue
            visited.add(url)
            result=load(dict(url=url,title=''))
            if result.get('content'):yield result
