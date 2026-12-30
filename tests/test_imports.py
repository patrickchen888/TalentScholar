"""Synthetic contacts only, no external requests."""
import base64
import io
from pathlib import Path
import tempfile
import unittest
import zipfile

from talent.accounts import Accounts,FIRST
from talent.contracts import Problem
from talent.server import App
from talent.results import xlsx
from talent.imports import parse
from test_campaign import OPEN,Port

A='demo1@lab.example.edu'
B='demo2@lab.example.edu'
C='demo3@lab.example.edu'

def payload(text,ext='csv',**kwargs):
    raw=text.encode() if isinstance(text,str) else text
    return dict(file=base64.b64encode(raw).decode(),ext=ext,**kwargs)

class Lists(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.accounts=Accounts(Path(self.tmp.name)/'local.db',App)
        self.data=dict(email=FIRST,password='mock-only-12345')
        self.token=self.accounts.dispatch('register',self.data,'')['token']

    def tearDown(self):
        self.accounts.close()
        self.tmp.cleanup()

    def do(self,action,**kw):
        return self.accounts.dispatch('desk-'+action,kw,self.token)

    def preview(self,*args,**kw):
        return self.do('import-preview',**payload(*args,**kw))

    def save(self,p):
        return self.do('import-commit',token=p['token'])

    def test_csv_preview_commit_enrich_and_filter(self):
        p=self.preview(('团队清单\n人选姓名,公司,岗位,邮箱,备用邮箱\n示例甲,样本组,研发,'+A.upper()+','+B+'\n示例甲,,,'+A+',\n乙,,,x@bad,\n').encode('gb18030'))
        self.assertEqual((p['added'],p['skipped'],p['repeats']),(2,1,1))
        self.assertEqual(self.do('directory')['rows'],[])
        self.save(p)
        with self.assertRaises(Problem):self.save(p)
        self.assertEqual(len(self.do('directory',q='样本组')['rows']),2)
        row=self.do('directory',q='研发')['rows'][0]
        self.assertEqual((row['position'],row['org'],row['name'],row['papers']),('研发','样本组','示例甲',0))
        self.assertFalse(row['verified'])
        self.assertFalse(self.preview(A)['token'])
        self.assertEqual(self.preview('姓名,邮箱\n不同名,'+A)['conflicts'],1)
        self.assertEqual(self.preview('姓名,邮箱\n甲,'+C+'\n乙,'+C)['conflicts'],1)
        for fmt in ('csv','xlsx'):
            e=self.do('directory-export',format=fmt,q='Demo1')
            self.assertEqual(e['count'],1)
            self.assertEqual(self.do('import-preview',file=e['content'],ext=fmt)['duplicates'],1)

    def test_workbook_multi_sheet_and_unicode(self):
        book=xlsx([('一',[['First Name','Last Name','Company','Job Title','Work E-mail'],
                      ['Ada','Demo','研究院','ML',A+'；'+B]]),('二',[['电子邮箱'],[C]])])
        p=self.preview(book,'xlsx')
        self.assertEqual(p['added'],3)
        self.assertEqual(p['sample'][0]['name'],'Ada Demo')
        self.assertEqual(p['sample'][2]['name'],'')
        self.save(p)
        self.assertEqual(self.do('imports')['batches'][0]['count'],3)
        data='邮箱\t姓名\t职务\n'+C+'\t甲\t研究员'
        change=self.preview(data.encode('utf-16'))
        self.assertEqual(change['filled'],1)
        self.save(change)
        self.assertEqual(self.do('directory',q=C)['rows'][0]['name'],'甲')

    def test_shared_strings_sparse_formulas_and_hidden(self):
        raw=xlsx([('data',[['姓名','占位','邮箱'],['样例','','foo']]),('hidden',[['邮箱'],[B]])])
        buf=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw)) as source,zipfile.ZipFile(buf,'w') as z:
            for name in source.namelist():
                xml=source.read(name).decode()
                if name=='xl/workbook.xml':
                    xml=xml.replace('name="hidden"','name="hidden" state="hidden"')
                if name.endswith('sheet1.xml'):
                    xml=xml[:xml.index('<c r="B2"')]+'<c r="C2" t="s"><v>0</v></c></row><row r="3"><c r="A3" t="inlineStr"><is><t>乙</t></is></c><c r="C3"><f>fake()</f><v>'+C+'</v></c></row></sheetData></worksheet>'
                z.writestr(name,xml)
            z.writestr('xl/sharedStrings.xml','<sst><si><t>'+A+'</t></si></sst>')
        p=self.preview(buf.getvalue(),'xlsx')
        self.assertEqual([r['email'] for r in p['sample']],[A])
        self.assertEqual(p['skipped'],1)

    def test_import_to_invite_and_block(self):
        role=self.do('opening',**OPEN)['id']
        self.do('profile',name='顾问甲',specialty='AI')
        self.do('block',email=B,enabled=True)
        info=self.save(self.preview('Name,Title,Email\nDemo,工程师,"'+A+';'+B+'"\n,,'+C,role=role))
        rows=self.do('directory',role=role,fresh=True)['rows']
        self.assertEqual([r['email'] for r in rows],[C])
        with self.assertRaises(Problem):self.do('prepare',role=role,addresses=[A])
        with self.assertRaises(Problem):self.do('prepare',role=role,addresses=[B])
        self.do('block',email=B,enabled=False)
        with self.assertRaises(Problem):self.do('prepare',role=role,addresses=[A,B])
        app=next(iter(self.accounts.apps.values()))
        fake=Port()
        app.outbox.configure(fake)
        p=self.do('prepare',role=role,addresses=[A,C],job=info['job'])
        body=p['messages'][0]['body']
        self.assertIn('Demo',body)
        self.assertIn('工程师',body)
        self.assertNotIn('论文',body)
        self.assertNotIn(OPEN['internal'],body)
        self.assertTrue(p['messages'][1]['body'].startswith('您好！'))
        self.assertFalse(fake.sent)
        self.do('approve',token=p['token'],checked=[A,C],consent='send-reviewed')
        with self.assertRaises(Problem):self.do('prepare',role=role,addresses=[A])

    def test_isolation_prefs_relogin_and_expired_preview(self):
        self.assertEqual(self.accounts.dispatch('me',{},self.token)['role'],'admin')
        config=dict(left=300,right=490,theme='system',ctrl=True)
        self.do('preferences',**config)
        with self.assertRaises(Problem):self.do('preferences',**dict(config,left=-2))
        self.save(self.preview(A))
        p=self.preview(B)
        self.accounts.dispatch('logout',{},self.token)
        self.token=self.accounts.dispatch('register',dict(self.data,email='test@local.invalid'),'')['token']
        self.assertEqual(self.accounts.dispatch('me',{},self.token)['role'],'user')
        self.assertFalse(self.do('directory')['rows'])
        self.assertFalse(self.accounts.dispatch('state',{},self.token)['desk']['preferences'])
        with self.assertRaises(Problem):self.save(p)
        self.token=self.accounts.dispatch('login',self.data,'')['token']
        with self.assertRaises(Problem):self.save(p)
        self.assertEqual(self.accounts.dispatch('state',{},self.token)['desk']['preferences'],config)
        self.assertEqual(self.do('directory')['rows'][0]['email'],A)

    def test_chinese_split_and_combined(self):
        row=self.preview('姓,名,公司 · 职位,联系方式,顾问邮箱\n李,甲,示例学校 · 研究员,'+B+','+A)['sample']
        self.assertEqual(len(row),1)
        self.assertEqual((row[0]['name'],row[0]['org'],row[0]['position']),('李甲','示例学校','研究员'))
        with self.assertRaises(Problem):self.preview('负责人邮箱\n'+A)

    def test_trial_instructions(self):
        sample=(Path(__file__).resolve().parents[1]/'docs'/'TRIAL.md').read_text(encoding='utf8').split(chr(96)*3+'csv\n')[1].split(chr(96)*3)[0]
        p=self.preview(sample)
        self.assertEqual((p['added'],p['conflicts'],p['skipped'],p['repeats']),(4,1,1,1))

    def test_malformed_and_metadata(self):
        for text,fmt in [('abc','csv'),('broken','xlsx'),(A,'xls'),('姓名,邮箱,备注\n甲,,'+B,'csv'),
                         ('Name,Email,Recruiter Email\nFoo,bad,'+A,'csv'),('邮箱\n=HYPERLINK("'+A+'")','csv')]:
            with self.assertRaises(Problem):parse(payload(text,fmt))
        self.assertEqual(len(parse(payload('匿名,'+A+'\n匿名,'+B))[0]),2)
        self.assertEqual(parse(payload('姓名,邮箱\n=cmd,'+A))[0][A]['name'],'')
        self.assertEqual(len(parse(payload('Name,Email\nA,"'+A+';'+B+'"'))[0]),2)
