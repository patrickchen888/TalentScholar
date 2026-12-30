"""No network, real credentials or production data."""
import unittest
import test_release73 as prior
from talent.server import App
from talent import advisor75 as coach
from talent.contracts import Problem,Reply

class Advisor(unittest.TestCase):
    def setUp(self):
        self.fixture=f=prior.Application()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.app=f.app
        self.store=f.app.db

    def cmd(self,op,**data):
        return self.app.call('v7-advisor',dict(op=op,**data))

    def seed(self,t,q,a,**opts):
        request=dict(prior.REQ,thread=t,text=q)
        request.update(opts)
        ident=self.store.new(request)
        self.store.update(ident,'done','ok',answer=a,intent='search')
        return ident

    def profile(self,enabled=True,tone='高效务实'):
        self.cmd('profile',mentor='导师甲',intern='学员乙',tone=tone,enabled=enabled)

    def talk(self,text,**opts):
        def answer(model,system,data):
            self.last=(system,data)
            return Reply(dict(intent='chat',answer='回复示例',brief='公开主题'),5,model)
        self.fixture.model.complete=answer
        r=dict(prior.REQ,text=text,mode='chat',contactLimit=0)
        r.update(opts)
        return self.fixture.wait(self.app.call('submit',r)['id'])[0]

    def test_personality_persistence_and_isolation(self):
        self.assertEqual(self.app.state7()['advisor']['tone'],'专业可靠')
        for style in coach.TONES:
            self.profile(tone=style)
            self.talk('我的电话被拒了，心情很差。')
            system,data=self.last
            self.assertIn('情绪支持',system)
            self.assertEqual(data['advisor']['语气'],coach.TONES[style])
            self.assertEqual(data['advisor']['实习生'],'学员乙')
            self.assertEqual(data['advisor']['用户'],'导师甲')
        self.cmd('teach',key='电话',value='先问是否方便')
        self.app.clear()
        other=App(self.fixture.path.with_name('isolated.db'))
        try:self.assertEqual(other.state7()['advisor']['lessons'],[])
        finally:other.close()
        fresh=App(self.fixture.path)
        try:
            p=fresh.state7()['advisor']
            self.assertEqual(p['intern'],'学员乙')
            self.assertEqual(p['lessons'][0]['value'],'先问是否方便')
            self.assertIn('先问是否方便',str(coach.context(fresh.db,prior.REQ)))
        finally:fresh.close()

    def test_changes_affect_next_request(self):
        j=self.talk('以后回答尽量简短')
        self.assertEqual(j['coached75'],'回复详略')
        self.talk('评价一下这个方向')
        self.assertIn('简短',self.last[1]['advisor']['带教']['回复详略'])
        self.talk('以后回答详细一点')
        self.assertNotIn('简短',str(self.last))
        self.cmd('teach',key='回复详略',value='先结论再分点')
        self.talk('以后回答简洁')
        self.assertEqual(self.last[1]['advisor']['带教']['回复详略'],'先结论再分点')
        self.cmd('forget',key='回复详略')
        self.talk('今天聊什么')
        self.assertEqual(self.last[1]['advisor']['带教'],{})
        self.assertNotIn('先结论再分点',str(self.last))
        self.assertIsNone(coach.infer('这次请详细点'))
        self.assertIsNone(coach.infer('以后用表格好吗？'))

    def test_long_memory_and_reader(self):
        first=self.seed('old','如何做图卷积稀疏化','举例'+'示例'*750+'图卷积正确答案')
        for i in range(205):self.seed('old','无关问题'+str(i),'无关内容')
        self.seed('new','帮我找 CUDA 工程师','结果一')
        self.seed('new','再帮我找 CUDA 工程师','结果二')
        self.app.call('v7-thread',dict(thread='old',op='archive'))
        j=self.talk('上次的图卷积讨论有什么结论')
        self.assertIn(first,[r['id'] for r in j['refs75']])
        self.assertIn('图卷积正确答案',str(self.last))
        self.assertIn('GPU 算子',str(self.last))
        self.assertLessEqual(len(j['refs75']),6)
        self.assertTrue(self.cmd('read',thread='old')['more'])
        self.assertEqual(self.cmd('read',thread='old',page=17)['items'][-1]['id'],first)
        self.assertEqual(self.cmd('read',thread='old',match='图卷积')['items'][0]['id'],first)
        self.talk('帮我复盘',focus75='old')
        self.assertNotIn('结果一',str(self.last[1]['advisor']))
        self.app.call('v7-thread',dict(thread='old',op='delete'))
        self.assertRaises(Problem,self.cmd,'read',thread='old')
        self.assertNotIn('图卷积正确答案',str(coach.context(self.store,dict(prior.REQ,text='图卷积'))))
        self.assertRaises(Problem,coach.context,self.store,dict(prior.REQ,focus75='old'))

    def test_privacy_and_pause(self):
        self.seed('other','测试图卷积','其他供应商',chat='grok4.3')
        self.seed('side_main','测试图卷积','私密侧聊')
        self.seed('sample','测试图卷积','仅供演练',offline=True)
        self.seed('tech','测试图卷积','同供应商 test@example.invalid')
        self.cmd('teach',key='表达方式',value='偏好表格')
        self.talk('解释图卷积')
        self.assertIn('同供应商',str(self.last))
        for key in ['其他供应商','私密侧聊','仅供演练','test@example.invalid']:
            self.assertNotIn(key,str(self.last))
        self.assertRaises(Problem,self.cmd,'teach',key='test',value='x@test.invalid')
        self.assertRaises(Problem,self.cmd,'read',thread='side_main')
        self.assertEqual(self.cmd('read',thread='sample')['items'],[])
        self.talk('图卷积',thread='short')
        self.assertNotIn('advisor',self.last[1])
        self.profile(False)
        self.talk('以后查图卷积，优先性能')
        self.assertNotIn('同供应商',str(self.last))
        self.assertNotIn('偏好表格',str(self.last))
        self.assertEqual(len(self.app.state7()['advisor']['lessons']),1)

    def test_sharing_and_traceability(self):
        first=self.seed('other','异构调度','保留一份跨模型摘录',chat='grok4.3')
        self.assertEqual(self.cmd('source',id=first)['thread'],'other')
        self.assertNotIn('跨模型摘录',str(coach.context(self.store,dict(prior.REQ,text='异构调度'))))
        self.cmd('profile',mentor='',intern='',tone='专业可靠',enabled=True,share=True)
        self.talk('复盘异构调度',focus75='other')
        self.assertIn('跨模型摘录',str(self.last))
        self.app.call('v7-thread',dict(thread='other',op='delete'))
        self.assertRaises(Problem,self.cmd,'source',id=first)

    def test_coaching_proposal_requires_confirmation(self):
        def answer(model,system,data):
            return Reply(dict(intent='chat',answer='可以',lesson=dict(key='电话',value='邀约前问候')),3,model)
        self.fixture.model.complete=answer
        job=self.app.call('submit',dict(prior.REQ,text='电话邀约时我想先打招呼'))
        j,_=self.fixture.wait(job['id'])
        self.assertEqual(j['suggest75']['key'],'电话')
        self.assertFalse(self.app.state7()['advisor']['lessons'])
        self.cmd('teach',**j['suggest75'])
        self.assertEqual(self.app.state7()['advisor']['lessons'][0]['value'],'邀约前问候')

    def test_agent_brief_is_proposal_only(self):
        def answer(model,system,data):
            return Reply(dict(intent='chat',answer='待核对',assignment='查找 8 位推理工程师'),3,model)
        self.fixture.model.complete=answer
        job=self.app.call('submit',dict(prior.REQ,text='帮我找人，先按刚才的讨论拟单'))
        j,_=self.fixture.wait(job['id'])
        self.assertEqual(j['assignment75'],'查找 8 位推理工程师')
        self.assertFalse(self.app.state7()['threads'])
        self.assertFalse(self.fixture.src.calls)

    def test_real_delegation_flow_fake_sources(self):
        self.profile()
        self.cmd('teach',key='反馈',value='有依据再下判断')
        req=dict(prior.REQ,contactLimit=0,mode='draft',text='查找 KV Cache 论文')
        self.assertRaises(Problem,self.cmd,'delegate',request=req,title='任务')
        self.assertRaises(Problem,self.cmd,'delegate',request=dict(req,thread='other'),title='任务',confirm=True)
        result=self.cmd('delegate',request=req,title='推理加速组',confirm=True)
        t=result['thread']
        j,_=self.fixture.wait(result['id'])
        self.assertEqual(j['thread'],t)
        self.assertNotEqual(t,'main')
        self.assertEqual(j['mode'],'search')
        self.assertTrue(j['results'])
        self.assertFalse(j['draft'])
        self.assertNotIn('学员乙',str(self.fixture.model.calls))
        s=self.app.state7()
        self.assertEqual(s['marks'][t]['assignment75'],j['id'])
        self.assertEqual(s['threads'][t]['title'],'推理加速组')
        self.talk('复盘推理加速组')
        self.assertIn('KV Cache',str(self.last[1]['advisor']))
        self.app.call('v7-thread',dict(thread=t,op='rename',title='测试改名'))
        self.assertEqual(self.app.state7()['threads'][t]['title'],'测试改名')
        self.app.call('v7-demo',dict(enabled=True))
        self.assertRaises(Problem,self.cmd,'delegate',request=req,title='任务',confirm=True)
        self.assertRaises(Problem,self.app.call,'v7-thread',dict(thread='main',op='delete'))

