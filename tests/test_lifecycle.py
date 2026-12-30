import base64,json,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from talent.accounts import Accounts,SignInRequired
from talent.server import App
from talent.contracts import Problem
from talent import coach92,lifecycle
from talent.pipeline import write,read

class Lifecycle(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'中文 路径'
        self.root.mkdir()
        self.path=self.root/'accounts-v2.sqlite3'
        self.a=Accounts(self.path,App)
        self.addCleanup(lambda:self.a.close())
        self.user=dict(email='worker@example.invalid',password='a demo password 012')
        self.t=self.a.dispatch('register',self.user,'')['token']
        self.uid=self.a.sessions[self.t][0]
        self.app=self.a.apps[self.uid]
        self.runop('coach92',op='developer',value=True)
        self.runop('v7-advisor',op='profile',mentor='顾问',intern='学员',tone='高效务实',enabled=True)
        self.runop('v7-advisor',op='teach',key='格式',value='先汇总结果')
        self.runop('desk-preferences',theme='light',left=250,right=420,ctrl=True)
        self.runop('v7-models',chat='flash',exec='flash',deepseek='fake-auth-key-0000',remember=False)
        self.runop('mail-config',service='qq',sender='mock@lab.invalid',password='fake')
        with self.app.db.db as db:
            write(db,'profile',dict(name='internal-name'))
            write(db,'crm:mock@lab.invalid',dict(events=['private-data']))
            write(db,'views6',[dict(name='secret-role')])
            write(db,'threads7',dict(main=dict(title='internal-thread')))
        for ends in ('.smtp.dpapi','.dpapi','.grok.dpapi','.before-v090-123.backup','.before-reset.backup','.sqlite3.reader90'):
            if not self.app.vault or not ends.endswith('.dpapi'):
                (self.a.root/(self.uid+ends)).write_text('old-secret')
    def runop(self,action,**kw):return self.a.dispatch(action,kw,self.t)
    def prepare(self,kind='reset'):
        return self.runop('account-life',kind=kind,stage='preview')
    def commit(self,kind='reset',**kw):
        if 'ticket' not in kw:kw['ticket']=self.prepare(kind)['ticket']
        args=dict(stage='confirm',confirm=True,password=self.user['password'],kind=kind)
        return self.runop('account-life',**dict(args,**kw))
    def verify(self,r):
        self.assertTrue(r['removed'])
        self.assertEqual(list(self.a.root.glob(self.uid+'.*')),[])
        path=Path(r['path'])
        self.assertEqual(path.parent,self.root)
        self.assertEqual(path.suffix,'.zip')
        self.assertNotIn(b'internal-name',path.read_bytes())
        self.assertFalse(list(self.root.glob('*.json')))
        self.assertRaises(SignInRequired,self.runop,'state')
        self.assertRaises(SignInRequired,self.commit,'reset',ticket='wrong')
    def test_reset_and_restore(self):
        r=self.commit()
        self.verify(r)
        self.t=r['token']
        s=self.runop('state')
        self.assertEqual(s['jobs'],[])
        self.assertFalse(s['sender'] or s['configured'])
        self.assertEqual(s['desk']['preferences']['theme'],'light')
        self.assertEqual(s['v7']['cfg']['chat'],'flash')
        self.assertEqual(s['v7']['advisor']['lessons'],[])
        self.assertEqual(s['v7']['advisor']['mentor'],'顾问')
        self.assertNotRegex(str(s),'internal-name|secret-role|mock@lab|internal-thread')
        raw=Path(r['path']).read_bytes()
        ticket=self.runop('archive3',op='begin',size=len(raw))['ticket']
        self.runop('archive3',op='chunk',ticket=ticket,offset=0,data=base64.b64encode(raw).decode())
        self.runop('archive3',op='inspect',ticket=ticket,password=self.user['password'])
        self.t=self.runop('archive3',op='restore',ticket=ticket,password=self.user['password'],confirm=True)['token']
        self.assertEqual(self.runop('state')['v7']['advisor']['lessons'][0]['value'],'先汇总结果')
        self.runop('logout')
        self.assertTrue(self.a.dispatch('login',self.user,'')['token'])
    def test_delete_and_new_user(self):
        other=self.a.dispatch('register',dict(self.user,email='other@example.org'),'')['token']
        self.a.dispatch('v7-advisor',dict(op='teach',key='个人',value='保留'),other)
        self.verify(self.commit('delete'))
        self.assertEqual(self.a.dispatch('state',{},other)['v7']['advisor']['lessons'][0]['value'],'保留')
        self.a.close()
        self.a=Accounts(self.path,App)
        self.assertRaises(Problem,self.a.dispatch,'login',self.user,'')
        self.t=self.a.dispatch('register',self.user,'')['token']
        self.assertNotEqual(self.a.sessions[self.t][0],self.uid)
        self.assertFalse(self.runop('state')['v7']['coach92']['dev'])
        self.assertNotIn('学员',str(self.runop('state')))
    def test_stale_or_wrong(self):
        ticket=self.prepare()['ticket']
        self.assertRaises(Problem,self.commit,'delete',ticket=ticket)
        self.assertRaises(Problem,self.commit,ticket=ticket)
        self.assertRaises(Problem,self.commit,password='incorrect password')
        self.assertRaises(Problem,self.commit,confirm=False)
        ticket=self.prepare()['ticket']
        self.runop('v7-advisor',op='teach',key='偏好',value='更短')
        self.assertRaises(Problem,self.commit,ticket=ticket)
        self.runop('coach92',op='developer',value=False)
        self.assertRaises(Problem,self.prepare)
        self.assertFalse(list(self.root.glob('*.json')))
    def test_disk_or_busy(self):
        c=self.prepare()
        Path(c['path']).write_text('existing')
        self.assertRaises(Problem,self.commit,ticket=c['ticket'])
        self.assertEqual(Path(c['path']).read_text(),'existing')
        with patch('talent.lifecycle.os.fsync',side_effect=OSError()):
            self.assertRaises(Problem,self.commit,'delete')
        with patch.object(self.app.campaign,'syncing',True):
            self.assertRaises(Problem,self.commit)
        self.assertEqual(len(list(self.root.glob('*.zip'))),1)
        self.assertEqual(self.runop('state')['v7']['advisor']['intern'],'学员')
    def test_retry_cleanup(self):
        with patch.object(lifecycle,'purge',return_value=False):
            r=self.commit('delete')
        self.assertFalse(r['removed'])
        self.a.close()
        self.a=Accounts(self.path,App)
        self.assertEqual(list(self.a.root.glob(self.uid+'.*')),[])
        self.assertTrue(self.a.dispatch('me',{},'')['first'])
        self.assertRaises(Problem,self.a.dispatch,'login',self.user,'')
