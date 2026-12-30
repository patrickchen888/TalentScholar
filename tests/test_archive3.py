"""Use only temporary workspaces, synthetic data and mock provider / Windows APIs."""
import base64,io,json,os,secrets,tempfile,unittest,zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from talent import archive,archive_schema as schema,archive_codec as codec,accounts,relay90
from talent.accounts import Accounts,SignInRequired
from talent.contracts import Problem
from talent.pipeline import write,read
from talent.server import App
from talent.mail import SMTPPort
from test_campaign import REQ,OPEN,A,B,WORK,hits
from test_release7 import CFG

class Archive3(unittest.TestCase):
    pwd='temporary-pass-000'
    email='archive@example.invalid'
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.connect('源 电脑')
    def connect(self,folder,email=None,pwd=None):
        (self.root/folder).mkdir()
        self.a=Accounts(self.root/folder/'users.db',App)
        self.addCleanup(self.a.close)
        self.t=self.a.dispatch('register',dict(email=email or self.email,password=pwd or self.pwd),'')['token']
    @property
    def app(self):return self.a.apps[self.a.sessions[self.t][0]]
    @property
    def db(self):return self.app.db.db
    def arc(self,op,**d):return self.a.dispatch('archive3',dict(op=op,**d),self.t)
    def save(self):
        p=self.arc('prepare')
        r=self.arc('export',ticket=p['ticket'],confirm=True,password=self.pwd)
        self.assertRaises(Problem,self.arc,'export',ticket=p['ticket'],confirm=True,password=self.pwd)
        return Path(r['path']).read_bytes()
    def preview(self,raw,pwd=None):
        t=self.arc('begin',size=len(raw))['ticket']
        for i in range(0,len(raw),524288):
            self.arc('chunk',ticket=t,offset=i,data=base64.b64encode(raw[i:i+524288]).decode())
        self.arc('inspect',ticket=t,password=pwd or self.pwd)
        return t
    def apply(self,t,pwd=None):
        old=self.t
        result=self.arc('restore',ticket=t,password=pwd or self.pwd,confirm=True)
        self.t=result['token']
        self.assertRaises(SignInRequired,self.a.dispatch,'state',{},old)
        return result
    def test_all_tables_credentials_rebind_and_roll_back(self):
        values={}
        def fake(value,entropy,decrypt=False):
            if decrypt:return values[entropy,value]
            raw=secrets.token_bytes(32);values[entropy,raw]=value
            return raw
        with patch('talent.accounts.USE_WINDOWS_VAULT',True),patch('talent.vault.dpapi',side_effect=fake),patch('talent.connect7.check',return_value=dict(smtp=True,imap=True)),patch.object(SMTPPort,'deliver') as delivery:
            self.connect('源设备2')
            app=self.app
            cf=dict(CFG,remember=True,openai='mock-openai-key-12345',alex='mock-alex-key-12345',deepseek='mock-deep-key-12345')
            app.call('v7-models',cf)
            app.call('v7-link-mail',dict(service='qq',sender='first@example.edu',password='testonly',remember=True))
            app.call('v7-advisor',dict(op='teach',key='格式',value='先写来源'))
            role=app.call('desk-opening',OPEN)['id']
            j=app.db.new(dict(REQ,opening=role))
            app.db.update(j,'done','done',answer='private result',results=[WORK])
            app.db.save_research(j,{'state':'done'},[('0.0',hits(A,B))])
            app.db.annotate(j,'0.0',{'email':A})
            mid=app.outbox.review('recipient@example.invalid','邮件主题','private single body')['token']
            app.outbox.confirm(mid)
            delivery.assert_called_once()
            with self.db:
                self.db.execute("INSERT INTO dispatch4 VALUES('m','b','r','p@example.invalid','accepted',1,?,'x',0,'')",(json.dumps(dict(subject='zz',body='private batch')),))
                self.db.execute("INSERT INTO suppression VALUES('prior@example.invalid')")
                relay90.inbound(self.db,[dict(ref=mid,id='r1',kind='mail',title='reply',text='private excerpt',who='recipient')])
                relay90.finish(self.db,relay90.log(self.db,'test','test','ok'),'done')
                write(self.db,'plans7',dict(p=dict(id='p',active=True,request={'offline':False},next=9999999999,history=[])))
            raw=self.save()
            totals=schema.counts(self.db)
            self.assertTrue(all(n>0 for n in totals.values()),totals)
            for word in [self.email,'private',cf['deepseek'],'testonly','先写来源']:self.assertNotIn(word.encode(),raw)
            identity=schema.identity(self.db)
            self.connect('目标 设备',pwd='different password 121')
            with self.db:
                self.db.execute("INSERT INTO suppression VALUES('new@example.invalid')")
                write(self.db,'local3','local-only')
            result=self.apply(self.preview(raw),'different password 121')
            self.assertEqual(schema.identity(self.db),identity)
            totals['suppression']+=1
            self.assertEqual(schema.counts(self.db),totals)
            self.assertFalse(read(self.db,'plans7',{})['p']['active'])
            self.assertEqual(self.app.call('desk-message',dict(id=mid))['body'],'private single body')
            self.assertIn('private excerpt',self.db.execute("SELECT content FROM relay90 WHERE id='r1'").fetchone()[0])
            self.assertEqual(self.app.db.get(j)['answer'],'private result')
            self.assertEqual(self.app.key,cf['deepseek'])
            self.assertEqual(self.app.extra['openai'],cf['openai'])
            self.assertEqual(self.app.outbox.port.password,'testonly')
            self.assertEqual(delivery.call_count,1)
            self.apply(self.preview(Path(result['path']).read_bytes(),'different password 121'),'different password 121')
            self.assertEqual(read(self.db,'local3',None),'local-only')
            self.assertFalse(self.app.key)
    def test_multi_chunk_and_more_than_recent(self):
        with self.db:
            write(self.db,'synthetic3',base64.b64encode(os.urandom(700000)).decode())
            for i in range(330):self.db.execute("INSERT INTO mail VALUES(?,?,'accepted',?,?,?)",(str(i),i,str(i),self.email,str(i)))
        raw=self.save()
        self.assertGreater(len(raw),524288)
        self.connect('target')
        self.apply(self.preview(raw))
        self.assertEqual(self.app.call('desk-dispatch-page',{})['total'],330)
    def test_mismatch_wrong_and_corrupt(self):
        raw=self.save()
        self.assertRaises(Problem,self.preview,raw,'wrong password 123')
        self.assertRaises(Problem,self.preview,raw[:177]+bytes([raw[177]^1])+raw[178:])
        self.assertRaises(Problem,self.preview,raw[:-50])
        self.connect('other',email='different@example.invalid')
        self.assertRaises(Problem,self.preview,raw)
        self.assertEqual(schema.counts(self.db)['jobs'],0)
    def test_replay_stale_or_wrong_password(self):
        raw=self.save()
        t=self.preview(raw)
        with self.db:write(self.db,'now','new')
        self.assertRaises(Problem,self.apply,t)
        self.assertRaises(Problem,self.apply,t)
        self.assertRaises(Problem,self.apply,self.preview(raw),'wrong password 888')
        self.assertEqual(read(self.db,'now',None),'new')
    def test_version_and_unexpected_table(self):
        with self.db:records=list(schema.records(self.db,self.email,{}))
        records[0]['schema']=2
        f=io.BytesIO()
        codec.encode(f,records,self.pwd)
        self.assertRaises(Problem,self.preview,f.getvalue())
        with self.db:self.db.execute('CREATE TABLE unexpected(id TEXT)')
        self.assertRaises(Problem,self.save)
    def test_duplicate_members_or_wrong_offsets(self):
        raw=self.save()
        f=io.BytesIO(raw)
        with zipfile.ZipFile(f,'a') as z:z.writestr('../bad',b'bad')
        self.assertRaises(Problem,self.preview,f.getvalue())
        t=self.arc('begin',size=len(raw))['ticket']
        self.assertRaises(Problem,self.arc,'chunk',ticket=t,offset=1,data='YQ==')
        self.assertFalse(self.a.archives)
    def test_staging_failure_keeps_original_and_cleanup(self):
        raw=self.save()
        t=self.preview(raw)
        uid=self.a.sessions[self.t][0]
        with patch.object(self.a,'factory',side_effect=OSError()):self.assertRaises(Problem,self.apply,t)
        self.assertEqual(self.a.sessions[self.t][0],uid)
        self.assertFalse(self.a.db.execute('SELECT * FROM cleanup').fetchall())
        self.assertEqual(len(list(self.a.root.glob('*.sqlite3'))),1)
    def test_reopen_and_no_queue_replay(self):
        with self.db:self.db.execute("INSERT INTO dispatch4 VALUES('id','b','r','dummy@example.invalid','paused',1,'{}','x',0,'')")
        raw=self.save()
        self.connect('target')
        self.apply(self.preview(raw))
        self.assertEqual(self.db.execute('SELECT state FROM dispatch4').fetchone()[0],'cancelled')
        self.a.dispatch('logout',{},self.t)
        self.t=self.a.dispatch('login',dict(email=self.email,password=self.pwd),'')['token']
        self.assertEqual(schema.counts(self.db)['dispatch4'],1)
