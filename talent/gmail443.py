"""Gmail via Google desktop OAuth. User supplies a project. Grants are session-only."""
import base64,hashlib,json,re,secrets,threading,time
from email.policy import SMTP,default
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler,HTTPServer
from urllib.request import build_opener,Request
from urllib.error import HTTPError
from urllib.parse import parse_qs,urlsplit,urlencode
from .providers import NoRedirect
from .contracts import Problem
from .mail import message,address

AUTH='https://accounts.google.com/o/oauth2/v2/auth'
TOKEN='https://oauth2.googleapis.com/token'
BASE='https://gmail.googleapis.com/gmail/v1/users/me/'
SCOPES=['https://www.googleapis.com/auth/gmail.send','https://www.googleapis.com/auth/gmail.readonly']
def b64(data):return base64.urlsafe_b64encode(data).decode('ascii').rstrip('=')

def http(url,data=None,access=None,limit=1000000):
    headers={'Accept':'application/json'}
    if access:
        headers['Authorization']='Bearer '+access
    if data is not None:
        if url==TOKEN:
            data=urlencode(data).encode()
            headers['Content-Type']='application/x-www-form-urlencoded'
        else:
            data=json.dumps(data).encode()
            headers['Content-Type']='application/json'
    try:
        with build_opener(NoRedirect()).open(Request(url,data,headers),timeout=15) as response:
            raw=response.read(limit+1)
            if len(raw)>limit:raise Problem('Google 返回内容超出读取上限。')
            obj=json.loads(raw)
            if not isinstance(obj,dict):raise ValueError()
            return obj
    except HTTPError as ex:
        code=ex.code
        ex.close()
        if code in (400,401) and url==TOKEN:raise Problem('Google 授权未通过，请检查桌面应用 JSON 并重新授权。') from None
        if code==401:raise Problem('Google 会话已过期，请重新授权。') from None
        if code==403:raise Problem('Google 拒绝访问，请检查 Gmail API、账号策略和授权范围。') from None
        raise Problem('Google API 请求未完成（HTTP '+str(code)+'）。') from None
    except (OSError,ValueError,TypeError):
        raise Problem('无法确认 Gmail API 请求结果，请检查 HTTPS 443 网络。') from None

class Callback(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        flow=self.server.flow
        u=urlsplit(self.path)
        q=parse_qs(u.query,max_num_fields=30)
        state=q.get('state',[''])[0]
        if (self.headers.get('Host')!=flow.host or u.path!='/oauth2callback' or
                not secrets.compare_digest(state.encode(),flow.state.encode()) or
                flow.end.is_set() or time.monotonic()>=flow.deadline):
            self.send_error(400);return
        code=q.get('code',[''])[0]
        flow.code=code if 0<len(code)<4096 and not q.get('error') else ''
        flow.done=True
        text='已收到 Google 回调。请返回 TalentScholar 点击「完成连接」。' if flow.code else '授权已取消。可以关闭此页。'
        raw=('<!doctype html><meta charset=utf-8><title>TalentScholar</title><h2>'+text+'</h2>').encode()
        self.send_response(200)
        for k,v in {'Content-Type':'text/html; charset=utf-8','Content-Length':str(len(raw)),
                    'Cache-Control':'no-store','Referrer-Policy':'no-referrer',
                    'Content-Security-Policy':"default-src 'none'; frame-ancestors 'none'"}.items():self.send_header(k,v)
        self.end_headers()
        self.wfile.write(raw)

class Local(HTTPServer):
    def get_request(self):
        sock,addr=super().get_request()
        sock.settimeout(3)
        return sock,addr
    def handle_error(self,*args):pass

class Flow:
    def __init__(self,d):
        self.sender=address(d.get('sender','').strip().lower())
        cid=d.get('client','')
        secret=d.get('secret','')
        if not re.fullmatch('[A-Za-z0-9_-]{3,200}[.]apps[.]googleusercontent[.]com',cid) or not re.fullmatch('[A-Za-z0-9_~.-]{5,220}',secret):
            raise Problem('请选择 Google Cloud 下载的桌面应用 OAuth JSON。')
        self.config=dict(client_id=cid,client_secret=secret)
        self.state=secrets.token_urlsafe(32)
        self.verifier=secrets.token_urlsafe(60)
        self.code=''
        self.done=False
        self.end=threading.Event()
        self.deadline=time.monotonic()+300
        try:self.server=Local(('127.0.0.1',0),Callback)
        except OSError:raise Problem('无法启动本机授权回调，请检查本机网络策略。') from None
        self.host='127.0.0.1:'+str(self.server.server_port)
        self.redirect='http://'+self.host+'/oauth2callback'
        self.server.flow=self
        self.server.timeout=.25
        threading.Thread(target=self.listen,daemon=True).start()
    def url(self):
        return AUTH+'?'+urlencode(dict(client_id=self.config['client_id'],redirect_uri=self.redirect,
            response_type='code',scope=' '.join(SCOPES),access_type='online',prompt='select_account consent',
            state=self.state,code_challenge=b64(hashlib.sha256(self.verifier.encode()).digest()),code_challenge_method='S256'))
    def listen(self):
        with self.server:
            while not self.done and not self.end.is_set() and time.monotonic()<self.deadline:
                self.server.handle_request()
    def close(self):
        self.end.set()
        self.code=''
        self.config={}
        self.verifier=''
    def finish(self):
        if self.end.is_set() or time.monotonic()>=self.deadline:raise Problem('授权已超时，请重新开始。')
        if not self.done:raise Problem('尚未收到授权，请先在浏览器完成 Google 登录。')
        if not self.code:raise Problem('授权未完成，请重新开始。')
        try:
            r=http(TOKEN,dict(self.config,code=self.code,redirect_uri=self.redirect,code_verifier=self.verifier,
                              grant_type='authorization_code'))
            return GooglePort(self.sender,r)
        finally:self.close()

class GooglePort:
    service='gmail-api'
    def __init__(self,sender,grant):
        self.sender=sender
        self._token=grant.get('access_token','')
        if not self._token or not set(SCOPES).issubset(set(grant.get('scope','').split())):
            raise Problem('需要同时允许发送和只读访问邮箱，请重新授权。')
        self.expiry=time.monotonic()+int(grant.get('expires_in',3600))-15
        self.check()
    def disconnect(self):
        self._token=''
        self.expiry=0
    def request(self,path,data=None,limit=1000000):
        if time.monotonic()>=self.expiry:raise Problem('Google 临时授权已到期，请重新连接。')
        token=self._token
        if not token:raise Problem('Google 连接已断开。')
        return http(BASE+path,data,token,limit)
    def check(self):
        if self.request('profile').get('emailAddress','').lower()!=self.sender:
            raise Problem('Google 返回的邮箱与填写地址不同。请使用本人主邮箱地址重新授权。')
        self.request('messages?labelIds=INBOX&maxResults=1&fields=resultSizeEstimate')
        return dict(at=time.time(),smtp=True,imap=True,api=True,seconds=max(0,int(self.expiry-time.monotonic())))
    def deliver(self,recipient,subject,body,mid=None):
        draft=message(self.sender,recipient,subject,body)
        if mid:draft.replace_header('Message-ID',mid)
        r=self.request('messages/send',{'raw':b64(draft.as_bytes(policy=SMTP))})
        if not r.get('id'):raise Problem('未确认 Gmail 接收，请核对已发送邮件。')
    def received(self,mid):
        q=urlencode(dict(labelIds='INBOX',q='rfc822msgid:'+mid.strip('<>'),maxResults=1))
        return bool(self.request('messages?'+q).get('messages'))
    def scan(self,sent,cursor,body,live):
        from .inbound90 import match,extract,suggest,fingerprint
        # Use a bounded recent inbox window. Never fetch bodies for unrelated senders.
        known=list(cursor.get('ids',[]))[:200]
        done=set(known)
        listing=self.request('messages?labelIds=INBOX&maxResults=200&fields=messages(id)').get('messages',[])
        ids=[v['id'] for v in listing if re.fullmatch('[A-Za-z0-9_-]{1,160}',v.get('id',''))]
        rows=[]
        count=bodies=0
        more=False
        fields=['From','Message-ID','In-Reply-To','References','Auto-Submitted','List-ID','X-Autoreply','X-Autorespond','Precedence']
        params=urlencode({'format':'metadata','metadataHeaders':fields},doseq=True)
        for mid in ids:
            if mid in done:continue
            if not live():raise InterruptedError()
            if count>=40 or bodies>=12:
                more=True;break
            uri='messages/'+mid
            data=self.request(uri+'?'+params)
            count+=1
            h=EmailMessage(policy=default)
            for x in data.get('payload',{}).get('headers',[]):
                key=x.get('name','')
                if key.lower() not in [k.lower() for k in fields]:continue
                try:h[key]=re.sub(r'[\r\n]+',' ',x['value'])
                except (ValueError,KeyError):break
            else:
                hit=match(h,sent)
                if hit:
                    key,addr=hit
                    summary=''
                    if body and live() and int(data.get('sizeEstimate',0))<400000:
                        raw=self.request(uri+'?format=raw&fields=raw').get('raw','')
                        summary=extract(base64.urlsafe_b64decode(raw+'===')[:65536])
                        bodies+=1
                    rows.append(dict(id=fingerprint('mail',key,str(h.get('Message-ID') or mid).strip()),
                              kind='mail',ref=key,who=addr,text=summary,title=suggest(summary)))
            done.add(mid)
        return rows,dict(ids=[x for x in ids if x in done]),more
