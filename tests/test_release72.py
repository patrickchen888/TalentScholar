"""Synthetic-only regression tests for the 0.7.2 upgrade."""
import hashlib
import json
from pathlib import Path
import secrets
import tempfile
import time
import unittest
from unittest.mock import patch

from start import data_folder
from talent.accounts import Accounts,FIRST
from talent.server import App
from talent import network7, providers
from talent.vault import V3_SALT_PREFIX,V4_HEADER
from talent.contracts import Problem

class Release72(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.path=self.root/'temporary.sqlite3'
        self.app=App(self.path)
        self.addCleanup(lambda:self.app.close())

    def seed(self,n):
        with self.app.db.db as db:
            for i in range(n):
                data=dict(name='Person '+str(i),sender='local@example.invalid',subject=str(i),body='body'+str(i))
                db.execute("INSERT INTO dispatch4 VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (str(i),'B','R',str(i)+'@example.invalid','accepted',100+i//10,json.dumps(data),'mid',0,'42' if i==0 else ''))
            db.execute("INSERT INTO mail(id,created,state,digest,recipient,subject) VALUES('0',107,'accepted','outreach:0','0@example.invalid','0')")
            db.execute("INSERT INTO mail(id,created,state,digest,recipient,subject) VALUES('one',200,'unknown','d','one@example.invalid','single')")
            db.execute("INSERT INTO dispatch4 VALUES('demo','B','R','trial@demo.invalid','simulated',110,'{}','mid',1,'')")

    def test_full_history_pages(self):
        self.seed(653)
        def page(**kw):return self.app.call('desk-dispatch-page',kw)
        self.assertNotIn('queue',self.app.call('state',{})['desk'])
        self.assertEqual(page()['total'],654)
        self.assertEqual(page()['pages'],27)
        self.assertTrue(page()['rows'][0]['single'])
        names=[r['subject'] for n in range(1,28) for r in page(page=n)['rows']]
        self.assertEqual(names,['single']+list(map(str,range(652,-1,-1))))
        self.assertEqual(page(filter='reply')['rows'][0]['id'],'0')
        self.assertEqual(page(filter='unknown')['total'],1)
        self.assertEqual(page(filter='simulated')['total'],0)
        self.assertEqual(page(filter='busy')['pages'],1)
        self.assertEqual(page(size=50,page=980)['page'],14)
        for bad in [dict(size=120),dict(page=-1),dict(filter='bogus')]:
            self.assertRaises(Problem,page,**bad)
        self.app.close()
        self.app=App(self.path)
        self.assertEqual(page(size=100,page=7)['rows'][-1]['id'],'0')
        self.assertEqual(self.app.call('desk-message',{'id':'0'})['body'],'body0')
        self.assertEqual(page()['total'],654)

    def test_rehearsal_reopen(self):
        self.seed(2)
        self.assertFalse(self.app.state7()['rehearsal'])
        self.app.call('v7-demo',dict(enabled=True))
        self.app.call('desk-clear-demo',{})
        self.app.close()
        self.app=App(self.path)
        self.assertTrue(self.app.state7()['rehearsal'])
        self.assertEqual(self.app.call('desk-dispatch-page',{'filter':'simulated'})['total'],1)
        self.app.call('v7-demo',dict(enabled=False))
        self.assertNotIn('simulated',self.app.call('state',{})['desk']['counts'])
        self.assertEqual(self.app.call('desk-dispatch-page',{})['total'],3)

    def test_mode_cannot_submit_live_mail(self):
        self.app.call('v7-demo',dict(enabled=True))
        for op in ('desk-approve','confirm','v7-test-mail'):
            with self.assertRaisesRegex(Problem,'演练模式'):
                self.app.call(op,dict(consent='send-one',confirm=True))

    def test_provider_and_web(self):
        cfg=dict(chat='gpt-5.4-mini',exec='gpt-5.4',tool='auto',openai='synthetic-openai-0001',
                 chatEffort='none',execEffort='medium')
        self.app.call('v7-models',cfg)
        state=self.app.call('state',{})
        self.assertTrue(state['v7']['linked']['openai'])
        self.assertNotIn(cfg['openai'],json.dumps(state))
        self.assertTrue(state['configured'])
        self.assertRaises(Problem,providers.request,'https://example.invalid',openai=cfg['openai'])
        self.assertRaises(Problem,providers.request,providers.RESPONSES_ENDPOINTS['openai'][0],openai='x',grok='y')
        self.assertRaises(Problem,network7.options,dict(cfg,execEffort='max'))
        url='https://example.org/research'
        def post(endpoint,*,openai,payload):
            self.assertEqual(endpoint,'https://api.openai.com/v1/responses')
            self.assertEqual(openai,cfg['openai'])
            self.assertFalse(payload['store'])
            if 'tools' in payload:self.assertEqual(payload['tools'],[dict(type='web_search')])
            else:self.assertEqual(payload['text']['format']['type'],'json_object')
            data=json.dumps(dict(ok=True,intent='draft',brief='Brief',subject='Test',body='Body'))
            return dict(status='completed',output=[dict(type='message',content=[dict(type='output_text',text=data,
                annotations=[dict(type='url_citation',url=url,title='Page'),dict(type='url_citation',url='javascript:x')])])])
        with patch('talent.network7.request',side_effect=post) as req:
            self.app.call('v7-probe7',cfg)
            self.assertEqual(req.call_count,2)
            keys=self.app.keys(dict(cfg,source='web'))
            self.assertEqual(keys['tools'],['openai'])
            self.assertEqual(network7.webrows(keys,'openai','AI systems',None),[dict(url=url,title='Page')])
            job=self.app.call('submit',dict(cfg,source='crossref',thread='main',mode='draft',offline=False,
                        text='Systems',journal=False,period='all'))['id']
            for i in range(100):
                data=self.app.db.get(job)
                if data['state'] in ('done','failed'):break
                time.sleep(.01)
            self.assertEqual(data['state'],'done')
            self.assertEqual(data['draft']['body'],'Body')
            self.assertEqual(req.call_args.kwargs['payload']['reasoning']['effort'],'medium')
            self.assertEqual(req.call_args.kwargs['payload']['model'],'gpt-5.4')
        self.app.call('v7-forget7',{'name':'openai'})
        self.assertFalse(self.app.call('state',{})['configured'])

    def test_ambiguous_import_does_not_overwrite(self):
        for directory in ['One_TalentScholar','Two_TalentScholar']:
            old=self.root/directory
            old.mkdir()
            (old/'accounts-v2.sqlite3').touch()
        self.assertRaises(RuntimeError,data_folder,self.root)
        self.assertFalse((self.root/'TalentScholar').exists())

    def test_profile_upgrade(self):
        old=self.root/'Old_TalentScholar'
        old.mkdir()
        name='accounts-v2.sqlite3'
        user=dict(email=FIRST,password='synthetic-test-user')
        tokens={}
        def protect(raw,entropy,decrypt=False):
            if decrypt:return tokens[raw,entropy]
            token=secrets.token_bytes(32)
            tokens[token,entropy]=raw
            return token
        with patch('talent.accounts.USE_WINDOWS_VAULT',False):
            accounts=Accounts(old/name,App)
            try:
                sid=accounts.dispatch('register',user,'')['token']
                accounts.dispatch('v7-demo',dict(enabled=True),sid)
                uid=accounts.sessions[sid][0]
                path=accounts.root/uid
            finally:accounts.close()
        domain=hashlib.pbkdf2_hmac('sha256',user['password'].encode(),V3_SALT_PREFIX+uid.encode(),600000)
        for name2,slot in [('.dpapi',b''),('.grok.dpapi',b'/grok')]:
            path.with_suffix(name2).write_bytes(protect(b'synthetic-test-credential',domain+slot))
        before={f:f.read_bytes() for f in old.rglob('*') if f.is_file()}
        with patch('socket.socket.connect_ex',return_value=1):
            new=data_folder(self.root)
        self.assertEqual(new.name,'TalentScholar')
        with patch('talent.accounts.USE_WINDOWS_VAULT',True),patch('talent.vault.dpapi',side_effect=protect):
            for i in range(2):
                accounts=Accounts(data_folder(self.root)/name,App)
                try:
                    sid=accounts.dispatch('login',user,'')['token']
                    state=accounts.dispatch('state',{},sid)['v7']
                    self.assertTrue(state['linked']['deepseek'] and state['linked']['grok'])
                    self.assertFalse(state['linked']['openai'])
                    self.assertEqual(state['rehearsal'],i==0)
                    accounts.dispatch('v7-demo',dict(enabled=False),sid)
                    self.assertTrue((accounts.root/(uid+'.grok.dpapi')).read_bytes().startswith(V4_HEADER))
                finally:accounts.close()
        self.assertTrue(all(f.read_bytes()==b for f,b in before.items()))
