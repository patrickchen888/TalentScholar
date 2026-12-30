"""Outbound is deliberately absent from the model's tool registry."""
import hashlib
import json
import re
import secrets
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import make_msgid, formatdate
from .contracts import Problem

SERVERS={'gmail':'smtp.gmail.com','qq':'smtp.qq.com','163':'smtp.163.com'}

def address(v):
    if not isinstance(v,str) or not re.fullmatch(r'[a-zA-Z0-9._%+-]{1,64}@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,63}',v) or len(v)>254:
        raise Problem('请输入一个有效的单一邮件地址。')
    return v

def validate(subject,body):
    if not isinstance(subject,str) or not subject.strip() or len(subject)>180 or not subject.isprintable():
        raise Problem('主题须为 1–180 个可打印字符，不可换行。')
    if not isinstance(body,str) or not body.strip() or len(body)>12000 or '\0' in body:
        raise Problem('正文须为 1–12000 字。')

def message(sender,to,subject,body):
    m=EmailMessage(policy=SMTP)
    m['From']=address(sender)
    m['To']=address(to)
    m['Subject']=subject
    m['Date']=formatdate(localtime=True)
    m['Message-ID']=make_msgid(domain=sender.split('@')[-1])
    m.set_content(body)
    return m


def diagnostic(exc):
    # Only static locations, no payloads, paths, usernames or str(exc).
    names={'mail':'M','connect7':'C','workspace7':'W','vault':'V','smtplib':'S','imaplib':'I','ssl':'T','socket':'N','campaign':'Q','accounts':'A'}
    loc='X'
    tb=exc.__traceback__
    while tb:
        name=tb.tb_frame.f_globals.get('__name__','').split('.')[-1]
        if name in names:loc=names[name]+str(tb.tb_lineno)
        tb=tb.tb_next
    kind=next((t.__name__ for t in (UnicodeError,TypeError,ValueError,KeyError,AttributeError,RuntimeError,OverflowError,OSError) if isinstance(exc,t)),'Error')
    return 'GF2-'+loc+'-'+kind

def gmail_open(number,timeout,host='smtp.gmail.com'):
    # Do not resolve or send the Windows computer name. Use the connected local address literal.
    ctx=ssl.create_default_context()
    if number==587:
        s=smtplib.SMTP('smtp.gmail.com',587,timeout=timeout,local_hostname='[127.0.0.1]')
    elif number==465:
        s=smtplib.SMTP_SSL(host,465,timeout=timeout,context=ctx,local_hostname='[127.0.0.1]')
    else:raise ValueError('smtp port')
    try:
        addr=s.sock.getsockname()[0].split('%')[0]
        s.local_hostname='['+('IPv6:' if ':' in addr else '')+addr+']'
        if number==587:
            s.starttls(context=ctx)
        return s
    except Exception:
        s.close()
        raise

class SMTPPort:
    def __init__(self,service,sender,password):
        if service not in SERVERS or not password or len(password)>256:
            raise Problem('请选择服务商并填写 SMTP 授权码。')
        self.service=service
        self.host=SERVERS[service]
        self.sender=address(sender)
        if service=='gmail':
            password=''.join(ch for ch in password if not ch.isspace() and ch not in '\u200b\u200c\u200d\ufeff')
            if len(password)!=16 or not password.isascii() or not password.isalnum():
                raise Problem('Gmail 应用专用密码应为 16 个英文字母或数字。已自动去除空格，请核对是否复制完整。')
        self.password=password

    def open_smtp(self,timeout,attempts=None):
        if self.service!='gmail':
            return gmail_open(465,timeout,self.host)
        first=getattr(self,'gmail_smtp',587)
        for number in (first,465 if first==587 else 587):
            try:
                connection=gmail_open(number,timeout)
            except Exception as exc:
                if attempts is not None:attempts.append((number,exc))
                # Only try another port on pre-login transport failures.
                if (number!=first or isinstance(exc,(ssl.SSLError,smtplib.SMTPException))
                        or not isinstance(exc,(ConnectionError,TimeoutError))
                        and getattr(exc,'winerror',0) not in (10060,10061,10051,10065,10054,10053)):
                    raise
            else:
                self.gmail_smtp=number
                return connection

    def deliver(self,recipient,subject,body,mid=None):
        with self.open_smtp(25) as smtp:
            smtp.login(self.sender,self.password)
            draft=message(self.sender,recipient,subject,body)
            if mid:
                draft.replace_header('Message-ID',mid)
            smtp.send_message(draft)

class Outbox:
    def __init__(self,store):
        self.store=store
        self.port=None
        self.pending={}
        self.lock=threading.RLock()

    def configure(self,port):
        with self.lock:
            if getattr(self.port,'service','')=='gmail-api' and self.port is not port:
                self.port.disconnect()
            self.pending.clear()
            self.port=port

    def review(self,to,subject,body):
        address(to)
        if to.casefold().endswith('@trial.invalid'):raise Problem('试用地址不可发送。')
        validate(subject,body)
        with self.lock:
            if not self.port:
                raise Problem('请先在设置中连接发件邮箱，也可直接下载邮件草稿。')
            data=dict(sender=self.port.sender,to=to,subject=subject,body=body)
            token=secrets.token_urlsafe(24)
            self.pending={token:(time.monotonic()+180,data)}
            return dict(data,token=token)

    def confirm(self,token):
        with self.lock:
            until,data=self.pending.pop(token,(0,None))
            if not data or time.monotonic()>until or not self.port:
                raise Problem('预览已过期或已使用，请重新核对。')
            port=self.port
            digest=hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()
            self.store.reserve_mail(token,digest,data['to'],data['subject'],snapshot=data)
        try:
            if isinstance(port,SMTPPort) or getattr(port,'service','')=='gmail-api':
                mid=make_msgid(domain=port.sender.split('@')[-1])
                with self.store.lock,self.store.db:
                    self.store.db.execute("INSERT INTO single90(id,mid,sender) VALUES(?,?,?)",(token,mid,port.sender.lower()))
                port.deliver(data['to'],data['subject'],data['body'],mid=mid)
            else:port.deliver(data['to'],data['subject'],data['body'])
        except Exception as e:
            rejected=isinstance(e,(smtplib.SMTPAuthenticationError,smtplib.SMTPRecipientsRefused,
                                  smtplib.SMTPSenderRefused,smtplib.SMTPDataError))
            self.store.mail_done(token,'rejected' if rejected else 'unknown')
            if rejected:
                raise Problem('SMTP 拒绝请求，请核对授权码、发件账号与地址。未自动重试。') from None
            raise Problem('发送结果未知。请先查发件箱，切勿直接重发。') from None
        self.store.mail_done(token,'accepted')
        return {'status':'邮件服务已接受。最终送达情况请查看邮箱。'}
