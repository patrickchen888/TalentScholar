"""Local paper contacts. Matching adapted from GROBID ClassicAuthorEmailAssigner
and EmailSanitizer (Copyright 2008–2026 GROBID contributors, Apache-2.0).
Modified for TalentScholar: explicit addresses only, unique exact variants, no edit-distance
guessing or default author. See docs/GROBID-LICENSE.md.
"""
import base64
import http.client
import re
import secrets
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from .contracts import Problem
from .discovery import norm,normalize_text,MAIL,GENERIC,RESTRICTED,plausible
from .imports import emails

MAX=12*1024*1024
XML_MAX=1500000
BLOCK=GENERIC|set("firstname lastname publication theses thesis feedback journal editorial editor help subscriptions permissions publisher office copyright privacy".split())

def addresses(value):
    if RESTRICTED.search(value):return []
    value=unquote(value).replace('\u200b','').replace('\u00ad','').replace('＠','@')
    value=re.sub(r'([a-zA-Z0-9_+.-])\s*@\s*([a-zA-Z0-9])',r'\1@\2',value)
    value=normalize_text(re.sub(r'\{([^{}@\n]{1,220})\}\s*@',lambda m:'{'+re.sub('[;|，；]',',',m[1])+'}@',value))
    out=[]
    for m in MAIL.finditer(value):
        a=m[1].casefold()
        if not list(emails(a)) or a in out:continue
        local,domain=a.split('@')
        if not plausible(domain) or norm(local) in BLOCK or domain!='trial.invalid' and domain.endswith(('.invalid','.test','.example','.svg','.png','.jpg')):continue
        if domain in ('example.com','example.org','example.net'):continue
        out.append(a)
        if len(out)>=100:break
    return out

def variants(name):
    words=[norm(x) for x in name.split() if norm(x)]
    if len(words)<2:return {norm(name)} if len(norm(name))>=4 else set()
    first,last=words[0],words[-1]
    return {s for s in (norm(name),last+first,first+last,first[0]+last,first+last[0],
            last+first[0],''.join(w[0] for w in words[:-1])+last) if len(s)>=4}

def associate(names,values):
    keys=[variants(name) for name in names]
    pairs=[]
    for a in values:
        local=norm(a.split('@')[0]).rstrip('0123456789')
        winners=[i for i,k in enumerate(keys) if local in k]
        if len(winners)==1:pairs.append((winners[0],a))
    return pairs

def content(node):
    return ' '.join(' '.join(node.itertext()).split())[:350] if node is not None else ''

def parse_tei(raw):
    if not 0<len(raw)<=XML_MAX or b'\0' in raw or re.search(br'<!\s*(DOCTYPE|ENTITY)',raw,re.I):
        raise Problem('只支持不含外部声明的 UTF-8 TEI 文件，最大 1.5 MB。')
    try:root=ET.fromstring(raw)
    except (ET.ParseError,ValueError,LookupError):raise Problem('请检查 GROBID 返回的 TEI XML。') from None
    head=root.find('.//{*}teiHeader')
    if head is None:raise Problem('文件中没有 TEI 论文头。')
    section=head.find('.//{*}sourceDesc/{*}biblStruct/{*}analytic')
    if section is None:section=head.find('.//{*}titleStmt')
    if section is None:raise Problem('论文署名信息为空。')
    title=content(section.find('{*}title')) or content(head.find('.//{*}titleStmt/{*}title'))
    if RESTRICTED.search(content(section)):raise Problem('文档含有请勿联系声明。')
    doi=next((content(e) for e in head.findall('.//{*}idno') if e.get('type','').lower()=='doi'),'')
    url='https://doi.org/'+doi if re.fullmatch(r'10\.\d{4,9}/[-._;()/:a-zA-Z0-9]{1,180}',doi) else ''
    pairs=[]
    for i,a in enumerate(section.findall('{*}author')[:150]):
        person=a.find('{*}persName')
        if person is None:continue
        given=[content(t) for t in person.findall('{*}forename')+person.findall('{*}surname')]
        name=' '.join(filter(None,given)) or content(person)
        if not name or '@' in name or len(name)>120:continue
        orgs=a.findall('.//{*}orgName')
        org=next((content(e) for e in orgs if e.get('type')=='institution'),content(orgs[0]) if orgs else '')
        for tag in a.findall('.//{*}email'):
            values=addresses(content(tag))
            if len(values)>1 and not all(norm(v.split('@')[0]).rstrip('0123456789') in variants(name) for v in values):
                continue
            for addr in values:pairs.append((i,name,addr,org,'TEI 署名下的邮箱，需核对原文'))
    return title,url,pairs

def service(pdf=None):
    conn=http.client.HTTPConnection('127.0.0.1',8070,timeout=3 if pdf is None else 35)
    try:
        if pdf is None:conn.request('GET','/api/isalive')
        else:
            if not pdf.startswith(b'%PDF-') or len(pdf)>MAX:raise Problem('请选择 12 MB 以内的 PDF。')
            b='TalentScholar'+secrets.token_hex(16)
            body=b''
            for key,value in [('consolidateHeader','0'),('consolidateCitations','0'),('consolidateFunders','0')]:
                body+=f'--{b}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
            body+=(f'--{b}\r\nContent-Disposition: form-data; name="input"; filename="paper.pdf"\r\nContent-Type: application/pdf\r\n\r\n'.encode()
                   +pdf+f'\r\n--{b}--\r\n'.encode())
            conn.request('POST','/api/processHeaderDocument',body,{'Content-Type':'multipart/form-data; boundary='+b,'Accept':'application/xml'})
        resp=conn.getresponse()
        if resp.status==204:raise Problem('未能读出论文头，扫描件请改用粘贴署名。')
        if resp.status!=200:raise Problem('本机 GROBID 返回非正常状态，请检查服务或文件。')
        data=resp.read(XML_MAX+1)
        if pdf is None:
            if data.strip().lower()!=b'true':raise Problem('端口 8070 未返回 GROBID 就绪信号。')
            return True
        return parse_tei(data)
    except (OSError,http.client.HTTPException):
        raise Problem('本机 GROBID 不可用或超时。请先启动服务，或改用粘贴署名 / TEI。') from None
    finally:conn.close()

def extract(d):
    mode=d.get('kind')
    channel='GROBID'
    if mode in ('pdf','tei'):
        try:raw=base64.b64decode(d['file'],validate=True)
        except (ValueError,TypeError,KeyError):raise Problem('文件读取失败。') from None
        if mode=='pdf':
            if not raw.startswith(b'%PDF-') or len(raw)>MAX:raise Problem('请选择 12 MB 以内的 PDF。')
            service()
            title,url,pairs=service(raw)
        else:title,url,pairs=parse_tei(raw)
    elif mode=='paste':
        channel='署名区'
        title=' '.join(d.get('title','').split())
        url=d.get('url','').strip()
        if url and not re.fullmatch(r'https://[a-z0-9.-]+/[^\s<>"\\]{1,450}',url,re.I):
            raise Problem('来源链接请使用完整的 HTTPS 网址，或留空。')
        names=[v.strip() for v in re.split(r'[\n;,，、；]',d.get('authors','')) if v.strip()]
        text=d.get('text','')
        if not 1<=len(names)<=150 or any('@' in v or len(v)>100 for v in names) or not 1<=len(text)<=30000:
            raise Problem('请填写作者列表和原始署名区文本。')
        pairs=[(i,names[i],v,'','署名区已列出该地址，账号与唯一姓名变体对应') for i,v in associate(names,addresses(text))]
    else:raise Problem('不支持此论文格式。')
    if not title or len(title)>350:raise Problem('请提供可核实的论文标题。')
    records={};conflicts=set()
    for i,name,addr,org,why in pairs:
        if addr in records and records[addr]['ref']!=str(i):conflicts.add(addr)
        records[addr]=dict(ref=str(i),name=name,org=org[:160],position='',email=addr,sheet=channel,
                           title=title,channel=channel,paper=url,why=why)
    if not records:raise Problem('没有找到可明确关联到作者的邮箱。可直接导入已核实的名单。')
    if len(records)>150:raise Problem('单篇最多 150 个地址。')
    return records,conflicts,dict(total=len(pairs),repeats=len(pairs)-len(records),skipped=0,sheets=[])

def deep_hits(work,index,page,parsed,pdf_url):
    names=work['authors']
    name=names[index]
    out={}
    def add(email,channel,url,reason):
        out[email]=dict(email=email,channel=channel,url=url,why=reason,part='论文署名',strong=False,
            score=5,title=work['title'],excerpt=name+' · '+email+' · 请核验作者及地址')
    if page:
        front=re.split(r'\babstract\b|摘要',page['content'][:3200],flags=re.I)[0]
        if norm(name) in norm(front) and not RESTRICTED.search(page['content']):
            for i,a in associate(names,addresses(front)):
                if i==index:add(a,'署名区',page['url'],'论文首页署名与邮箱账号唯一对应')
    if isinstance(parsed,dict):
        text=parsed['front']
        if norm(work['title']) in norm(text[:2400]):
            for hit in deep_hits(work,index,dict(content=text,url=pdf_url),None,''):
                hit['channel']='pypdf'
                out.setdefault(hit['email'],hit)
    elif parsed:
        title,_,pairs=parsed
        if norm(title)==norm(work['title']) and sum(norm(x)==norm(name) for x in names)==1:
            owners={}
            for i,n,a,_,_ in pairs:owners.setdefault(a,set()).add(i)
            for i,n,a,_,why in pairs:
                if norm(n)==norm(name) and len(owners[a])==1:add(a,'GROBID',pdf_url,why)
    return list(out.values())[:8]

