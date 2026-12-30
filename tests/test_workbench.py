import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from talent import papers,pipeline
from talent.contracts import Problem
from talent.server import App
from test_campaign import OPEN,REQ

A='ada.demo@lab.example.edu'
B='ben.sample@lab.example.edu'
TITLE='Test Serving Study'
META=dict(url='https://arxiv.org/abs/2601.00001',authors=['Ada Demo','Ben Sample'],title=TITLE,reason='Research',date='2026',venue='Test')
XML=f'''<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><sourceDesc><biblStruct>
<analytic><title>{TITLE}</title>
<author><persName><forename>Ada</forename><surname>Demo</surname></persName><email>{A}</email><affiliation><orgName type="institution">Synthetic University</orgName></affiliation></author>
<author><persName><forename>Ben</forename><surname>Sample</surname></persName><email>{B}</email></author>
<email>nobody@lab.example.edu</email></analytic><idno type="DOI">10.1111/synthetic</idno></biblStruct></sourceDesc></fileDesc></teiHeader>
<text><email>another@lab.example.edu</email></text></TEI>'''.encode()
TEI=dict(kind='tei',file=base64.b64encode(XML).decode())

class Workbench(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.file=Path(self.tmp.name)/'app.db'
        self.app=App(self.file)
    def tearDown(self):
        self.app.close()
        self.tmp.cleanup()
    def do(self,action,**kw):
        return self.app.call('desk-'+action,kw)
    def seed(self):
        preview=self.do('paper-preview',**TEI)
        return self.do('import-commit',token=preview['token'],addresses=[A])['job']

    def test_trial_files_and_mail_boundary(self):
        docs=Path(__file__).resolve().parents[1]/'docs'
        data=lambda filename:base64.b64encode((docs/filename).read_bytes()).decode()
        p=self.do('import-preview',ext='csv',file=data('demo-contacts.csv'))
        self.assertEqual((p['added'],p['skipped'],p['repeats'],p['conflicts']),(5,1,1,1))
        p=self.do('paper-preview',kind='tei',file=data('demo-paper.tei.xml'))
        self.assertEqual(p['added'],2)
        addr=p['sample'][0]['email']
        self.do('import-commit',token=p['token'],addresses=[addr])
        role=self.do('opening',**OPEN)
        self.do('profile',name='Tester',specialty='Infra')
        with self.assertRaisesRegex(Problem,'演示地址'):self.do('prepare',role=role['id'],addresses=[addr])
        with self.assertRaisesRegex(Problem,'试用地址'):self.app.outbox.review(addr,'subject','body')

    def test_tei_scoped_and_approved(self):
        self.assertEqual(len(papers.parse_tei(XML)[2]),2)
        p=self.do('paper-preview',**TEI)
        self.assertEqual(p['sample'][0]['org'],'Synthetic University')
        self.assertFalse(self.do('directory')['rows'])
        with self.assertRaises(Problem):self.do('import-commit',token=p['token'],addresses=['unlisted@demo.edu'])
        self.seed()
        rows=self.do('directory',view='papers')['rows']
        self.assertEqual([v['email'] for v in rows],[A])
        self.assertFalse(rows[0]['verified'])
        self.assertEqual(rows[0]['paper'],'https://doi.org/10.1111/synthetic')
        self.assertEqual(self.do('paper-preview',**TEI)['duplicates'],1)
        self.do('profile',name='Demo',specialty='Test systems')
        role=self.do('opening',**OPEN)
        draft=self.do('prepare',addresses=[A],role=role['id'])['messages'][0]
        self.assertIn(TITLE,draft['body'])
        self.assertNotIn('Synthetic University',draft['body'])
        self.assertFalse(self.app.call('desk-dispatch-page',{})['rows'])

    def test_text_and_ambiguous(self):
        p=self.do('paper-preview',kind='paste',title=TITLE,authors='Ada Demo\nBen Sample',
                  text='Mail {ada.demo;ben.sample}＠lab.example.edu editor@lab.example.edu')
        self.assertEqual(p['added'],2)
        self.assertEqual(papers.associate(['Ada Demo','Ana Demo'],['ademo@demo.edu']),[])
        self.assertEqual(papers.associate(['Ada Demo'],['other@lab.example.edu']),[])
        self.assertEqual(papers.addresses('do not contact '+A),[])
        self.assertEqual(papers.addresses('ada.demo [at] lab.example [dot] edu'),[A])
        self.assertRaises(Problem,self.do,'paper-preview',kind='paste',authors='Ada Demo',text=A,title='Test',url='javascript:bad()')
        self.assertRaises(Problem,papers.parse_tei,b'<!DOCTYPE TEI><TEI/>')
        self.assertRaises(Problem,papers.parse_tei,b'not xml')
        self.assertEqual(self.do('paper-preview',kind='tei',file=base64.b64encode(XML.replace(B.encode(),A.encode())).decode())['conflicts'],1)

    def test_local_http_contract(self):
        with patch('talent.papers.http.client.HTTPConnection') as client:
            conn=client.return_value
            resp=conn.getresponse.return_value
            resp.status=200
            resp.read.return_value=b'true'
            self.assertTrue(self.do('paper-mode',enabled=True)['enabled'])
            conn.request.assert_called_with('GET','/api/isalive')
            resp.read.side_effect=[b"true",XML]
            r=self.do('paper-preview',kind='pdf',file=base64.b64encode(b'%PDF-synthetic').decode())
            self.assertEqual(r['added'],2)
            client.assert_called_with('127.0.0.1',8070,timeout=35)
            method,path,body,headers=conn.request.call_args.args
            self.assertEqual((method,path),('POST','/api/processHeaderDocument'))
            self.assertIn(b'name="consolidateHeader"\r\n\r\n0',body)
            self.assertIn(b'%PDF-synthetic',body)
            self.assertNotIn(b'authorization',body.lower())
            resp.status=302
            with self.assertRaises(Problem):papers.service()
            self.assertTrue(conn.close.called)

    def test_deep_pdf_bound_to_title_and_owner(self):
        parsed=papers.parse_tei(XML)
        self.assertEqual(papers.deep_hits(META,0,None,parsed,'')[0]['email'],A)
        self.assertFalse(papers.deep_hits(dict(META,title='Other title'),0,None,parsed,''))
        self.assertFalse(papers.deep_hits(dict(META,authors=['Ada Demo','Ada Demo']),0,None,parsed,''))
        page=dict(content='Ada Demo '+A+' Abstract '+B,url=META['url'])
        self.assertEqual(papers.deep_hits(META,0,page,None,'')[0]['email'],A)
        self.assertFalse(papers.deep_hits(META,1,page,None,''))
        import threading
        from talent.sources import paper_pdf
        stop=threading.Event()
        with patch('talent.sources.build_opener') as opener,patch('talent.papers.service',side_effect=[True,parsed]) as local,patch('talent.sources._last',0):
            opener.return_value.open.return_value.__enter__.return_value.read.return_value=b'%PDF-test'
            cache={};progress={}
            for _ in range(2):
                self.assertEqual(paper_pdf(META,cache,stop,progress)[0],parsed)
            self.assertEqual(progress['pdfRequests'],1)
            self.assertEqual(progress['pdfParsed'],1)
            self.assertEqual(local.call_count,2)
            self.assertEqual(opener.return_value.open.call_count,1)
            self.assertIsNone(paper_pdf(dict(META,url='http://127.0.0.1/'),{},stop,{})[0])
            self.assertIsNone(paper_pdf(META,{str(i):None for i in range(8)},stop,{})[0])
        with patch('talent.papers.service',side_effect=Problem('offline')):
            self.assertIsNone(paper_pdf(META,{},stop,progress)[0])
            self.assertTrue(progress['pdfOffline'])

    def test_real_enrich_flow_with_simulated_pdf(self):
        import time
        job=self.app.db.new(dict(REQ,deep=True))
        self.app.db.update(job,'done','done',results=[META])
        self.app.key='mock-key'
        with patch('talent.enrich.paper_page',return_value=None),patch('talent.enrich.paper_pdf',return_value=(papers.parse_tei(XML),META['url'])),patch('talent.discovery.request',return_value={'results':[]}),patch('talent.papers.service',return_value=True):
            self.do('paper-mode',enabled=True)
            self.app.call('find-emails',dict(id=job,deep=True,limit=4))
            for _ in range(100):
                p=self.app.db.research(job)[0]
                if p['state']!='running':break
                time.sleep(.01)
            self.assertEqual(p['state'],'done',p)
            self.assertEqual(p['paperHits'],2)
            rows=self.do('directory',job=job)['rows']
            self.assertEqual({r['email'] for r in rows},{A,B})
            self.assertTrue(all(not r['verified'] for r in rows))

    def test_timeline_and_private_views(self):
        self.seed()
        change=dict(email=A,rev=0,chosen='ready',due='2024-01-01',tag='Infra',note='internal-only')
        self.do('crm-edit',**change)
        with self.assertRaises(Problem):self.do('crm-edit',**change)
        with self.assertRaises(Problem):self.do('crm-edit',**dict(change,rev=1,due='2026-02-30'))
        self.do('crm-view',name='today',view='due',layout='board',q='Infra')
        self.app.close()
        self.app=App(self.file)
        self.assertEqual(self.app.campaign.state()['views'][0]['layout'],'board')
        row=self.do('directory',view='due',q='infra',stage='ready')['rows'][0]
        self.assertEqual(row['note'],'internal-only')
        self.assertEqual(self.app.campaign.state()['dueCount'],1)
        output=self.do('directory-export',format='csv',stage='ready')['content']
        self.assertNotIn('internal-only',base64.b64decode(output).decode())
        self.assertEqual(len(self.do('crm-history',email=A)['events']),1)
        self.assertFalse(self.do('directory',stage='talk')['rows'])
        self.do('block',email=A,enabled=True)
        self.assertFalse(self.do('directory',view='due')['rows'])
        self.assertEqual(self.do('directory')['rows'][0]['state'],'blocked')
        self.assertFalse(self.do('crm-view',name='today',delete=True)['views'])
        other=App(Path(self.tmp.name)/'other.db')
        try:
            self.assertRaises(Problem,other.call,'desk-crm-history',dict(email=A))
        finally:other.close()

    def test_reply_drives_stage_without_resending(self):
        self.seed()
        self.do('crm-edit',email=A,chosen='ready',rev=0)
        db=self.app.db.db
        with db:
            db.execute("INSERT INTO dispatch4 VALUES(?,?,?,?,?,?,?,?,?,?)",
                      ('msg','batch','role',A,'accepted',123,json.dumps({'subject':'Hello'}),'mid',0,''))
        self.assertEqual(self.do('directory')['rows'][0]['stage'],'sent')
        with db:db.execute("UPDATE dispatch4 SET reply='124'")
        self.assertEqual(self.do('directory',view='reply')['rows'][0]['stage'],'talk')
        self.assertIn('replied',[e.get('state') for e in self.do('crm-history',email=A)['events']])
        self.assertFalse(self.do('directory',fresh=True)['rows'])

