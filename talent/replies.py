"""Explicit, read-only reply matching. No body, no mark-as-read, no third party."""
from email.parser import BytesHeaderParser
from email.policy import default
from email.utils import parseaddr
import imaplib
import re
import ssl

HOSTS={'gmail':'imap.gmail.com','qq':'imap.qq.com','163':'imap.163.com'}

def check(port,sent):
    if not sent:return []
    if port.service=='gmail-api':
        rows,_,_=port.scan(sent,{},False,lambda:True)
        return list({r['ref'] for r in rows})
    matches=set()
    with imaplib.IMAP4_SSL(HOSTS[port.service],993,ssl_context=ssl.create_default_context(),timeout=20) as conn:
        conn.login(port.sender,port.password)
        code,data=conn.select('INBOX',readonly=True)
        if code!='OK':
            raise OSError()
        count=int(data[0])
        if not count:return []
        code,headers=conn.fetch(f'{max(1,count-199)}:{count}',
           '(BODY.PEEK[HEADER.FIELDS (FROM IN-REPLY-TO REFERENCES AUTO-SUBMITTED)])')
        if code!='OK':
            raise OSError()
        for item in headers:
            if not isinstance(item,tuple) or not isinstance(item[1],bytes):continue
            h=BytesHeaderParser(policy=default).parsebytes(item[1])
            if str(h.get('Auto-Submitted','no')).lower()!='no':continue
            sender=parseaddr(str(h.get('From','')))[1].strip().lower()
            thread=str(h.get('In-Reply-To',''))+' '+str(h.get('References',''))
            for mid in re.findall('<[^<>\\s]+>',thread):
                if mid in sent and sent[mid][1].lower()==sender:
                    matches.add(sent[mid][0])
    return list(matches)
