"""Explicit, serialized metadata retrieval. Never fetches arbitrary URLs or PDFs."""
import datetime as dt
import re
import threading
import time
import urllib.parse
from xml.etree import ElementTree as ET
from .contracts import Problem
from .providers import clean,dates,request

_LOCK=threading.Lock()
_next_request=0.0
ENDPOINT='https://export.arxiv.org/api/query?'
ATOM='{http://www.w3.org/2005/Atom}'

def endpoint(query,period):
    words=list(dict.fromkeys(w for w in re.findall(r'[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*',query)
                             if w.lower() not in ('and','or','of','for','the','in','on','arxiv')))[:5]
    if not words:
        raise Problem('arXiv 需要英文研究关键词，请补充英文术语。')
    expr=' AND '.join('all:'+w for w in words)
    start,end=dates(period)
    if start:
        def utc(day,h,m):
            t=dt.datetime.combine(day,dt.time(h,m))-dt.timedelta(hours=8)
            return t.strftime('%Y%m%d%H%M')
        expr+=f' AND submittedDate:[{utc(start,0,0)} TO {utc(end,23,59)}]'
    return ENDPOINT+urllib.parse.urlencode(dict(search_query=expr,start=0,max_results=15,
                            sortBy='submittedDate' if start else 'relevance',sortOrder='descending'))

def parse(raw):
    try:
        text=raw.decode('utf-8-sig')
        if '<!DOCTYPE' in text or '<!ENTITY' in text:
            raise ValueError()
        root=ET.fromstring(text)
        if root.tag!=ATOM+'feed':
            raise ValueError()
    except (ET.ParseError,ValueError):
        raise Problem('arXiv 元数据不可读，请稍后重试。') from None
    seen=set()
    results=[]
    for item in root.findall(ATOM+'entry')[:15]:
        title=clean(item.findtext(ATOM+'title'))
        if title.lower()=='error':
            raise Problem('arXiv 拒绝了本次查询，请精简关键词。')
        m=re.fullmatch(r'https?://arxiv\.org/abs/(\d{4}\.\d{4,5})(v\d+)?',clean(item.findtext(ATOM+'id')))
        if not m or not title or m[1] in seen:
            continue
        seen.add(m[1])
        nodes=[a for a in item.findall(ATOM+'author')[:120] if clean(a.findtext(ATOM+'name'),120)]
        authors=[clean(a.findtext(ATOM+'name'),120) for a in nodes]
        aff={str(i):clean(a.findtext('{http://arxiv.org/schemas/atom}affiliation'),160) for i,a in enumerate(nodes)}
        results.append(dict(title=title,authors=[a for a in authors if a],url='https://arxiv.org/abs/'+m[1]+(m[2] or ''),
            affiliations=aff,date=clean(item.findtext(ATOM+'published'),10),venue='arXiv · 预印本',note=clean(item.findtext(ATOM+'summary'),400)))
    return results

class Arxiv:
    def search(self,query,options):
        global _next_request
        target=endpoint(query,options['period'])
        if options.get('latest'):target=target.replace('sortBy=relevance','sortBy=submittedDate')
        with _LOCK:
            if options.get('wait'):time.sleep(max(0,_next_request-time.monotonic()))
            if time.monotonic()<_next_request:
                raise Problem('arXiv 检索间隔过短，请稍后重新提交。')
            try:
                raw=request(target)
            finally:
                _next_request=time.monotonic()+3.1
        return parse(raw)
