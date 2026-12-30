"""Bounded, read-only adapters. The queue only receives data, never commands."""
import hashlib, imaplib, json, re, ssl, time
from email.parser import BytesParser, BytesHeaderParser
from email.policy import default
from email.utils import getaddresses
from html.parser import HTMLParser
from urllib.parse import urlencode
from mailparser_reply import EmailReplyParser
from .replies import HOSTS
from . import connect7
from .contracts import Problem

def fingerprint(*bits):
    return hashlib.sha256(json.dumps(bits,ensure_ascii=False).encode()).hexdigest()

class Plain(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
        self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('style','script','blockquote','head'):self.skip+=1
        elif tag in ('br','div','p','li','tr'):self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in ('style','script','blockquote','head'):self.skip=max(0,self.skip-1)
    def handle_data(self,s):
        if not self.skip:self.parts.append(s)

def extract(raw):
    try:
        msg=BytesParser(policy=default).parsebytes(raw)
        part=msg.get_body(preferencelist=('plain','html'))
        if part is None or part.get_filename():return ''
        text=part.get_content()[:12000]
        if part.get_content_type()=='text/html':
            view=Plain()
            view.feed(text)
            text=''.join(view.parts)
        text=text.replace('\r','').strip()
        text=re.split(r'(?im)^[ \t]*(?:>|-{2,}\s*(?:原始邮件|原始信息|转发邮件|original message|forwarded message)|(?:发件人|发送时间|寄件者)[：:]|(?:在\s*)?20\d\d[年./-].{0,360}(?:写道|寫道)[：:])',text,1)[0].strip()
        if not text:return ''
        parsed=EmailReplyParser(languages=['zh','en']).read(text[:4000])
        result=parsed.replies[0].body if parsed.replies else ''
        return re.sub(r'\s+',' ',result).strip()[:360]
    except Exception:
        return ''

def suggest(t):
    for key,pat in [('拒绝联系，核实后处理',r'不要再联系|请勿联系|别再联系|退订|unsubscribe|do not contact|remove me'),
                    ('仅本岗位不合适',r'(这个|该|此)(岗位|机会|职位).{0,6}(不|没)|not (?:interested in|a fit for) this (role|position)'),
                    ('建议暂缓跟进',r'暂时不|今年不|先不看|再联系|明年|not (?:now|looking)|reach out later'),
                    ('可能愿意沟通',r'可以聊|有兴趣|约个|happy to (talk|chat)|let.s talk')]:
        if re.search(pat,t,re.I):return key
    return '待人工核对'

def match(h, sent):
    if (str(h.get('Auto-Submitted','no')).lower()!='no' or h.get('List-Id')
            or h.get('X-Autoreply') or h.get('X-Autorespond')
            or str(h.get('Precedence','')).lower() in ('list','bulk','junk')):return
    addrs=getaddresses([str(x) for x in h.get_all('From',[])])
    if len(addrs)!=1:return
    who=addrs[0][1].strip().lower()
    for field in ('In-Reply-To','References'):
        mids=re.findall(r'<[^<>\s]+>',str(h.get(field,'')))
        hits={sent[m] for m in mids if m in sent}
        if hits:
            if len(hits)==1 and next(iter(hits))[1].lower()==who:return next(iter(hits))
            return

def mailbox(port,sent,cursor,body,live):
    if not sent:return [],cursor,False
    if port.service=='gmail-api':return port.scan(sent,cursor,body,live)
    out=[]
    with imaplib.IMAP4_SSL(HOSTS[port.service],993,ssl_context=ssl.create_default_context(),timeout=15) as c:
        c.login(port.sender,port.password)
        status,data=c.select('INBOX',readonly=True)
        if status!='OK':raise OSError()
        count=int(data[0])
        if not count:return [],cursor,False
        validity=str((c.response('UIDVALIDITY')[1] or [None])[0])
        last=cursor.get('uid',0) if cursor.get('valid')==validity and validity!='None' else 0
        fields='(UID BODY.PEEK[HEADER.FIELDS (FROM MESSAGE-ID IN-REPLY-TO REFERENCES AUTO-SUBMITTED LIST-ID X-AUTOREPLY X-AUTORESPOND PRECEDENCE)])'
        if last:
            code,data=c.uid('search',None,'UID',str(last+1)+':*')
            if code!='OK':raise OSError()
            ids=sorted(int(x) for x in data[0].split() if int(x)>last)[:200]
            if not ids:return [],cursor,False
            code,headers=c.uid('fetch',','.join(map(str,ids)),fields)
        else:
            code,headers=c.fetch(f'{max(1,count-199)}:{count}',fields)
        if code!='OK':raise OSError()
        fetched=0
        for item in sorted((x for x in headers if isinstance(x,tuple) and isinstance(x[1],bytes)),
                           key=lambda x:uid_of(x[0])):
            if not live():raise InterruptedError()
            uid=uid_of(item[0])
            if not uid:raise OSError()
            h=BytesHeaderParser(policy=default).parsebytes(item[1])
            hit=match(h,sent)
            if hit:
                if body and fetched>=12:return out,dict(valid=validity,uid=last),True
                key,addr=hit
                summary=''
                if body:
                    code,parts=c.uid('fetch',str(uid),'(BODY.PEEK[]<0.65536>)')
                    if code!='OK':raise OSError()
                    summary=extract(next((x[1] for x in parts if isinstance(x,tuple)),b''))
                    fetched+=1
                mid=str(h.get('Message-ID','')).strip() or validity+'/'+str(uid)
                out.append(dict(id=fingerprint('mail',key,mid),kind='mail',ref=key,who=addr,
                                text=summary,title=suggest(summary)))
            last=max(last,uid)
        return out,dict(valid=validity,uid=last),bool(last and cursor.get('uid') and len(headers)>=200)

def uid_of(info):
    m=re.search(rb'\bUID (\d+)',info)
    return int(m[1]) if m else 0

def mentions(bearer,owner,chat,cursor,live):
    """Lark CLI +chat-messages-list equivalent using the connected user token only."""
    args=dict(container_id_type='chat',container_id=chat,sort_type='ByCreateTimeAsc',
              page_size=50,start_time=str(cursor.get('since',int(time.time())-86400)),
              end_time=str(cursor.get('until',int(time.time()))))
    if cursor.get('page'):args['page_token']=cursor['page']
    out=[]
    for _ in range(3):
        if not live():raise InterruptedError()
        data=connect7.fs('/im/v1/messages?'+urlencode(args),bearer)['data']
        for m in data.get('items',[]):
            if (m.get('deleted') or m.get('chat_id',chat)!=chat or
                not any(a.get('id')==owner for a in m.get('mentions') or [])):continue
            try:text=json.loads(m['body']['content']).get('text','')
            except (KeyError,ValueError,TypeError,AttributeError):text=''
            out.append(dict(id=fingerprint('fs',owner,chat,m['message_id']),kind='fs',ref=chat,
                            who='飞书 · @我',title='群聊提及',text=str(text)[:360] or '非文本消息，请在飞书查看'))
        if not data.get('has_more'):
            return out,dict(since=int(args['end_time'])-2),False
        args['page_token']=data['page_token']
    return out,dict(page=args['page_token'],since=args['start_time'],until=args['end_time']),True
