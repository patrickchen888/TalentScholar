"""Combine paper indexes and extract public, explicitly printed author contacts."""
from html.parser import HTMLParser
import re
import time
import http.client
import threading
from urllib.request import Request,build_opener
from .providers import NoRedirect,Crossref
from .arxiv import Arxiv
from .contracts import Problem
from .discovery import norm

class Fusion:
    def __init__(self):
        self.sources=[('arXiv',Arxiv()),('Crossref',Crossref())]
        self.notes=[]

    def search(self,query,options):
        lists=[]
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=3) as pool:
            pending=[(label,pool.submit(source.search,query,options)) for label,source in self.sources
                     if not (options.get('journal') and label=='arXiv')]
            for label,future in pending:
                try:
                    results=future.result()
                    lists.append(results)
                    self.notes.append(label+' '+str(len(results))+' 条')
                except Problem as ex:
                    self.notes.append(label+' · '+str(ex))
                except Exception:
                    self.notes.append(label+' · 返回格式异常')
        if not lists:
            raise Problem(' / '.join(self.notes))
        merged={}
        for i in range(max(map(len,lists))):
            for rows in lists:
                if i>=len(rows):continue
                r=rows[i]
                k=norm(r['title'])
                if k not in merged:
                    merged[k]=r
                else:
                    prev=merged[k]
                    best=r if (not prev['authors'] and r['authors']) or r.get('authorIds') and not prev.get('authorIds') else prev
                    docs=list(dict.fromkeys(prev.get('pdfs',[])+r.get('pdfs',[])))
                    for source in [prev,r]:
                        if re.fullmatch(r'https://arxiv\.org/abs/\d{4}\.\d{4,5}(?:v\d+)?',source['url']):
                            docs.append(re.sub(r'v\d+$','',source['url'].replace('/abs/','/pdf/')))
                    merged[k]=dict(best,pdfs=list(dict.fromkeys(docs))) if docs else best
        return list(merged.values())[:60]

class PublicText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.words=[]
        self.links=[]
        self.anchor=None
        self.skip=0

    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','svg','math'):
            self.skip+=1
        href=dict(attrs).get('href') or ''
        if not self.skip and tag=='a' and href and len(self.links)<160:
            meta=dict(attrs)
            self.anchor=(href,len(self.words),meta.get('aria-label') or meta.get('title') or '')
        if not self.skip and href.lower().startswith('mailto:'):
            from urllib.parse import unquote
            self.words.append(unquote(href[7:].split('?')[0])[:260])

    def handle_endtag(self,tag):
        if tag=='a' and self.anchor:
            href,start,label=self.anchor
            self.anchor=None
            self.links.append((href,(' '.join(self.words[start:]).strip() or label)[:120]))
        if self.skip and tag in ('script','style','svg','math'):
            self.skip-=1

    def handle_data(self,text):
        if not self.skip:
            self.words.append(text)

_guard=threading.Lock()
_last=0.

def paper_page(work,cache,stop):
    global _last
    m=re.fullmatch(r'https://arxiv\.org/abs/(\d{4}\.\d{4,5}(?:v\d+)?)',work.get('arxiv') or work.get('url',''))
    if not m:return None
    url='https://arxiv.org/html/'+m[1]
    with _guard:
        if url in cache:return cache[url]
        if stop.wait(max(0,_last+3.2-time.monotonic())):return None
        cache[url]=None
        try:
            req=Request(url,headers={'User-Agent':'TalentScholar/1.0.0-rc.4','Accept':'text/html'})
            with build_opener(NoRedirect()).open(req,timeout=12) as f:
                if f.headers.get_content_type()!='text/html':return None
                raw=f.read(450000)
            parser=PublicText()
            parser.feed(raw.decode('utf8','ignore'))
            text=' '.join(parser.words)[:26000]
            if ('@' in text or parser.links) and norm(work['title'])[:28] in norm(text):
                cache[url]=dict(title=work['title']+' | arXiv',content=text,url=url,links=parser.links)
        except (Problem,OSError,ValueError,EOFError):
            pass
        finally:
            _last=time.monotonic()
        return cache[url]

def paper_pdf(work,cache,stop,progress):
    """Never follow paper-supplied URLs. Bounded public paper hosts."""
    global _last
    from . import papers
    m=re.fullmatch(r'https://(?:arxiv\.org/(?:abs|pdf)/|doi\.org/10\.48550/arxiv\.)(\d{4}\.\d{4,5}(?:v\d+)?)(?:\.pdf)?',work.get('url',''),re.I)
    if not m:
        url=next((s for s in work.get('pdfs',[]) if re.fullmatch(
            r'https://(?:arxiv\.org|aclanthology\.org|proceedings\.mlr\.press|openaccess\.thecvf\.com|www\.usenix\.org|proceedings\.mlsys\.org|papers\.nips\.cc|proceedings\.neurips\.cc)/[A-Za-z0-9._~%/+:-]+(?:\.pdf|/pdf/\d{4}\.\d{4,5})',s)),None)
        if not url:return None,''
    else:url='https://arxiv.org/pdf/'+m[1]
    if url in cache:return cache[url],url
    if stop.is_set() or len(cache)>=progress.get('pdfLimit',8) or progress.get('pdfOffline') and not progress.get('fallback'):return None,''
    if not cache and not progress.get('pdfOffline'):
        try:papers.service()
        except Problem:
            progress['pdfOffline']=True
            if not progress.get('fallback'):return None,''
    cache[url]=None
    progress['pdfRequests']=len(cache)
    try:
        with _guard:
            if stop.wait(max(0,_last+3.2-time.monotonic())):return None,''
            req=Request(url,headers={'User-Agent':'TalentScholar/1.0.0-rc.4','Accept':'application/pdf'})
            try:
                with build_opener(NoRedirect()).open(req,timeout=15) as f:
                    raw=f.read(papers.MAX+1)
            finally:_last=time.monotonic()
        if not stop.is_set():
            try:
                if progress.get('pdfOffline'):raise Problem('GROBID 未连接')
                cache[url]=papers.service(raw)
            except Problem:
                from .pdf_text import read
                if not progress.get('fallback'):raise
                cache[url]={'front':read(raw)}
                progress['textPDF']=progress.get('textPDF',0)+1
            progress['pdfParsed']=progress.get('pdfParsed',0)+1
    except (OSError,ValueError,EOFError,Problem,http.client.HTTPException):
        progress['pdfFailed']=progress.get('pdfFailed',0)+1
    return cache[url],url
