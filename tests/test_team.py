import json, tempfile, unittest, time
from pathlib import Path
from unittest.mock import patch
from talent.accounts import Accounts, SignInRequired
from talent.server import App
from talent.contracts import Problem
from talent import team, coach92

class TestTeam(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path=Path(t.name)/'共享 目录'/('TS-'+'5'*24)
        self.path.mkdir(parents=True)
        (self.path/team.MARK).write_text('TalentScholar/1 '+self.path.name)
        self.out=self.path/team.NAME
        self.a=Accounts(Path(t.name)/'demo.db',App)
        self.addCleanup(self.a.close)
        self.creds=dict(email='test@example.invalid',password='only for testing 123')
        self.t=self.a.dispatch('register',self.creds,'')['token']
        self.store=self.a.apps[self.a.sessions[self.t][0]].db
    def call(self,op,**keys):
        return self.a.dispatch('team1',dict(op=op,**keys),self.t)
    def preview(self,**keys):
        return self.call('preview',path=str(self.path),rev=self.call('status')['rev'],**keys)['ticket']
    def pair(self,**keys):
        return self.call('confirm',ticket=self.preview(**keys),confirm=True)
    def data(self):
        return json.loads(self.out.read_text(encoding='utf8'))
    def test_separation(self):
        self.assertRaises(SignInRequired,self.a.dispatch,'team1',dict(op='status'),'bad')
        self.assertFalse(self.call('status')['connected'])
        ticket=self.preview()
        self.assertFalse(self.out.exists())
        self.call('confirm',ticket=ticket,confirm=True)
        self.assertRaises(Problem,self.call,'confirm',ticket=ticket,confirm=True)
        self.assertIsNone(self.data()['intern'])
        self.assertNotIn(self.creds['password'],str(self.data()))
        other=self.a.dispatch('register',dict(self.creds,email='other@example.invalid'),'')['token']
        self.assertFalse(self.a.dispatch('team1',dict(op='status'),other)['connected'])
        self.assertRaises(Problem,self.a.dispatch,'team1',dict(op='preview',path=str(self.path),rev=self.a.dispatch('team1',dict(op='status'),other)['rev']),other)
        self.assertEqual(self.data()['email'],self.creds['email'])
    def test_probe_count_exit_login_revoke(self):
        self.pair()
        def response(*args,**kwargs):
            return dict(usage=dict(total_tokens=73),choices=[dict(message=dict(content='{"ok":true}'))])
        with patch('talent.providers.request',side_effect=response):
            self.a.dispatch('probe-new',dict(key='testing-123456789012345678901234567890',slots=['pro','flash']),self.t)
        team.count(self.store,0)
        self.a.dispatch('logout',{},self.t)
        d=self.data()
        self.assertEqual((d['tokens'],d['calls'],d['unknown']),(146,3,1))
        self.assertFalse(d['online'])
        self.assertNotIn('testing-',str(d))
        self.t=self.a.dispatch('login',self.creds,'')['token']
        self.assertEqual(self.data()['events'][0][1],'登录')
        self.assertTrue(self.pair(stop=True)['removed'])
        self.a.dispatch('logout',{},self.t)
        self.assertFalse(self.out.exists())
    def test_only_selected_text(self):
        teach=lambda v:self.a.dispatch('v7-advisor',dict(op='teach',key='核对',value=v),self.t)
        teach('先检查出处')
        self.pair(intern=True,selected=[0])
        self.assertEqual(coach92.parse(self.data()['intern'])['lessons'][0]['value'],'先检查出处')
        teach('变更后的内容')
        self.a.dispatch('logout',{},self.t)
        self.assertNotIn('变更后的内容',str(self.data()))
        self.assertNotIn('先检查出处',str(self.data()))
    def test_disconnect(self):
        self.pair()
        (self.path/team.MARK).unlink()
        self.a.dispatch('logout',{},self.t)
        self.t=self.a.dispatch('login',self.creds,'')['token']
        self.assertTrue(self.call('status')['error'])
        self.assertFalse(self.pair(stop=True)['removed'])
        self.assertFalse(self.call('status')['connected'])
    def test_retire(self):
        self.pair()
        self.a.dispatch('coach92',dict(op='developer',value=True),self.t)
        r=self.a.dispatch('account-life',dict(kind='reset',stage='preview'),self.t)
        self.t=self.a.dispatch('account-life',dict(kind='reset',stage='confirm',ticket=r['ticket'],confirm=True,password=self.creds['password']),self.t)['token']
        self.assertFalse(self.out.exists())
        self.assertFalse(self.call('status')['connected'])
    def test_bad_path(self):
        for v in [str(self.path.parent),'//bad/share','..',r'\\host\path']:
            self.assertRaises(Problem,team.directory,v)
        (self.path/team.MARK).unlink()
        self.assertRaises(Problem,self.preview)
