import io
import csv
import base64
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch,MagicMock

from talent.server import App
from talent.contracts import Problem
from talent.discovery import lookup,normalize_text
from talent.sources import Fusion
from talent import replies

OPEN=dict(label='Internal client secret',area='LLM 推理',publicTitle='推理工程师',city='北京',
          publicOrg='研究团队',keywords='KV Cache,Serving',pitch='团队负责长上下文性能。',query='KV Cache',
          internal='confidential token for testing only')
REQ=dict(text='KV cache',thread='main',mode='search',period='7',journal=False,offline=False,source='fusion',chat='pro',exec='flash')
WORK=dict(authors=['Avery Demo','Alex Sample','Empty Person'],title='KV Cache in Serving',venue='DemoConf',date='2026',
          url='https://doi.org/10.1111/demo',note='proceedings-article',reason='KV Cache')
A='avery@demo.example.edu'
B='avery@another.example.edu'
C='alex@demo.example.edu'

def hits(*addresses):
    return dict(status='review',calls=1,hits=[dict(email=a,title='Demo profile',url='https://people.example.edu/author',why='paper',strong=False,part='正文',excerpt='Demo') for a in addresses])

class Port:
    sender='test@demo.example.edu'
    service='gmail'
    password='synthetic-only'
    def __init__(self):
        self.sent=[]
        self.error=False
    def deliver(self,*v,mid=None):
        self.sent.append((mid,v))
        if self.error:raise TimeoutError()

class Recruitment(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.path=Path(self.folder.name)/'work.db'
        self.app=App(self.path)
        self.port=Port()
        self.app.outbox.configure(self.port)
        self.role=self.do('opening',**OPEN)['id']
        self.do('profile',name='Demo',specialty='AI Infra',wechat='mock-wechat')
        self.job=self.seed()

    def tearDown(self):
        self.app.close()
        self.folder.cleanup()

    def seed(self):
        job=self.app.db.new(dict(REQ,opening=self.role))
        self.app.db.update(job,'done','done',results=[WORK])
        self.app.db.save_research(job,{'state':'done'},[('0.0',hits(A.upper(),B)),('0.1',hits(C))])
        return job

    def do(self,act,**args):
        return self.app.call('desk-'+act,args)

    def prep(self,*items):
        return self.do('prepare',role=self.role,addresses=list(items))

    def approve(self,p,consent='send-reviewed'):
        return self.do('approve',token=p['token'],checked=[r['to'] for r in p['messages']],consent=consent)

    def wait(self,condition):
        for i in range(180):
            state=self.app.campaign.state()
            if condition(state):
                state['queue']=self.app.call('desk-dispatch-page',{})['rows']
                return state
            time.sleep(.015)
        self.fail(str(state))

    def test_addresses_and_personalization(self):
        self.seed()
        rows=self.do('directory')['rows']
        self.assertEqual(sorted(x['email'] for x in rows),sorted([A,B,C]))
        table=self.do('directory-export',format='csv')
        data=base64.b64decode(table['content']).decode('utf-8-sig')
        self.assertEqual(len(list(csv.reader(io.StringIO(data)))),4)
        self.assertRaises(Problem,self.prep,A,B)
        p=self.prep(A,A.upper(),C)
        self.assertEqual(len(p['messages']),2)
        body=p['messages'][0]['body']
        for value in ('AI Infra','DemoConf','Avery Demo','mock-wechat','KV Cache','北京','团队负责长上下文性能'):
            self.assertIn(value,body)
        self.assertNotIn('confidential',body)
        self.assertNotIn('Internal client',body)
        self.assertFalse(self.port.sent)
        self.assertRaises(Problem,self.do,'approve',token=p['token'],consent='send-reviewed',checked=[A])
        self.assertRaises(Problem,self.approve,p)
        self.assertFalse(self.port.sent)

    def test_send_once_and_resume(self):
        self.app.campaign.cooldown=time.monotonic()+60
        p=self.prep(A,C)
        self.approve(p)
        self.assertRaises(Problem,self.approve,p)
        self.do('control',op='pause')
        self.assertEqual(self.app.campaign.state()['counts']['paused'],2)
        self.assertRaises(Problem,self.prep,A)
        self.app.campaign.cooldown=0
        self.do('control',op='resume')
        s=self.wait(lambda x:x['counts'].get('accepted')==1)
        self.assertEqual(len(self.port.sent),1)
        self.assertEqual(self.port.sent[0][1][0],A)
        preview=self.app.outbox.review(A.upper(),'Another topic','Different body')
        self.assertRaises(Problem,self.app.outbox.confirm,preview['token'])
        self.do('archive',id=self.role,archive=True)
        self.assertEqual(self.app.campaign.state()['counts']['cancelled'],1)
        self.assertRaises(Problem,self.prep,C)
        self.do('archive',id=self.role,archive=False)
        self.prep(C)
        self.assertRaises(Problem,self.prep,A)
        self.assertTrue(s['queue'])

    def test_restart_and_suppress(self):
        self.app.campaign.cooldown=time.monotonic()+60
        self.approve(self.prep(A))
        self.do('block',email=A,enabled=True)
        self.assertRaises(Problem,self.prep,A)
        self.approve(self.prep(C))
        self.app.close()
        self.app=App(self.path)
        self.assertEqual(len(self.do('directory',fresh=True)['rows']),1)  # alternate suppressed with primary
        self.assertRaises(Problem,self.prep,B)
        self.assertEqual(self.app.campaign.state()['counts']['cancelled'],2)
        self.assertFalse(self.port.sent)

    def test_timeout_pause(self):
        self.port.error=True
        self.approve(self.prep(A,C))
        s=self.wait(lambda x:x['counts'].get('unknown')==1)
        self.assertEqual(s['counts']['paused'],1)
        self.assertRaises(Problem,self.prep,A)
        self.assertEqual(len(self.port.sent),1)

    def test_conflict(self):
        self.app.db.save_research(self.job,dict(state='done'),[('0.1',hits(A))])
        self.assertRaises(Problem,self.prep,A)
        self.assertTrue(next(r for r in self.do('directory')['rows'] if r['email']==A)['conflict'])

    def test_trial_does_not_send(self):
        j=self.app.call('submit',dict(REQ,opening=self.role,offline=True))['id']
        self.wait(lambda _:len(self.do('directory',trial=True,job=j)['rows'])>1)
        rows=self.do('directory',trial=True,job=j)['rows']
        p=self.do('prepare',trial=True,role=self.role,job=j,addresses=[rows[0]['email']])
        self.approve(p,'simulate')
        self.wait(lambda s:s['counts'].get('simulated')==1)
        self.assertEqual(self.port.sent,[])
        self.assertRaises(Problem,self.prep,rows[0]['email'])
        self.assertEqual(len(self.do('directory')['rows']),3)

    def test_reply_headers(self):
        self.approve(self.prep(A))
        self.wait(lambda s:s['counts'].get('accepted')==1)
        mid=self.port.sent[0][0]
        with patch('talent.replies.imaplib.IMAP4_SSL') as client:
            c=client.return_value.__enter__.return_value
            c.select.return_value=('OK',[b'1000'])
            headers=f'From: {A}\r\nIn-Reply-To: {mid}\r\n\r\n'.encode()
            c.fetch.return_value=('OK',[(b'',headers)])
            self.do('inbox')
            s=self.wait(lambda v:not v['syncing'])
            c.select.assert_called_with('INBOX',readonly=True)
            self.assertIn('BODY.PEEK',c.fetch.call_args.args[1])
            self.assertEqual(c.fetch.call_args.args[0],'801:1000')
            self.assertTrue(s['queue'][0]['reply'])
            c.fetch.return_value=('OK',[(b'',headers.replace(A.encode(),C.encode()))])
            self.assertEqual(replies.check(self.port,{mid:('id',A)}),[])

    def test_advanced_search(self):
        self.assertIn('test@lab.edu',normalize_text('{test,abc}@lab.edu'))
        fusion=Fusion()
        with patch.object(fusion.sources[0][1],'search',return_value=[WORK]),patch.object(fusion.sources[1][1],'search',return_value=[WORK]):
            self.assertEqual(fusion.search('KV Cache',{}),[WORK])
        with patch('talent.discovery.request',return_value={'results':[]}) as f:
            lookup('synthetic-key',WORK,0,threading.Event(),True)
            self.assertEqual(f.call_count,4)
            self.assertIn('site:github.io',str(f.call_args_list))
            self.assertNotIn('confidential',str(f.call_args_list))

    def test_pipeline_mock_remote(self):
        import json
        def provider(url,*,key=None,payload=None):
            if 'crossref' in url:
                return {'message':{'items':[{'DOI':'10.1111/mock-2026','title':['KV Cache in Serving'],
                       'author':[dict(name='Robin Demo'),dict(name='Unlisted Writer')],
                       'container-title':['ICLR'],'type':'proceedings-article'}]}}
            return {'choices':[{'message':{'content':json.dumps(dict(intent='search',brief='KV cache',
                 query='KV cache',summary='public',picks=[dict(id=1,reason='KV Cache')]))}}]}
        urls=[]
        def search(url,*,key=None,payload=None):
            urls.append(payload['query'])
            return {'results':[dict(url='https://research.demo.edu/robin',title='Robin Demo | Faculty',
             content='Robin Demo research university KV Cache in Serving robin.demo@demo.edu RobinDemo [at] demo [dot] edu')]}
        with patch('talent.providers.request',side_effect=provider) as upstream,patch('talent.arxiv.Arxiv.search',return_value=[]),patch('talent.discovery.request',side_effect=search):
            self.app.call('key',dict(key='synthetic-only-test-key',remember=False))
            j=self.app.call('submit',dict(REQ,opening=self.role,deep=True,contactLimit=8))['id']
            self.wait(lambda _:self.app.db.research(j)[0].get('state')=='done')
            rows=self.do('directory',job=j)['rows']
            self.assertEqual(sorted(r['email'] for r in rows),['robin.demo@demo.edu','robindemo@demo.edu'])
            self.assertIn('site:openreview.net',str(urls))
            self.assertNotIn('confidential',str(urls)+str(upstream.call_args_list))
            self.assertNotIn('mock-wechat',str(urls)+str(upstream.call_args_list))
            p=self.do('prepare',role=self.role,job=j,addresses=[rows[0]['email']])
            self.assertIn('缓存占用',p['messages'][0]['body'])
            self.assertEqual(self.port.sent,[])
            self.approve(p)
            self.wait(lambda x:x['counts'].get('accepted')==1)
            self.assertEqual(self.port.sent[0][1][0],rows[0]['email'])
            self.assertEqual(len(self.do('directory',job=j,fresh=True)['rows']),0)  # no second first-contact
            self.assertRaises(Problem,self.prep,rows[1]['email'])
            review=self.app.call('review',dict(to=rows[0]['email'].upper(),subject='Another subject',body='Sample'))
            self.assertRaises(Problem,self.app.call,'confirm',dict(token=review['token'],consent='send-one'))
            self.assertEqual(len(self.port.sent),1)

    def test_upgrade_preserves_and_indexes(self):
        import sqlite3
        self.app.close()
        with sqlite3.connect(self.path) as db:
            for table in ('contacts4','settings4','openings','suppression','dispatch4'):
                db.execute('DROP TABLE '+table)
        db.close()
        self.app=App(self.path)
        self.assertEqual(len(self.do('directory')['rows']),3)
        backup,=list(self.path.parent.glob('*.backup'))
        with sqlite3.connect(backup) as db:
            self.assertEqual(db.execute('PRAGMA quick_check').fetchone()[0],'ok')
            self.assertEqual(db.execute('select count(*) from leads').fetchone()[0],2)
            self.assertFalse(db.execute("select 1 from sqlite_master where name='contacts4'").fetchone())
        db.close()

    def test_deep_revisit_and_demo_role(self):
        from talent.enrich import targets
        self.assertNotIn('0.0',targets({'results':[WORK]},{},{'0.0':dict(status='none')},None,4))
        self.assertIn('0.0',targets({'results':[WORK]},{},{'0.0':dict(status='none')},None,4,True))
        self.assertNotIn('0.0',targets({'results':[WORK]},{},{'0.0':dict(status='none',deep=True)},None,4,True))
        fake=self.do('opening',demo=True,**OPEN)['id']
        self.assertRaises(Problem,self.do,'prepare',role=fake,addresses=[A])
        self.assertRaises(Problem,self.app.call,'submit',dict(REQ,opening=fake))
