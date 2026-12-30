import base64
import csv
import io
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from xml.etree import ElementTree
import zipfile
from talent.accounts import Accounts, FIRST, SignInRequired
from talent.contracts import Problem
from talent.server import App
from talent.results import AUTHOR,PAPER,project,csv_bytes,xlsx

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'accounts.db'
        self.a=Accounts(self.path,App)
        self.call=self.a.dispatch
        self.cred={'email':FIRST,'password':'unit-test-only-123'}
        self.owner=self.call('register',self.cred,'')['token']

    def tearDown(self):
        self.a.close()
        self.tmp.cleanup()

    def sample(self):
        payload=dict(thread='main',text='推理优化',mode='search',offline=True,source='crossref',
                     period='all',journal=False,chat='pro',exec='flash')
        self.call('v7-demo',dict(enabled=True),self.owner)
        self.call('submit',payload,self.owner)
        for _ in range(50):
            j=self.call('state',{},self.owner)['jobs'][0]
            if j['people']:
                return j
            time.sleep(.02)
        self.fail('sample timed out')

    def test_two_accounts_and_private_export(self):
        a,b=self.owner,self.call('register',dict(self.cred,email='second@example.invalid'),'')['token']
        j=self.sample()
        self.call('key',{'key':'mock-0123456789','remember':False},a)
        self.call('mail-config',dict(service='qq',sender='unit@example.invalid',password='fake'),a)
        approval=self.call('review',dict(to='someone@example.invalid',subject='Hi',body='Draft'),a)
        self.assertRaises(Problem,self.call,'confirm',dict(token=approval['token'],consent='send-one'),b)
        record=dict(id=j['id'],ref='0.0',record={'remark':'=test','language':'本人确认','email':'candidate@example.invalid'})
        self.call('annotate',record,a)
        request=dict(id=j['id'],kind='people',ids=[0],format='csv')
        self.assertRaises(Problem,self.call,'export',request,b)
        self.assertRaises(Problem,self.call,'annotate',record,b)
        self.assertRaises(Problem,self.call,'cancel',{'id':j['id']},b)
        other=self.call('state',{},b)
        self.assertNotIn('mails',other)
        self.assertFalse(self.call('recent-mail',{},b)['rows'])
        self.assertEqual(self.call('desk-dispatch-page',{},b)['total'],0)
        self.assertFalse(other['v7']['rehearsal'])
        for k in ('sender','configured','jobs'):
            self.assertFalse(other[k])
        raw=base64.b64decode(self.call('export',request,a)['content'])
        rows=list(csv.reader(io.StringIO(raw.decode('utf-8-sig'))))
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0],AUTHOR)
        self.assertTrue(rows[1][-1].startswith("'=test"))
        self.assertEqual(rows[1][4],'candidate@example.invalid')
        self.assertRaises(Problem,self.call,'export',dict(request,ids=[-1]),a)
        self.call('logout',{},a)
        self.assertRaises(SignInRequired,self.call,'state',{},a)
        new=self.call('login',self.cred,'')['token']
        state=self.call('state',{},new)
        self.assertFalse(state['configured'] or state['sender'])
        self.assertEqual(state['jobs'][0]['people'][0]['notes']['remark'],'=test')
        self.assertRaises(Problem,self.call,'confirm',dict(token=approval['token'],consent='send-one'),new)

    def test_session_and_password(self):
        self.assertRaises(Problem,self.call,'register',self.cred,'')
        self.assertRaises(Problem,self.call,'login',dict(self.cred,password='wrong-password'),'')
        self.assertNotIn(self.cred['password'].encode(),self.path.read_bytes())
        t=self.call('login',dict(self.cred,email=FIRST.upper()),'')['token']
        self.assertRaises(SignInRequired,self.call,'state',{},self.owner)
        with patch('talent.accounts.time.monotonic',return_value=time.monotonic()+36000):
            self.assertRaises(SignInRequired,self.call,'state',{},t)

    def test_xlsx(self):
        j=self.sample()
        data=self.call('export',dict(id=j['id'],kind='both',format='xlsx'),self.owner)
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(data['content']))) as z:
            self.assertIsNone(z.testzip())
            for k in z.namelist():
                ElementTree.fromstring(z.read(k))
            for n,header in enumerate([AUTHOR,PAPER],1):
                tree=ElementTree.fromstring(z.read(f'xl/worksheets/sheet{n}.xml'))
                row=tree.find('.//{*}row')
                self.assertEqual([t.text for t in row.iter() if t.tag.endswith('}t')],header)

    def test_source_not_identity(self):
        r=dict(title='A&B',venue='Venue',date='2026-01-01',url='',authors=['Test A','Test B'],
               note='proceedings-article',citations=0,affiliations={'0':'Lab'})
        report=project(dict(results=[r,r],source='crossref',offline=False),{})
        self.assertEqual(len(report['people']),4)
        self.assertEqual(report['papers'][0][5],0)
        self.assertEqual(report['people'][0]['row'][1],'Lab')
        self.assertEqual(report['people'][0]['row'][6],'')
        self.assertIn('会议论文',report['papers'][0][3])
        self.assertIn(b"'@evil",csv_bytes([['@evil']]))
        z=zipfile.ZipFile(io.BytesIO(xlsx([('Test',[['=2+3','<bad>\0']])])))
        self.assertNotIn(b'<f>',z.read('xl/worksheets/sheet1.xml'))
