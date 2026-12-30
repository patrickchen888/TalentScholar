"""Local connection tests. Feishu device authorization mirrors the protocol in Lark CLI."""
import socket,base64,json,ssl,imaplib,smtplib,time,re,secrets
from urllib.request import Request,build_opener
from urllib.parse import urlencode,urlsplit
from urllib.error import HTTPError
from .providers import NoRedirect
from .replies import HOSTS
from .contracts import Problem
from .mail import SMTPPort,diagnostic
from .vault import valid
from email.utils import make_msgid

def _mail_reason(exc,phase):
    # Never display the raw provider response, user name or password.
    if isinstance(exc,ssl.SSLCertVerificationError):return '证书验证失败，请检查电脑时间与网络证书'
    if isinstance(exc,ssl.SSLError):return '安全连接失败，请检查网络'
    if isinstance(exc,socket.gaierror):return '邮箱服务器域名解析失败'
    if isinstance(exc,TimeoutError):return phase+'超时，请检查网络'
    if isinstance(exc,ConnectionError):return '连接被拒绝或中断，请检查网络'
    if isinstance(exc,smtplib.SMTPAuthenticationError):
        if exc.smtp_code==535:return 'Google 拒绝登录（535），请核对账号与应用专用密码'
        if exc.smtp_code==534:return 'Google 要求验证账号（534），请查看账号安全提示'
        if 400<=exc.smtp_code<500:return 'Google 暂时拒绝登录，请稍后再试'
        return '发件登录被拒绝，请检查账号安全提示'
    if isinstance(exc,smtplib.SMTPNotSupportedError):return '服务器未提供必要的安全服务'
    if isinstance(exc,imaplib.IMAP4.abort):return '服务器中断连接'
    if isinstance(exc,imaplib.IMAP4.error) and phase=='登录':return '收件登录未通过，请检查账号和授权'
    if isinstance(exc,smtplib.SMTPServerDisconnected):return '服务器中断连接'
    if isinstance(exc,(TypeError,ValueError,AttributeError,KeyError,RuntimeError,OverflowError)):return phase+'异常 '+diagnostic(exc)
    return phase+'失败 '+diagnostic(exc)

def _gmail_check(port):
    status=dict(at=time.time(),smtp=False,imap=False)
    for key in ('smtp','imap'):
        phase='连接'
        attempts=[]
        try:
            if key=='smtp':
                with port.open_smtp(8,attempts) as s:
                    status['smtp_port']=port.gmail_smtp
                    phase='登录'
                    s.login(port.sender,port.password)
                    status[key]=True
            else:
                with imaplib.IMAP4_SSL(HOSTS[port.service],993,ssl_context=ssl.create_default_context(),timeout=12) as c:
                    phase='登录'
                    c.login(port.sender,port.password)
                    phase='读取收件箱'
                    status[key]=c.select('INBOX',readonly=True)[0]=='OK'
            status[key+'_reason']='通过' if status[key] else '收件箱不可读'
        except Exception as exc:
            if key=='smtp' and phase=='连接' and attempts:
                status['smtp_reason']=' / '.join(str(n)+' '+_mail_reason(e,phase) for n,e in attempts)
            else:
                status[key+'_reason']='通过' if status[key] else _mail_reason(exc,phase)
        finally:
            attempts.clear()
    return status

def check(port):
    if port.service=='gmail-api':return port.check()
    if port.service=='gmail':return _gmail_check(port)
    status=dict(at=time.time(),smtp=False,imap=False)
    try:
        with port.open_smtp(12) as s:
            s.login(port.sender,port.password)
            status['smtp']=True
    except (OSError,smtplib.SMTPException):pass
    try:
        with imaplib.IMAP4_SSL(HOSTS[port.service],993,ssl_context=ssl.create_default_context(),timeout=12) as c:
            c.login(port.sender,port.password)
            status['imap']=c.select('INBOX',readonly=True)[0]=='OK'
    except (OSError,imaplib.IMAP4.error):pass
    return status

def probe_gmail():
    from concurrent.futures import ThreadPoolExecutor
    from .mail import gmail_open
    def probe(number):
        try:
            if number==993:
                c=imaplib.IMAP4_SSL(HOSTS['gmail'],993,ssl_context=ssl.create_default_context(),timeout=7)
                try:return '通过'
                finally:c.shutdown()
            c=gmail_open(number,7)
            try:
                if c.ehlo()[0]!=250 or not c.has_extn('auth'):return '未提供登录服务'
                return '通过'
            finally:c.close()
        except Exception as exc:return _mail_reason(exc,'连接')
    ports=(587,465,993)
    with ThreadPoolExecutor(3) as executor:
        return dict(results=dict(zip(map(str,ports),executor.map(probe,ports))))

def self_test(port,mid=None):
    if not port:raise Problem('请先绑定发件邮箱。')
    sending=not mid
    try:
        if not mid:
            mid=make_msgid(domain=port.sender.split('@')[-1])
            port.deliver(port.sender,'TalentScholar · 本人邮箱测试','这是您主动发送的单封测试邮件。无需回复。',mid=mid)
            return mid
        if port.service=='gmail-api':return port.received(mid)
        with imaplib.IMAP4_SSL(HOSTS[port.service],993,ssl_context=ssl.create_default_context(),timeout=15) as c:
            c.login(port.sender,port.password)
            if c.select('INBOX',readonly=True)[0]!='OK':raise Problem('收件箱不可读。')
            code,rows=c.uid('search',None,'HEADER','Message-ID','"'+mid+'"')
            return bool(code=='OK' and rows and rows[0])
    except Problem:raise
    except Exception as exc:
        raise Problem(('收件检查失败。' if mid and not sending else '测试结果未知。请核对收发件箱，不会自动重发。')+_mail_reason(exc,'测试')) from None

def fs(path,token='',data=None,form=False):
    root='https://accounts.feishu.cn' if path.startswith('/oauth/') else 'https://open.feishu.cn/open-apis'
    headers={'Content-Type':'application/x-www-form-urlencoded' if form else 'application/json'}
    if token:headers['Authorization']=token
    raw=None if data is None else (urlencode(data) if form else json.dumps(data)).encode()
    try:
        try:resp=build_opener(NoRedirect()).open(Request(root+path,raw,headers),timeout=15)
        except HTTPError as e:resp=e
        with resp:
            doc=json.loads(resp.read(1500000))
            if doc.get('error') in ('authorization_pending','slow_down'):raise Problem('待授权，请完成飞书确认，稍后再检查。')
            if resp.status!=200 or doc.get('code',0) or doc.get('error'):
                raise Problem('飞书拒绝请求，请检查应用权限、授权状态与租户配置。')
            return doc
    except (OSError,ValueError,AttributeError):
        raise Problem('飞书响应异常。若正在发卡请先检查消息，不自动重试。') from None

class Feishu:
    def __init__(self):
        self.im=False
        self.auth=None
        self.user={}
        self.expiry=0
        self.preview=None
        self.pending=None

    def status(self):
        if self.user and time.time()>=self.expiry:
            self.__init__()
        return dict(im=self.im,name=self.user.get('name',''),tenant=self.user.get('tenant_key',''),until=self.expiry)

    def call(self,d,store):
        op=d['op']
        if op=='clear':
            self.__init__()
            return dict(ok=True)
        if op=='link':
            cid=d['client'];secret=d['secret']
            if not re.fullmatch(r'cli_[a-zA-Z0-9]{5,64}',cid) or not valid(secret):raise Problem('请检查 App ID / App Secret。')
            self.__init__()
            self.im=d.get('im') is True
            scope='docx:document:readonly'+(' im:message.group_msg:get_as_user' if self.im else '')
            data=fs('/oauth/v1/device_authorization','Basic '+base64.b64encode((cid+':'+secret).encode()).decode(),
                    dict(client_id=cid,scope=scope),True)
            link=data.get('verification_uri_complete') or data.get('verification_uri','')
            u=urlsplit(link)
            if u.scheme!='https' or not (u.hostname or '').endswith('.feishu.cn') or u.username:raise Problem('飞书授权页面异常。')
            self.pending=(cid,secret,data['device_code'],time.time()+int(data.get('expires_in',240)))
            return dict(link=link,code=data.get('user_code',''))
        if op=='finish':
            if not self.pending or self.pending[3]<time.time():raise Problem('请重新开始授权。')
            cid,secret,code,_=self.pending
            token=fs('/authen/v2/oauth/token',data=dict(client_id=cid,client_secret=secret,device_code=code,
                  grant_type='urn:ietf:params:oauth:grant-type:device_code'),form=True)
            bearer='Bearer '+token['access_token']
            user=fs('/authen/v1/user_info',bearer)['data']
            if not user.get('open_id'):raise Problem('无法确认本人身份。')
            self.auth=(cid,secret,bearer)
            self.expiry=time.time()+int(token.get('expires_in',3600))-30
            self.user=user; self.pending=None
            return self.status()
        if not self.status()['name']:raise Problem('请先完成飞书授权。')
        cid,secret,bearer=self.auth
        if op=='doc':
            if not re.fullmatch('[a-zA-Z0-9_-]{6,100}',d['id']):raise Problem('请填写文档 ID。')
            text=fs('/docx/v1/documents/'+d['id']+'/raw_content',bearer)['data']['content']
            return dict(text=text[:2500])
        if op=='preview':
            j=store.get(d['id'])
            b,leads=store.research(j['id'])
            total=len({hit['email'].casefold() for row in leads.values() for hit in row.get('hits',[])})
            text='任务 '+j['id'][:8]+' · '+('演练' if j['offline'] else '在线')+' · '+str(len(j['results']))+' 条来源 · '+str(total)+' 个地址线索。请返回本机核对。'
            self.preview=(secrets.token_hex(16),time.time()+300,text)
            return dict(text=text,token=self.preview[0])
        if op=='send':
            preview,self.preview=self.preview,None
            if not preview or preview[0]!=d.get('token') or preview[1]<time.time() or not d.get('confirm'):raise Problem('请重新预览。')
            bot=fs('/auth/v3/tenant_access_token/internal',data=dict(app_id=cid,app_secret=secret))['tenant_access_token']
            card={'header':{'title':{'tag':'plain_text','content':'TalentScholar · 任务摘要'}},'elements':[{'tag':'div','text':{'tag':'plain_text','content':preview[2]}}]}
            resp=fs('/im/v1/messages?receive_id_type=open_id','Bearer '+bot,
                dict(receive_id=self.user['open_id'],msg_type='interactive',content=json.dumps(card),uuid=preview[0]))
            return dict(ok=bool(resp['data']['message_id']))
        raise Problem('不支持该操作。')
