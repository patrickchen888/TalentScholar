import base64
import csv
import io
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from talent.server import App
from talent.accounts import Accounts,FIRST
from talent.contracts import Problem
from talent.discovery import evidence,lookup
from talent.enrich import targets
from talent.store import Store
from talent.vault import dpapi

NAME='Avery Fiction'
TITLE='Serving Fictional Models With KV Cache'
ORG='Synthetic University'
EMAIL='avery.fiction@demo.example.edu'
KEY='fake-key-for-contact-tests'
SOURCE=dict(authors=[NAME,'Demo Two'],affiliations={'0':ORG},title=TITLE,reason='主题',note='',url='https://doi.org/10.1234/demo',venue='Demo',date='2025')
PAGE=dict(title=NAME+' | Publications',url='https://research.example.edu/profile',content=f'{NAME}, {ORG}. Research. Email {EMAIL}. {TITLE}')
REQ=dict(thread='main',text='查推理优化作者',offline=False,mode='search',source='crossref',chat='pro',exec='flash',period='7',journal=False,contactLimit=4)

def lookup_hit(item):
    return evidence(item,NAME,TITLE,ORG)

class ContactTests(unittest.TestCase):
    def test_evidence(self):
        self.assertTrue(lookup_hit(PAGE)[0]['strong'])
        self.assertEqual(lookup_hit(dict(PAGE,content=PAGE['content'].replace('@',' [at] ').replace('.edu',' [dot] edu')))[0]['email'],EMAIL)
        self.assertFalse(lookup_hit(dict(PAGE,content='',snippet=PAGE['content']))[0]['strong'])
        self.assertFalse(lookup_hit(dict(PAGE,content=PAGE['content'].replace('avery.fiction','afiction')))[0]['strong'])
        for r in (dict(PAGE,url='javascript:alert(1)'),dict(PAGE,content='Researcher '+EMAIL.replace('avery.fiction','contact')),
                  dict(PAGE,content=PAGE['content']+' No recruiters'),dict(PAGE,title=TITLE,content=f'{NAME} and Demo Two. University. Corresponding author Demo Two demo.two@demo.example.edu'),
                  dict(PAGE,title='Another Name',content='Researcher at Another Lab. '+NAME+' '+EMAIL),
                  dict(PAGE,url='https://rocketreach.co/test')):
            self.assertEqual(lookup_hit(r),[])

    def test_multiple_and_empty(self):
        with patch('talent.discovery.request',return_value={'results':[PAGE,dict(PAGE,content=PAGE['content'].replace('@demo','@other'))]}) as fetch:
            row=lookup(KEY,SOURCE,0,threading.Event())
            self.assertEqual(row['status'],'review')
            self.assertEqual(len(row['hits']),2)
            self.assertTrue(fetch.call_args.kwargs['payload']['need_content'])
        with patch('talent.discovery.request',return_value={'results':[]}) as fetch:
            self.assertEqual(lookup(KEY,SOURCE,0,threading.Event())['status'],'none')
            self.assertEqual(fetch.call_count,2)

    def test_round_robin_and_cap(self):
        j=dict(results=[SOURCE,dict(SOURCE,authors=['Demo Three','Demo Four']),dict(SOURCE,reason='')])
        self.assertEqual(targets(j,{}, {},None,2),['0.0','1.0'])
        self.assertEqual(targets(j,{'0.0':{'email':'manual'}},{'1.0':{'status':'none'}},None,8),['0.1','1.1'])
        self.assertRaises(Problem,targets,j,{}, {},['42.0'],8)

    def test_backup_legacy(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'test.db'
            db=Store(p)
            job=db.new(REQ)
            db.update(job,'done','ok',results=[SOURCE])
            db.db.executescript('DROP TABLE leads; DROP TABLE batches;')
            db.close()
            db=Store(p)
            self.assertEqual(db.get(job)['state'],'done')
            db.close()
            backup=next(Path(folder).glob('*.backup'))
            raw=sqlite3.connect(backup)
            self.assertEqual(raw.execute('select count(*) from jobs').fetchone()[0],1)
            raw.close()

    def test_end_to_end(self):
        from talent.contracts import Reply,Tools,ModelRouter
        class Fake:
            def complete(self,model,system,payload):
                return Reply(dict(intent='search',query='KV Cache',brief='KV Cache',picks=[{'id':1,'reason':'KV'}]),1,model)
            def search(self,*args):return [SOURCE]
        with tempfile.TemporaryDirectory() as folder,patch('talent.discovery.request',return_value={'results':[PAGE]}) as fetch:
            app=App(Path(folder)/'test.db')
            try:
                app.engine.factory=lambda key:(ModelRouter({'deepseek':Fake()}),Tools({'crossref':Fake()}))
                app.call('key',{'key':KEY})
                job=app.call('submit',REQ)['id']
                def wait(status):
                    for _ in range(100):
                        r=app.call('state',{})['jobs'][0]
                        if r.get('batch',{}).get('state')==status:return r
                        time.sleep(.02)
                    self.fail(str(r))
                r=wait('done')
                self.assertEqual(r['people'][0]['row'][4],EMAIL)
                self.assertFalse(r['people'][0]['notes'])
                self.assertEqual(r['people'][1]['row'][4],'')
                self.assertEqual(fetch.call_count,3)
                self.assertNotIn(KEY,str(r))
                self.assertEqual(r['batch']['calls'],3)
                data=app.call('export',dict(id=job,kind='people',format='csv',ids=[0]))
                row=list(csv.reader(io.StringIO(base64.b64decode(data['content']).decode('utf-8-sig'))))[1]
                self.assertEqual(row[4],EMAIL)
                self.assertIn(PAGE['url'],row[-1])
                app.call('annotate',dict(id=job,ref='0.0',record=dict(email='manual@example.invalid',remark='SECRETREMARK')))
                fetch.side_effect=Problem('模拟限流')
                app.call('find-emails',dict(id=job,refs=['0.0','0.1']))
                r=wait('error')
                self.assertEqual(r['people'][0]['row'][4],'manual@example.invalid')
                self.assertNotIn('SECRETREMARK',str(fetch.call_args_list))
                self.assertEqual(r['batch']['total'],1)
                self.assertEqual(r['people'][1]['lead']['status'],'error')
            finally:
                app.close()

    def test_logout_stops_pending(self):
        with tempfile.TemporaryDirectory() as folder:
            app=App(Path(folder)/'test.db')
            ready=threading.Event()
            finish=threading.Event()
            def fake(*args,**kwargs):
                ready.set()
                finish.wait(1)
                return {'results':[]}
            try:
                with patch('talent.discovery.request',side_effect=fake) as f:
                    app.call('key',{'key':KEY})
                    job=app.db.new(REQ)
                    app.db.update(job,'done','ok',results=[SOURCE])
                    app.call('find-emails',dict(id=job))
                    self.assertTrue(ready.wait(1))
                    app.clear()
                    finish.set()
                    app.enrich.pool.shutdown()
                    self.assertEqual(app.db.research(job)[0]['state'],'stopped')
                    self.assertEqual(f.call_count,1)
            finally:app.close()

class KeyTests(unittest.TestCase):
    @patch('talent.accounts.USE_WINDOWS_VAULT',True)
    def test_local_persistence(self):
        # Pure test double. No cryptographic implementation or production secrets.
        cache={}
        def system(raw,entropy,decrypt=False):
            if decrypt:
                if (raw,entropy) not in cache:raise OSError()
                return cache[raw,entropy]
            marker=os.urandom(32)
            cache[marker,entropy]=raw
            return marker
        with tempfile.TemporaryDirectory() as folder,patch('talent.vault.dpapi',side_effect=system):
            path=Path(folder)/'accounts.db'
            creds=dict(email=FIRST,password='fictional-test-secret')
            acc=Accounts(path,App)
            try:
                t=acc.dispatch('register',creds,'')['token']
                acc.dispatch('key',dict(key=KEY),t)
                self.assertTrue(acc.dispatch('state',{},t)['remembered'])
                acc.dispatch('logout',{},t)
                other=acc.dispatch('register',dict(creds,email='test@example.invalid'),'')['token']
                self.assertFalse(acc.dispatch('state',{},other)['configured'])
                self.assertFalse(any(KEY.encode() in x.read_bytes() for x in Path(folder).rglob('*') if x.is_file()))
                acc.close()
                acc=Accounts(path,App)
                t=acc.dispatch('login',creds,'')['token']
                self.assertTrue(acc.dispatch('state',{},t)['remembered'])
                self.assertNotIn(KEY,str(acc.dispatch('state',{},t)))
                with patch('talent.server.probe',return_value={}) as p:
                    acc.dispatch('probe',dict(slots=['pro','flash']),t)
                    self.assertEqual(p.call_args.args[0],KEY)
                with patch('talent.vault.dpapi',side_effect=OSError()):
                    self.assertRaises(Problem,acc.dispatch,'key',dict(key=KEY+'2'),t)
                acc.dispatch('forget',{},t)
                acc.dispatch('logout',{},t)
                t=acc.dispatch('login',creds,'')['token']
                self.assertFalse(acc.dispatch('state',{},t)['configured'])
            finally:acc.close()

    @unittest.skipUnless(os.name=='nt','Windows DPAPI only')
    def test_real_windows_vault(self):
        data=dpapi(KEY.encode(),b'example')
        self.assertNotIn(KEY.encode(),data)
        self.assertEqual(dpapi(data,b'example',decrypt=True),KEY.encode())
        self.assertRaises(OSError,dpapi,data,b'other',decrypt=True)
