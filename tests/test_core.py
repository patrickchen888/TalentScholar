import http.client
import json
import tempfile
import threading
import time
import unittest
from email import message_from_bytes
from pathlib import Path
from unittest.mock import patch
from talent.contracts import ModelRouter, Tools, Reply, Problem
from talent.providers import Crossref, DeepSeek, WebSearch, request, dates
from talent.engine import Engine, checked, probe
from talent.mail import Outbox, validate
from talent.server import App,Server
from talent.store import Store

REQ=dict(thread='test',text='查找推理调度论文',offline=False,mode='search',source='crossref',
         chat='pro',exec='flash',period='30',journal=True)
ROW=dict(title='Inference Scheduling',authors=['Test A'],url='https://doi.org/10.1234/one',
         date='2025',venue='Test',note='journal-article')

class Fake:
    def __init__(self):
        self.calls=[]
        self.sent=[]
        self.sender='test@example.invalid'
        self.fail=False

    def complete(self,model,system,payload):
        self.calls.append((model,payload))
        if 'evidence' in payload and self.fail:
            raise Problem('排序中断')
        return Reply(dict(intent='search',query='LLM scheduling',brief='task',ok=True,
            summary='ready',subject='交流',body='您好',answer='可以',picks=[
            {'id':1,'reason':'排序依据','url':'https://bad.invalid'},{'id':3},{'id':1}]),10,model)

    def search(self,q,options):
        return [dict(ROW)]

    def factory(self,key):
        return ModelRouter({'deepseek':self}), Tools({'crossref':self})

    def deliver(self,*args):
        self.sent.append(args)
        if self.fail:
            raise TimeoutError()

class TestRuntime(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/'db'
        self.db=Store(self.path)
        self.f=Fake()
        self.e=Engine(self.db,self.f.factory)
        self.box=Outbox(self.db)
        self.box.configure(self.f)

    def tearDown(self):
        self.e.pool.shutdown()
        self.db.close()
        self.temp.cleanup()

    def run_job(self,**opts):
        id=self.e.submit(REQ|opts,'private-test-key')['id']
        for _ in range(150):
            j=self.db.get(id)
            if j['state'] not in ('queued','running'):
                return j
            time.sleep(.01)
        self.fail('timeout')

    def test_search(self):
        j=self.run_job()
        self.assertEqual(j['state'],'done')
        self.assertEqual(j['tokens'],30)
        self.assertEqual(len(j['results']),1)
        self.assertEqual(j['results'][0]['url'],ROW['url'])
        self.assertNotIn('Test A',str(self.f.calls))
        self.assertEqual([x[0] for x in self.f.calls],['deepseek-v4-pro','deepseek-flash','deepseek-flash'])
        self.assertNotIn(b'private-test-key',self.path.read_bytes())

    def test_second_turn(self):
        self.run_job()
        self.run_job(text='只看调度',mode='chat')
        self.assertEqual(len(self.f.calls[-1][1]['history']),1)
        self.run_job(mode='chat',thread='other')
        self.assertEqual(self.f.calls[-1][1]['history'],[])

    def test_ranking_failure(self):
        self.f.fail=True
        j=self.run_job()
        self.assertEqual(j['state'],'failed')
        self.assertEqual(j['results'][0],ROW)

    def test_draft_no_send(self):
        j=self.run_job(mode='draft')
        self.assertEqual(j['draft']['subject'],'交流')
        self.assertFalse(self.f.sent)

    def test_local_only(self):
        with patch('talent.providers.request',side_effect=AssertionError):
            self.assertEqual(self.run_job(offline=True)['state'],'done')
            self.assertEqual(self.f.calls,[])

    def test_interrupted(self):
        id=self.db.new(REQ)
        self.db.close()
        self.db=Store(self.path)
        self.assertEqual(self.db.get(id)['state'],'interrupted')

    def test_block_and_cancel(self):
        id=self.db.new(REQ)
        with self.assertRaises(Problem):
            self.db.new(REQ)
        self.e.cancel(id)
        self.assertFalse(self.db.update(id,'done','late'))
        self.assertEqual(self.db.get(id)['state'],'cancelled')

    def test_invalid(self):
        for kwargs in [dict(source='file'),dict(exec='other'),dict(text='13812345678'),
                       dict(text='name@example.com'),dict(text='sk-123456781234'),dict(offline='false')]:
            with self.assertRaises(Problem):
                checked(REQ|kwargs)
        with self.assertRaises(Problem):
            self.e.submit(REQ,'')
        with self.assertRaises(Problem):
            request('https://other.invalid/',key='test')

    def test_approval(self):
        m=self.box.review('r@example.invalid','hello','body')
        self.assertEqual(self.f.sent,[])
        with self.assertRaises(Problem):
            self.box.confirm('unknown')
        self.box.confirm(m['token'])
        with self.assertRaises(Problem):
            self.box.confirm(m['token'])
        with self.assertRaises(Problem):
            self.box.confirm(self.box.review('r@example.invalid','hello','body')['token'])
        self.assertEqual(len(self.f.sent),1)
        self.assertEqual(self.db.mails()[0]['state'],'accepted')

    def test_unknown(self):
        self.f.fail=True
        with self.assertRaises(Problem):
            self.box.confirm(self.box.review('r@example.invalid','hello','body')['token'])
        self.assertEqual(self.db.mails()[0]['state'],'unknown')
        with self.assertRaises(Problem):
            validate('Hi\nBcc: bad','hello')

    def test_expiry_and_disconnect(self):
        d=self.box.review('r@example.invalid','hello','body')
        with patch('talent.mail.time.monotonic',return_value=10**12),self.assertRaises(Problem):
            self.box.confirm(d['token'])
        d=self.box.review('r@example.invalid','hello','body')
        self.box.configure(None)
        with self.assertRaises(Problem):
            self.box.confirm(d['token'])

    def test_probe(self):
        self.assertIn('deepseek-flash',probe('test',['pro','flash'],self.f.factory)['status'])
        self.assertEqual(len(self.f.calls),2)

    def test_dates(self):
        a,b=dates('7')
        self.assertEqual((b-a).days,6)
        self.assertEqual(dates('week')[0].weekday(),0)

    @patch('talent.providers.request')
    def test_crossref(self,r):
        item={'title':['X'],'author':[{'given':'A','family':'B'}],'DOI':'10.1111/a',
            'type':'journal-article','container-title':['Journal'],'published':{'date-parts':[[2026,12,8]]}}
        r.return_value={'message':{'items':[item,item,dict(item,DOI='10.2222/x',type='other')]}}
        rows=Crossref().search('LLM',REQ)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['date'],'2026-12-08')
        self.assertEqual(rows[0]['authors'],['A B'])
        self.assertIn('from-pub-date',r.call_args.args[0])

    @patch('talent.providers.request')
    def test_web(self,r):
        r.return_value={'results':[{'url':'javascript:alert(1)'},{'url':'https://example.org/','title':'T'}]}
        self.assertEqual(len(WebSearch('test').search('test',{})),1)
        self.assertTrue(r.call_args.args[0].endswith('/v1/tools/search'))

    @patch('talent.providers.request')
    def test_ds(self,r):
        r.return_value={'choices':[{'message':{'content':'{"ok":true}'}}],'usage':{'total_tokens':7}}
        self.assertTrue(DeepSeek('x').complete('deepseek-flash','probe',{}).data['ok'])
        self.assertEqual(r.call_args.kwargs['payload']['response_format']['type'],'json_object')
        r.return_value={}
        with self.assertRaises(Problem):
            DeepSeek('x').complete('deepseek-flash','probe',{})

    def test_http(self):
        server=Server(Path(self.temp.name)/'http.db',0)
        th=threading.Thread(target=server.serve_forever,daemon=True)
        th.start()
        try:
            auth=""
            def post(action,data,origin='http://'+server.host):
                c=http.client.HTTPConnection(server.host)
                c.request('POST','/api/'+action,json.dumps(data),{'Content-Type':'application/json',
                    'Origin':origin,'X-TS-Session':server.token,'X-TS-Auth':auth})
                res=c.getresponse()
                return res.status,res.read()
            self.assertEqual(post('state',{},'https://untrusted.invalid')[0],403)
            self.assertEqual(post('state',{})[0],401)
            auth=json.loads(post('register',{'email':'owner@example.invalid','password':'fake-password-for-unit-test'})[1])['token']
            self.assertEqual(post('key',{'key':'private-test-secret'})[0],200)
            self.assertNotIn(b'private-test-secret',post('state',{})[1])
            self.assertEqual(post('confirm',{'token':'bad'})[0],400)
        finally:
            server.shutdown()
            server.server_close()
            server.app.close()
