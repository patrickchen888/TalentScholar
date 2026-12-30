"""Independent accounts, time, transport, PDF and queue regression tests. No live network."""
import datetime as dt
import io,json,threading,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,MagicMock
from talent.server import App
from talent.contracts import Problem
from talent.plans import next_run,TZ
from talent.engine import checked
from talent.network7 import Alex,Router,webrows
from talent.discovery import lookup
from talent.pdf_text import read
from test_campaign import OPEN,Port,WORK
from test_imports import payload
REQ=dict(thread='main',text='KV cache',mode='search',source='fusion',period='7',journal=False,chat='flash',exec='flash',offline=True,deep=True,contactLimit=4,tool='auto')
CFG=dict(chat='grok4.3',exec='grok4.3',grok='mock-only-fake-key-000000000',tool='auto')
GROK=dict(output=[dict(type='message',content=[dict(type='output_text',text='{"ok":true}',annotations=[dict(type='url_citation',url='https://example.org/scholar',title='A')])])])

class Local7(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=App(Path(self.tmp.name)/'temp.db')
        self.call=self.app.call
        self.port=Port()
        self.app.outbox.configure(self.port)
    def tearDown(self):
        self.app.close()
        self.tmp.cleanup()
    def job(self,thread='demo'):
        j=self.app.db.new(checked(dict(REQ,thread=thread)))
        self.app.db.update(j,'done','ok',results=[WORK])
        return j
    def plan(self,thread='main'):
        self.call('v7-demo',{'enabled':True})
        self.call('v7-plans',dict(op='save',confirm=True,request=dict(REQ,thread=thread),kind='daily',clock='09:00'))
        return self.app.state7()['plans'][0]
    def test_weekday_and_once(self):
        now=dt.datetime(2026,12,18,10,tzinfo=TZ).timestamp()
        for p in [dict(kind='weekday'),dict(kind='week',dow=0),dict(kind='once',day='2026-12-21')]:
            self.assertEqual(next_run(dict(p,clock='09:00'),now),now+71*3600)
        self.assertEqual(next_run(dict(kind='once',day='2026-12-18',clock='09:00'),now),0)
    def test_claim_coalesces_and_logout_stops(self):
        self.assertRaises(Problem,self.call,'v7-plans',dict(op='save',request=REQ))
        p=self.plan()
        clock=p['next']+3*86400
        self.app.planner.enabled=True
        for i in range(3):self.app.planner.tick(clock)
        h=self.app.state7()['plans'][0]['history']
        self.assertEqual(len(h),1)
        self.assertTrue(self.app.db.get(h[0]['id'])['scheduled'])
        self.app.clear()
        self.app.planner.tick(clock+86400)
        self.assertEqual(len(self.app.state7()['plans'][0]['history']),1)
        self.assertFalse(self.port.sent)
    def test_conversation_lifecycle(self):
        job=self.job()
        self.plan('demo')
        change=lambda op,**d:self.call('v7-thread',dict(op=op,thread='demo',**d))
        change('rename',title='Research');change('pin',job=job)
        change('archive')
        v=self.app.state7()
        self.assertFalse(v['plans'][0]['active'])
        self.assertTrue(v['threads']['demo']['archived'])
        self.assertIn(job+'-a',v['marks']['demo']['pin'])
        change('restore')
        self.assertEqual(self.app.state7()['threads']['demo']['title'],'Research')
        change('delete')
        self.assertFalse(self.app.jobs7('demo'))
        self.assertRaises(Problem,self.call,'v7-thread',dict(op='delete',thread='main'))
    def test_grok_only_isolation(self):
        self.call('v7-models',CFG)
        self.assertNotIn(CFG['grok'],json.dumps(self.app.state7()))
        with patch('talent.network7.request',return_value=GROK) as send:
            self.assertIn('grok',self.call('v7-probe7',dict(CFG,grok=''))['status'])
            self.assertEqual(send.call_count,2)
            keys=self.app.keys(CFG)
            Router(keys).call('grok4.3','hi',{},'medium')
            self.assertEqual(send.call_args.kwargs['payload']['reasoning']['effort'],'medium')
            rows=webrows(keys,'x','test',None)
            self.assertEqual(rows[0]['url'],'https://example.org/scholar')
            self.assertEqual(send.call_args.kwargs['payload']['tools'][0]['type'],'x_search')
        self.app.clear()
        self.assertRaises(Problem,self.app.keys,CFG)
    def test_limits_efforts_and_privacy(self):
        self.assertEqual(checked(dict(REQ,offline=False,source='web'))['contactLimit'],4)
        for more in (dict(chatEffort='xhigh'),dict(text='xai-'+'a'*35),dict(budget=99999)):
            self.assertRaises(Problem,checked,dict(REQ,**more))
    def test_alex_identity(self):
        data=dict(results=[dict(title='KV Cache',id='https://openalex.org/W1',authorships=[
            dict(author=dict(display_name='Demo Author',id='https://openalex.org/A2'),institutions=[dict(display_name='Test Lab')])])])
        with patch('talent.network7.request',return_value=data):
            hit=Alex().search('test',REQ)[0]
            self.assertEqual(hit['authorIds']['0'],'A2')
            self.assertEqual(hit['affiliations']['0'],'Test Lab')
    def test_lookup_budget_resume(self):
        k=dict(deepseek='mock',tools=['deepseek'],remaining=1)
        with patch('talent.discovery.request',return_value={'results':[]}) as send:
            a=lookup(k,WORK,0,threading.Event(),True)
            self.assertEqual(len(a['remaining']),3)
            b=lookup(dict(k,remaining=6,skip=a['completed']),WORK,0,threading.Event(),True)
            self.assertFalse(b['remaining'])
            self.assertEqual(send.call_count,4)
    def test_first_page_pdf(self):
        from pypdf import PdfWriter
        from pypdf.generic import NameObject as N,DictionaryObject as D,DecodedStreamObject
        w=PdfWriter()
        for text in ('target','excluded'):
            page=w.add_blank_page(width=200,height=200)
            page[N('/Resources')]=D({N('/Font'):D({N('/F1'):D({N('/Type'):N('/Font'),N('/Subtype'):N('/Type1'),N('/BaseFont'):N('/Helvetica')})})})
            stream=DecodedStreamObject()
            stream.set_data(('BT /F1 10 Tf 10 80 Td ('+text+') Tj ET').encode())
            page[N('/Contents')]=w._add_object(stream)
        raw=io.BytesIO();w.write(raw)
        self.assertEqual(read(raw.getvalue()),'target')
        self.assertRaises(Problem,read,b'invalid')
    def test_imap_self_only(self):
        self.assertRaises(Problem,self.call,'v7-test-mail',dict(confirm=True,sender='else@example.org'))
        self.call('v7-test-mail',dict(confirm=True,sender=self.port.sender))
        mid,v=self.port.sent[0]
        self.assertEqual(v[0],self.port.sender)
        with patch('talent.connect7.imaplib.IMAP4_SSL') as conn:
            c=conn.return_value.__enter__.return_value
            c.select.return_value=('OK',[])
            c.uid.return_value=('OK',[b'1'])
            self.assertTrue(self.call('v7-test-mail',dict(read=True))['found'])
            c.select.assert_called_once_with('INBOX',readonly=True)
            self.assertIn(mid,c.uid.call_args.args[-1])
    def test_scholar_local(self):
        r=dict(title='Test',org='',notes='',cites='',h='',url='https://scholar.google.com/citations?user=demo')
        self.call('v7-scholar',r)
        self.call('v7-scholar',r)
        self.assertEqual(len(self.app.state7()['scholar']),1)
        self.assertRaises(Problem,self.call,'v7-scholar',dict(r,url='https://example.com/'))
    def test_feishu_self_only(self):
        j=self.job()
        seq=[dict(verification_uri='https://accounts.feishu.cn/t',device_code='test'),dict(access_token='mock'),
             dict(data=dict(open_id='own',name='Tester')),dict(tenant_access_token='mock'),dict(data=dict(message_id='id'))]
        fs=lambda op,**d:self.call('v7-feishu',dict(op=op,**d))
        with patch('talent.connect7.fs',side_effect=seq) as api:
            fs('link',client='cli_123456',secret=CFG['grok'])
            fs('finish')
            preview=fs('preview',id=j)
            self.assertNotIn(WORK['title'],preview['text'])
            self.assertTrue(fs('send',confirm=True,token=preview['token'])['ok'])
            self.assertEqual(api.call_args.args[2]['receive_id'],'own')
            self.assertRaises(Problem,fs,'send',confirm=True,token=preview['token'])
    def test_forty_unique_dispatches_and_replay(self):
        role=self.call('desk-opening',OPEN)['id']
        self.call('desk-profile',dict(name='Demo',specialty='Infra'))
        from talent.mail import SMTPPort
        self.app.outbox.configure(SMTPPort('qq','recruiter@example.org','fake-credential'))
        emails=['lead%d@demo.example.edu'%i for i in range(40)]
        p=self.call('desk-import-preview',payload('Name,Email\n'+'\n'.join('Demo%d,%s'%(i,x) for i,x in enumerate(emails)),role=role))
        self.call('desk-import-commit',dict(token=p['token']))
        batch=self.call('desk-prepare',dict(addresses=emails,role=role))
        self.assertEqual(len(batch['messages']),40)
        approved=dict(token=batch['token'],consent='send-reviewed',checked=[m['to'] for m in batch['messages']])
        c=self.app.campaign
        c.worker=MagicMock()
        self.call('desk-approve',approved)
        self.assertRaises(Problem,self.call,'desk-approve',approved)
        with patch('talent.mail.smtplib.SMTP_SSL') as server:
            for _ in range(42):
                c.cooldown=0
                c.send_next()
            messages=[x.args[0] for x in server.return_value.__enter__.return_value.send_message.call_args_list]
        self.assertCountEqual([str(m['To']) for m in messages],emails)
        self.assertEqual(len(set(m['Message-ID'] for m in messages)),40)
        for m in messages:
            self.assertFalse(m['Cc'] or m['Bcc'])
            self.assertIn('Demo'+str(m['To']).split('@')[0][4:]+'！',m.get_content())
            self.assertIn(OPEN['publicTitle'],m.get_content())
            self.assertNotIn(OPEN['internal'],m.as_string())
    def test_grok_only_whole_pipeline(self):
        import time
        self.call('v7-models',CFG)
        def respond(url,**kw):
            if 'openalex.org' in url:
                return {'results':[{'title':'KV Cache in Serving','id':'https://openalex.org/W1',
                       'authorships':[dict(author=dict(display_name='Robin Demo'))]}]}
            self.assertTrue(url.startswith('https://api.x.ai/'))
            text=json.dumps(dict(intent='search',brief='KV Cache',query='KV Cache',summary='Example',
                                 picks=[dict(id=1,reason='KV Cache')]))
            refs=[dict(type='url_citation',title='Robin Demo',url='https://research.demo.edu/robin')]
            return dict(output=[dict(type='message',content=[dict(type='output_text',text=text,annotations=refs)])])
        public=dict(url='https://research.demo.edu/robin',title='Robin Demo | Faculty',
               content='Robin Demo research university KV Cache in Serving robin.demo@demo.edu RobinDemo [at] demo [dot] edu')
        with patch('talent.network7.request',side_effect=respond),patch('talent.network7.read_public',return_value=public),patch('talent.providers.request',side_effect=AssertionError('Unexpected provider')):
            job=self.call('submit',dict(REQ,offline=False,chat='grok4.3',exec='grok4.3',source='alex',budget=2))['id']
            for _ in range(150):
                batch=self.app.db.research(job)[0]
                if batch.get('state') in ('done','paused','error'):break
                time.sleep(.01)
            self.assertEqual(batch.get('state'),'done',self.app.db.get(job))
        rows=self.call('desk-directory',dict(job=job))['rows']
        self.assertEqual({r['email'] for r in rows},{'robin.demo@demo.edu','robindemo@demo.edu'})
        self.assertEqual(len(set(r['person'] for r in rows)),1)
        self.assertFalse(self.port.sent)
    def test_cta_and_manual_merge(self):
        role=self.call('desk-opening',OPEN)['id']
        self.call('desk-profile',dict(name='Demo',specialty='Infra',wechat='mock-id'))
        a,b='demo@demo.example.edu','alt@demo.example.edu'
        p=self.call('desk-import-preview',payload('Name,Email\nA,'+a+'\nB,'+b,role=role))
        self.call('desk-import-commit',dict(token=p['token']))
        self.call('v7-person',dict(email=a,other=b))
        self.assertRaises(Problem,self.call,'desk-prepare',dict(addresses=[a,b],role=role))
        for action,label in [('wechat','mock-id'),('call','十分钟'),('intro','一页岗位介绍')]:
            batch=self.call('desk-prepare',dict(addresses=[a],role=role,cta=action))
            body=batch['messages'][0]['body']
            self.assertIn(label,body)
            self.assertEqual(sum(x in body for x in ('mock-id','十分钟','一页岗位介绍')),1)
        self.call('v7-person',dict(email=a,other=''))
        self.assertEqual(len(self.call('desk-prepare',dict(addresses=[a,b],role=role))['messages']),2)

    def test_account_slots_roundtrip(self):
        from talent.accounts import Accounts,FIRST
        import secrets
        locked={}
        def protect(value,entropy,decrypt=False):
            if decrypt:return locked[entropy,value]
            token=secrets.token_bytes(16);locked[entropy,token]=value
            return token
        with patch('talent.accounts.USE_WINDOWS_VAULT',True),patch('talent.vault.dpapi',side_effect=protect),patch('talent.connect7.check',return_value=dict(smtp=True,imap=True)):
            acc=Accounts(Path(self.tmp.name)/'separate.db',App)
            try:
                data=dict(email=FIRST,password='mock-pass-123456')
                token=acc.dispatch('register',data,'')['token']
                acc.dispatch('v7-models',dict(CFG,remember=True,openai='mock-openai-key-12345',alex='mock-alex-key-12345',deepseek='mock-deep-key-12345'),token)
                acc.dispatch('v7-link-mail',dict(service='qq',sender='first@example.edu',password='testonly',remember=True),token)
                acc.dispatch('logout',{},token)
                second=acc.dispatch('register',dict(data,email='other@example.edu'),'')['token']
                state=acc.dispatch('state',{},second)
                self.assertFalse(any(state['v7']['linked'].values()) or state['sender'])
                again=acc.dispatch('login',data,'')['token']
                state=acc.dispatch('state',{},again)
                self.assertTrue(all(state['v7']['linked'].values()))
                self.assertEqual(state['sender'],'first@example.edu')
                self.assertNotIn(CFG['grok'],json.dumps(state))
                self.assertNotIn('mock-openai-key-12345',json.dumps(state))
                acc.dispatch('v7-forget7',{'name':'openai'},again)
                acc.dispatch('mail-clear',{},again)
                acc.dispatch('v7-forget7',{'name':'grok'},again)
                self.assertEqual(acc.dispatch('state',{},again)['v7']['encrypted'],['alex'])
            finally:acc.close()
    def test_twenty_synthetic_papers(self):
        from talent.papers import deep_hits
        from talent.enrich import targets
        expected=set();actual=set();works=[]
        for i in range(20):
            work=dict(WORK,title='Serving Study '+str(i),url='https://example.org/work'+str(i),affiliations={'0':'Lab '+str(i)})
            works.append(work)
            front=work['title']+'\nAvery Demo, Alex Sample\n'
            if i<10:
                front+='avery.demo@lab%d.edu'%i
                expected.add((i,0,'avery.demo@lab%d.edu'%i))
            elif i<15:
                front+='avery.demo@lab%d.edu alex.sample@lab%d.edu'%(i,i)
                expected.add((i,0,'avery.demo@lab%d.edu'%i))
                expected.add((i,1,'alex.sample@lab%d.edu'%i))
            else:front+='shared@lab.edu'
            front+='\nAbstract\nalex.sample@other.edu'
            for pos in range(3):
                for h in deep_hits(work,pos,None,dict(front=front),work['url']):
                    actual.add((i,pos,h['email']))
        self.assertEqual(actual,expected)
        self.assertEqual(len(targets(dict(results=works),{}, {},None,64,True)),60)
    def test_migration_preserves_original(self):
        import sqlite3
        dest=Path(self.tmp.name)/'migration.sqlite3'
        older=App(dest)
        try:
            older.db.new(checked(REQ))
            with older.db.db:older.db.db.execute("DELETE FROM settings4 WHERE id='v7-backup'")
        finally:older.close()
        current=App(dest)
        try:
            self.assertEqual(len(current.db.recent()),1)
            path=next(dest.parent.glob('migration.*.backup'))
            copy=sqlite3.connect(path)
            try:self.assertEqual(copy.execute('SELECT count(*) FROM jobs').fetchone()[0],1)
            finally:copy.close()
        finally:current.close()

    def test_archived_role_pauses_plan(self):
        role=self.call('desk-opening',OPEN)['id']
        self.call('v7-plans',dict(op='save',confirm=True,kind='weekday',clock='09:00',request=dict(REQ,opening=role)))
        self.call('desk-archive',dict(id=role,archive=True))
        p=self.app.state7()['plans'][0]
        self.assertFalse(p['active'])
        self.assertIn('归档',p['history'][0]['status'])
