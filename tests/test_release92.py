"""Release candidate. All accounts, credentials and works are fictitious."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json, unittest
from contextlib import closing
from talent import evidence92 as rank,coach92 as coach,advisor75 as advisor,pipeline
from talent.accounts import Accounts
from talent.server import App
from talent.contracts import Problem,Reply
from talent.enrich import targets
import test_release73 as old

class Experiments(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'test.db'
        self.app=App(self.path)
        self.addCleanup(lambda:self.app.close())
    def op(self,op,**kw):
        return self.app.call('coach92',dict(op=op,**kw))
    def rev(self):
        return self.op('status')['revision']
    def job(self,**kw):
        r=dict(old.REQ,text='查论文',thread='worker')
        r.update(kw)
        k=self.app.db.new(r)
        rows=[dict(old.work('Candidate demo '+str(i)),reason='test',project=i%2==1) for i in range(6)]
        self.app.db.update(k,'done','ok',intent='search',results=rows,answer='fake')
        return k
    def feedback(self):
        k=self.job()
        for i in range(6):
            self.op('rate',job=k,index=i,sign=1 if i%2==0 else -1)
        return k
    def test_shadow_does_not_publish(self):
        self.feedback()
        s=self.op('status')
        c=s['candidate']
        self.assertTrue(c['ok'])
        self.assertGreater(c['new'],c['old'])
        self.assertEqual(c['held'],2)
        self.assertEqual(s['weights'],rank.DEFAULT)
        self.assertRaises(Problem,self.op,'publish',revision=self.rev())
        self.assertNotIn('Candidate',str(coach.load(self.app.db.db)))
    def test_activate_persist_pause_and_undo(self):
        k=self.feedback()
        s=self.op('status')
        self.op('publish',revision=s['revision'],confirm=True)
        self.app.close()
        self.app=App(self.path)
        self.assertEqual(self.op('status')['weights'],s['candidate']['weights'])
        w=self.app.db.get(k)['results'][:2]
        rank.order(w,'技术方向',rank.DEFAULT)
        self.assertTrue(w[0]['project'])
        rank.order(w,'技术方向',coach.active(self.app.db.db))
        self.assertFalse(w[0]['project'])
        self.app.call('v7-advisor',dict(op='profile',intern='',mentor='',tone='专业可靠',enabled=False))
        self.assertEqual(coach.active(self.app.db.db),rank.DEFAULT)
        self.assertRaises(Problem,self.op,'rate',job=k,index=0,sign=1)
        self.op('undo',revision=self.rev(),confirm=True)
        self.assertEqual(self.op('status')['weights'],rank.DEFAULT)
    def test_duplicate_and_retraction(self):
        k=self.feedback()
        rev=self.rev()
        self.op('rate',job=self.job(),index=1,sign=-1)
        self.assertEqual(self.op('status')['no'],3)
        self.assertRaises(Problem,self.op,'publish',revision=rev,confirm=True)
        self.op('rate',job=k,index=1,sign=0)
        self.assertIsNone(self.op('status')['candidate'])
        self.assertRaises(Problem,self.op,'publish',revision=self.rev(),confirm=True)
        self.op('reset',revision=self.rev(),confirm=True)
        self.assertEqual(self.op('status')['yes'],0)
    def test_bad_holdout_blocks(self):
        x,y=[1,0,0,0,0,0],[0,1,0,0,0,0]
        events=[dict(x=f,sign=sign) for f,sign in [(x,1),(y,-1)]+[(x,-1),(y,1)]*2]
        c=rank.evolve(rank.DEFAULT,events)
        self.assertGreater(c['after'],c['before'])
        self.assertLess(c['new'],c['old'])
        self.assertFalse(c['ok'])
    def test_reject_untrusted_sources(self):
        for overrides in (dict(offline=True),dict(material81=True),dict(scheduled=True),dict(thread='side_abc'),dict(local75=True)):
            self.assertRaises(Problem,self.op,'rate',job=self.job(**overrides),index=1,sign=1)
        k=self.job()
        for idx in (-1,6,True,{},'0'):
            self.assertRaises(Problem,self.op,'rate',job=k,index=idx,sign=1)
        self.assertEqual(self.op('status')['yes'],0)
    def test_original_query_and_survey(self):
        rows=[dict(old.work(t),reason='x') for t in ['A systematic review of LLM serving','A new KV cache scheduler benchmark']]
        rank.order(rows,'找推理优化工程师',rank.DEFAULT)
        self.assertNotIn('reason',rows[1])
        self.assertIn('review91',rows[1])
        self.assertEqual(targets(dict(results=rows,source='all'),{}, {},None,4),['0.0'])
        rows=[dict(old.work('Survey of serving'),reason='yes')]
        rank.order(rows,'找推理优化综述',rank.DEFAULT)
        self.assertEqual(rows[0]['reason'],'yes')
        rank.order(rows,'找推理优化',rank.DEFAULT,True)
        self.assertEqual(rows[0]['reason'],'yes')
    def test_ranking_in_live_engine(self):
        f=old.Application()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.src.fn=lambda q,o:[old.work(t) for t in ['KV Cache systematic review','KV Cache scheduling','KV Cache benchmark throughput']]
        j,_=f.wait(f.app.call('submit',dict(old.REQ,text='推理优化工程师',contactLimit=0))['id'])
        self.assertEqual(j['results'][0]['title'],'KV Cache benchmark throughput')
        self.assertIn('review91',j['results'][-1])
        self.assertIn('相关来源 2',j['answer'])
    def test_followup_substance(self):
        question='团队提升40%，本人只做测试。值得约技术电话吗？'
        answer=advisor.followup(question,'蓝杉 · 只有测试证据。\n值得约技术电话吗？')
        self.assertTrue(answer.startswith('蓝杉'))
        self.assertIn('基准',answer)
        self.assertEqual(len(answer.splitlines()),2)
        self.assertEqual(advisor.followup(question,'先问实验条件。'),'先问实验条件。')
    def test_disabled_api_and_forged_file(self):
        for op in ('inspect','import','export'):
            self.assertRaises(Problem,self.op,op,revision=self.rev())
        self.op('developer',value=True)
        raw=self.op('export',revision=self.rev())['file']
        for bad in ('{}',None,raw.replace('专业可靠','高效务实'),'[]','{"a":1,"a":1}','['*4096,'x'*196609):
            self.assertRaises(Problem,coach.parse,bad)
        for patch_data in (dict(code='x'),dict(mentor='me'),dict(email='x'),dict(intern='sk-test0123456789'),dict(weights=[True]*6),dict(weights=[100]*6),
                           dict(lessons=[dict(key='a',value='b')]*2),dict(lessons=[dict(key='a',value='x@example.org')]),dict(intern='<script>')):
            p=json.loads(raw)
            p['data'].update(patch_data)
            p['sha256']=coach.digest(p['data'])
            self.assertRaises(Problem,coach.parse,json.dumps(p))
        self.assertFalse(self.app.state7()['advisor']['lessons'])
    def test_private_rules_and_toggles(self):
        self.op('developer',value=True)
        self.app.call('v7-advisor',dict(op='teach',key='内部',value='https://example.org'))
        rev=self.rev()
        self.assertRaises(Problem,self.op,'export',revision=rev,selected=[0])
        self.op('developer',value=False)
        self.assertNotIn('logs',self.op('status'))
        self.assertRaises(Problem,self.op,'export',revision=self.rev())
    def test_profile_change_invalidates_preview(self):
        self.op('developer',value=True)
        rev=self.rev()
        raw=self.op('export',revision=rev)['file']
        review=self.op('inspect',revision=rev,file=raw)
        self.app.call('v7-advisor',dict(op='teach',key='格式',value='先给结论'))
        self.assertRaises(Problem,self.op,'import',file=raw,check=review['check'],revision=rev,confirm=True)
    def test_new_name_not_replaced_by_rollback(self):
        self.op('developer',value=True)
        rev=self.rev()
        raw=self.op('export',revision=rev)['file']
        review=self.op('inspect',revision=rev,file=raw)
        self.op('import',file=raw,check=review['check'],revision=rev,confirm=True)
        self.app.call('v7-advisor',dict(op='profile',intern='小林',mentor='',tone='专业可靠',enabled=True))
        self.assertFalse(self.op('status')['undo'])
        self.assertRaises(Problem,self.op,'undo',revision=self.rev(),confirm=True)
    def test_forget_cannot_be_undone_via_import(self):
        self.op('developer',value=True)
        self.app.call('v7-advisor',dict(op='teach',key='格式',value='先给结论'))
        rev=self.rev()
        raw=self.op('export',revision=rev)['file']
        review=self.op('inspect',revision=rev,file=raw)
        self.op('import',file=raw,check=review['check'],revision=rev,confirm=True)
        self.app.call('v7-advisor',dict(op='forget',key='格式'))
        self.assertRaises(Problem,self.op,'undo',revision=self.rev(),confirm=True)
        self.assertNotIn('先给结论',str(coach.load(self.app.db.db)))

class Colleagues(unittest.TestCase):
    def test_transfer_two_independent_workspaces(self):
        with TemporaryDirectory() as tmp, closing(Accounts(Path(tmp)/'local.db',App)) as auth:
            def create(n):
                token=auth.dispatch('register',dict(email=n+'@example.org',password='only-for-test-credentials'),'')['token']
                return lambda action,**d:auth.dispatch(action,d,token)
            a,b=create('one'),create('two')
            self.assertEqual(a('me')['role'],'admin')
            self.assertEqual(b('me')['role'],'user')
            a('key',key='fake-key-for-user-one',remember=False)
            a('mail-config',service='qq',sender='sender@example.org',password='mock')
            a('v7-advisor',op='profile',intern='Lumi',mentor='保密导师',enabled=True,tone='高效务实',share=True)
            a('v7-advisor',op='teach',key='格式',value='先给结论')
            a('v7-advisor',op='teach',key='不要导出',value='仅本机可见')
            a('coach92',op='developer',value=True)
            rev=a('coach92',op='status')['revision']
            minimal=a('coach92',op='export',revision=rev)['file']
            raw=a('coach92',op='export',revision=rev,selected=[1],name=True)['file']
            self.assertNotIn('Lumi',minimal)
            self.assertNotIn('先给结论',minimal)
            for private in ('保密导师','仅本机可见','sender','fake-key','example.org','mock','share','mentor'):
                self.assertNotIn(private,raw)
            self.assertFalse(b('state')['configured'])
            self.assertFalse(b('coach92',op='status')['dev'])
            b('v7-advisor',op='profile',mentor='同事',intern='乙',tone='专业可靠',enabled=True)
            b('v7-advisor',op='teach',key='格式',value='简洁')
            b('coach92',op='developer',value=True)
            for overwrite in (False,True):
                rev=b('coach92',op='status')['revision']
                x=b('coach92',op='inspect',revision=rev,file=raw)
                self.assertEqual(x['conflicts'],['格式'])
                self.assertRaises(Problem,b,'coach92',op='import',file=minimal,check=x['check'],confirm=True,revision=rev)
                self.assertRaises(Problem,b,'coach92',op='import',file=raw,check=x['check'],revision=rev)
                b('coach92',op='import',file=raw,check=x['check'],confirm=True,revision=rev,overwrite=overwrite)
                st=b('state')
                p=st['v7']['advisor']
                self.assertEqual((p['mentor'],p['intern'],p['tone'],p['share']),('同事','Lumi','高效务实',False))
                self.assertFalse(st['sender'] or st['configured'])
                self.assertEqual(p['lessons'][0]['value'],'先给结论' if overwrite else '简洁')
                b('coach92',op='undo',revision=b('coach92',op='status')['revision'],confirm=True)
                self.assertEqual(b('state')['v7']['advisor']['intern'],'乙')
            self.assertEqual(a('state')['sender'],'sender@example.org')


class Quality(unittest.TestCase):
    def test_prefer_confirmed(self):
        from talent.discovery import strongest,evidence
        a=dict(email='test@example.org',strong=True,score=5)
        b=dict(email='TEST@example.org',strong=False,score=7)
        for rows in ([a,b],[b,a]):
            self.assertEqual(list(strongest(rows).values()),[a])
        item=dict(url='https://sample.edu/profile',title='Alan Sun',content='Alan Sun researcher at Example University, alansun@example.edu')
        self.assertTrue(evidence(item,'Alan Sun','','Example University'))
        self.assertEqual(evidence(dict(item,url='https://sample.edu/share?x=abc'),'Alan Sun','','Example University'),[])
    def test_utf8(self):
        self.assertEqual(coach.portable('优先核对实测，区分：贡献与署名。',80),'优先核对实测，区分：贡献与署名。')
        self.assertRaises(Problem,coach.portable,'test＠example.org',80)
