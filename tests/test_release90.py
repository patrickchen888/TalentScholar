"""Synthetic accounts, no network. Includes a real Huey SQLite reader queue."""
import datetime as dt
import json
import sqlite3
import time
import threading
import unittest
from email.message import EmailMessage
from unittest.mock import patch,MagicMock
import test_campaign as fixture
from talent.server import App
from talent import inbound90 as inbox,relay90,pipeline
from talent.duty90 import interval,TZ
from talent.contracts import Problem
from talent.mail import SMTPPort
from test_campaign import A,B,C,Port,REQ,WORK

class Relay(unittest.TestCase):
    def setUp(self):
        self.f=fixture.Recruitment()
        self.f.setUp()
        self.addCleanup(self.f.tearDown)
        self.app=self.f.app

    def restart(self):
        self.app.close()
        self.app=self.f.app=App(self.f.path)
        self.app.outbox.configure(self.f.port)

    def call(self,op,**data):
        return self.app.call('relay90',dict(op=op,**data))

    def wait(self,f):
        for _ in range(300):
            if f():return
            time.sleep(.01)
        self.fail('timed out '+str(self.app.duty.status()))

    def test_park_resume_person_and_once(self):
        p=self.f.prep(A)
        key=self.call('park',token=p['token'],edits={A:dict(subject='保存这个主题',body='人工修改')})['id']
        self.assertRaises(Problem,self.f.approve,p)
        self.assertRaises(Problem,self.f.prep,B)
        preview=self.app.outbox.review(B,'subject','body')
        self.assertRaises(Problem,self.app.outbox.confirm,preview['token'])
        self.restart()
        self.assertFalse(self.f.port.sent)
        draft=self.call('resume',id=key,rev=0)
        self.assertNotEqual(draft['token'],p['token'])
        self.assertEqual(draft['messages'][0]['body'],'人工修改')
        self.call('park',token=draft['token'])
        self.assertRaises(Problem,self.call,'resume',id=key,rev=0)
        second=self.call('resume',id=key,rev=1)
        self.f.approve(second)
        self.assertRaises(Problem,self.f.approve,second)
        self.wait(lambda:self.f.port.sent)
        self.assertEqual(len(self.f.port.sent),1)
        self.assertEqual(self.call('page')['total'],0)
        self.assertNotIn('人工修改',str(self.call('page',tab='done')))

    def test_changed_role_and_discard(self):
        key=self.call('park',token=self.f.prep(A)['token'])['id']
        self.f.do('archive',id=self.f.role,archive=True)
        self.assertRaises(Problem,self.call,'resume',id=key,rev=0)
        self.call('done',id=key,rev=0)
        self.assertRaises(Problem,self.call,'resume',id=key,rev=0)
        self.assertFalse(self.f.port.sent)

    def test_handoff_and_receipt(self):
        k=self.app.db.new(dict(REQ,thread='child'))
        with self.app.db.db as db:pipeline.write(db,'threads7',{'child':dict(assignment75=k)})
        self.app.db.update(k,'done','ok',results=[WORK])
        item=self.call('page')['rows'][0]
        self.assertEqual((item['kind'],item['target']),('report','main'))
        self.call('handoff',source='main',target='child',note='确认开源项目')
        self.assertRaises(Problem,self.call,'handoff',source='main',target='missing',note='x')
        self.assertEqual(len(self.call('page',tab='sessions')['rows']),2)
        row=self.call('page')['rows'][0]
        self.call('route',id=row['id'],rev=0,target='main')
        self.assertRaises(Problem,self.call,'done',id=row['id'],rev=0)
        self.call('done',id=row['id'],rev=1,note='收到')
        self.assertEqual(self.call('page',tab='done')['total'],1)
        self.assertNotIn('确认开源项目',str(self.app.call('state',{})))

    def test_read_queue_idempotent_and_crm(self):
        self.f.approve(self.f.prep(A))
        self.f.wait(lambda s:s['counts'].get('accepted'))
        key=self.f.do('dispatch-page')['rows'][0]['id']
        row=dict(id='fake',kind='mail',ref=key,title='建议暂缓跟进',text='明年再联系',who=A)
        with patch('talent.inbound90.mailbox',return_value=([row],dict(uid=2),False)) as check:
            for _ in range(2):
                self.call('scan',channel='mail',confirm=True)
                self.wait(lambda:not self.app.duty.current)
            self.assertEqual(check.call_count,2)
            self.assertFalse(check.call_args.args[3])
            self.assertEqual(check.call_args.args[2]['uid'],2)
        self.assertEqual(self.call('page')['total'],1)
        self.assertEqual(self.f.do('dispatch-page',filter='reply')['total'],1)
        self.assertEqual(self.call('page',tab='runs')['total'],2)
        self.assertNotIn('明年再联系',str(self.app.call('state',{})))
        self.call('memo',id=key,rev=0,note='内部备注')
        self.assertRaises(Problem,self.call,'memo',id=key,rev=0,note='overwrite')
        history=self.call('timeline',id=key)
        self.assertIn(B,history['addresses'])
        self.assertEqual(history['memo']['note'],'内部备注')
        self.call('done',id='fake',rev=0,crmRev=0,stage='hold',due='2027-03-01')
        self.assertEqual(pipeline.read(self.app.db.db,'crm:'+A,{})['due'],'2027-03-01')
        self.assertRaises(Problem,self.f.prep,B)
        self.assertEqual(len(self.f.port.sent),1)
        self.restart()
        self.assertEqual(self.app.duty.status()['tasks'],{})

    def test_only_read_is_retried(self):
        with patch('talent.inbound90.mailbox',side_effect=TimeoutError()):
            self.call('watch',channel='mail',confirm=True)
            self.wait(lambda:self.app.duty.queue.schedule_size()==1)
            self.assertIn('60 秒',self.call('page',tab='runs')['rows'][0]['text'])
            self.call('stop',channel='mail')
            self.assertFalse(self.app.duty.current)
            self.assertFalse(self.f.port.sent)

    def test_logout_drops_late_results(self):
        started=threading.Event()
        done=threading.Event()
        def fake(*args):
            started.set()
            done.wait(2)
            return [dict(id='later',kind='fs',ref='k',who='a',text='late',title='x')],{},False
        with patch('talent.inbound90.mailbox',side_effect=fake):
            self.call('scan',channel='mail',confirm=True)
            self.assertTrue(started.wait(2))
            self.app.clear()
            done.set()
            self.wait(lambda:self.call('page',tab='runs')['rows'][0]['end'])
            self.assertEqual(self.call('page')['total'],0)

    def test_feishu_mention(self):
        self.assertRaises(Problem,self.call,'scan',channel='fs',chat='oc_demo1',confirm=True)
        f=self.app.fs
        f.user=dict(open_id='ou_user',name='tester')
        f.im=True
        f.auth=('client','secret','Bearer mock')
        f.expiry=time.time()+30
        row=dict(message_id='om_1',body=dict(content=json.dumps(dict(text='hello'))),mentions=[dict(id='ou_user')])
        with patch('talent.connect7.fs',return_value=dict(data=dict(items=[row,dict(row,mentions=[]),dict(row,deleted=True)]))) as fs:
            self.call('scan',channel='fs',confirm=True,chat='oc_demo1')
            self.wait(lambda:not self.app.duty.current)
            self.assertIn('container_id=oc_demo1',fs.call_args.args[0])
            self.assertEqual(len(fs.call_args.args),2)
            self.assertEqual(self.call('page')['total'],1)
            self.assertEqual(self.call('page')['rows'][0]['text'],'hello')

    def test_single_mid(self):
        port=SMTPPort('qq','me@example.invalid','fictional')
        self.app.outbox.configure(port)
        with patch.object(port,'deliver') as send:
            p=self.app.outbox.review(C,'Greeting','body')
            self.app.outbox.confirm(p['token'])
        mid=send.call_args.kwargs['mid']
        self.assertEqual(self.app.db.db.execute('select mid from single90').fetchone()[0],mid)
        with self.app.db.db as db:
            relay90.inbound(db,[dict(id='one',ref=p['token'],kind='mail',title='x',text='',who=C)])
        self.assertEqual(self.f.do('dispatch-page',filter='reply')['total'],1)

    def test_visibility_and_skipped_runs(self):
        self.app.call('v7-demo',{'enabled':True})
        self.assertRaises(Problem,self.call,'scan',confirm=True,channel='mail')
        self.app.call('v7-plans',dict(op='save',confirm=True,request=dict(REQ,offline=True),
                                    kind='daily',clock='12:30',missed='skip'))
        plan=self.app.state7()['plans'][0]
        self.app.planner.enabled=True
        self.app.planner.tick(plan['next']+90)
        self.assertIn('跳过',self.call('page',tab='runs')['rows'][0]['text'])
        self.app.call('v7-demo',{'enabled':False})
        self.assertEqual(self.call('page',tab='runs')['total'],0)
        self.app.call('v7-demo',{'enabled':True})
        self.app.call('v7-reset-demo',{'confirm':True})
        self.assertEqual(self.call('page',tab='runs')['total'],0)

    def test_fail_closed_on_auth_error(self):
        import imaplib
        self.app.campaign.cooldown=time.monotonic()+100
        self.f.approve(self.f.prep(A))
        with patch('talent.inbound90.mailbox',side_effect=imaplib.IMAP4.error('synthetic')):
            self.call('watch',channel='mail',confirm=True)
            self.wait(lambda:not self.app.duty.current)
        self.assertEqual(self.f.do('dispatch-page')['rows'][0]['state'],'paused')
        self.assertFalse(self.f.port.sent)

    def test_purge_and_refusal(self):
        self.f.approve(self.f.prep(A))
        self.f.wait(lambda s:s['counts'].get('accepted'))
        key=self.f.do('dispatch-page')['rows'][0]['id']
        row=dict(id='mock',kind='mail',ref=key,title='拒绝',who=A,text='unsubscribe')
        with self.app.db.db as db:relay90.inbound(db,[row])
        self.assertRaises(Problem,self.call,'done',id='mock',rev=0,stage='block')
        self.call('done',id='mock',rev=0,stage='block',confirm=True)
        self.call('erase',id='mock',rev=1,confirm=True)
        with self.app.db.db as db:relay90.inbound(db,[row])
        self.assertNotIn('unsubscribe',str(self.call('page',tab='done')))
        self.assertIn(A,self.app.campaign.state()['blocked'])
        self.assertRaises(Problem,self.f.prep,B)

    def test_upgrade_backup(self):
        with self.app.db.db as db:
            db.execute('DROP TABLE relay90')
        self.restart()
        backup=next(self.f.path.parent.glob('*.backup'))
        con=sqlite3.connect(backup)
        try:
            self.assertEqual(con.execute('pragma quick_check').fetchone(),('ok',))
            self.assertEqual(con.execute('select count(*) from jobs').fetchone(),(1,))
        finally:con.close()
        self.assertEqual(self.app.db.get(self.f.job)['state'],'done')

class Reader(unittest.TestCase):
    def test_intervals(self):
        for h,n in [(8,3600),(9,180),(18,180),(19,3600)]:
            self.assertEqual(interval(dt.datetime(2026,12,24,h,tzinfo=TZ).timestamp()),n)

    def test_extract(self):
        for text,part,expected in [('明年再联系\n在 2026年12月5日 王先生 写道：\n可以聊','plain','明年再联系'),
                ('Happy to chat.\n\nOn Tue, 1 Dec 2026, someone wrote:\n> Old','plain','Happy to chat.'),
                ('<p>可以聊</p><blockquote>拒绝</blockquote>','html','可以聊')]:
            m=EmailMessage()
            m.set_content(text,subtype=part)
            self.assertEqual(inbox.extract(m.as_bytes()),expected)
        self.assertIn('本岗位',inbox.suggest('这个岗位不看，推理可以聊'))

    def test_selective_fetch(self):
        c=MagicMock()
        c.select.return_value=('OK',[b'4'])
        c.response.return_value=('UIDVALIDITY',[b'1'])
        rows=[]
        for i,(addr,extra) in enumerate([(A,''),(B,''),(A,'Auto-Submitted: auto-replied'),(C,'')],1):
            raw=f'From: {addr}\r\nIn-Reply-To: <a@mock>\r\nMessage-ID: <{i}@mock>\r\n{extra}\r\n'.encode()
            rows.append((f'{i} (UID {i} BODY'.encode(),raw))
        c.fetch.return_value='OK',rows
        c.uid.return_value=('OK',[(b'UID 1',b'Content-Type: text/plain\r\n\r\nHappy to chat.')])
        with patch('talent.inbound90.imaplib.IMAP4_SSL') as im:
            im.return_value.__enter__.return_value=c
            for body in (False,True):
                result,pos,more=inbox.mailbox(Port(),{'<a@mock>':('id',A)}, {},body,lambda:True)
                self.assertFalse(more)
                self.assertEqual(pos['uid'],4)
                self.assertEqual(len(result),1)
                self.assertEqual(bool(result[0]['text']),body)
                if not body:c.uid.assert_not_called()
            c.uid.assert_called_once_with('fetch','1','(BODY.PEEK[]<0.65536>)')
            c.select.assert_called_with('INBOX',readonly=True)
