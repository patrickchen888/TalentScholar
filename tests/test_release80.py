"""Synthetic field scenarios, no network, accounts, or messages."""
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs,urlsplit
import unittest
import test_release73 as old
from talent.contracts import ModelRouter,Tools,Problem
from talent.providers import today
from talent import field80 as f,search73
from talent.enrich import targets

BASE='请找 5 位近两年做 LLM 推理服务的研究者或工程师，优先 KV Cache 或连续批处理。排除仅使用模型 API 的应用论文。每人至少一个有公开出处的工作邮箱，同一人多个邮箱只算一人。列出论文或项目、邮箱依据和可点击的来源。不足 5 人请说明原因。'
MORE='保留上轮条件。排除上一轮的全部人选，再找 3 位不同的人。优先检索作者档案、个人网站和公开开源项目。请区分新发现的人与旧人新地址。'
STRICT='限最近 7 天，在同一篇论文中同时包含 Trainium、FP8 和 RLHF 三个术语。请找 3 位有明确工作邮箱的作者。没有结果不要擅自放宽条件。'
class Field(unittest.TestCase):
    def setUp(self):
        self.fixture=fixture=old.Application()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.app=fixture.app
        self.calls=[]
        self.page=1
        self.app.engine.factory=lambda k:(ModelRouter({'deepseek':fixture.model}),Tools(dict(github=f.Forge())))
    def submit(self,text,auto=True):
        r=self.app.call('submit',dict(old.REQ,text=text,contactLimit=32 if auto else 0))
        return self.fixture.wait(r['id'],auto)
    def github(self,url):
        self.calls.append(url)
        if '/search/issues' in url:
            params=parse_qs(urlsplit(url).query)
            self.page=int(params['page'][0])
            return dict(items=[dict(number=100+i,title='Optimize KV cache paging',user=dict(type='User',login='mock'+str(i)),
                pull_request=dict(merged_at=str(today())+'T03:00:00Z')) for i in (range(1,6) if self.page==1 else (1,6,7,8))])
        login=url.split('/')[-1]
        return dict(login=login,type='User',email=login+('other' if self.page==2 and login=='mock1' else '')+'@demo.example.edu',name='Synthetic '+login,company='Demo University')
    def test_two_rounds(self):
        with patch('talent.field80.request',side_effect=self.github),patch('talent.discovery.request',side_effect=AssertionError):
            j,b=self.submit(BASE)
            self.assertEqual(j['period'],'730')
            self.assertEqual(b['goal'],5)
            self.assertEqual(b['ready'],5)
            self.assertEqual(b['calls'],0)
            self.assertEqual(len(self.app.call('desk-directory',{})['rows']),5)
            self.assertNotIn('public80',self.app.call('state',{})['jobs'][0]['results'][0])
            j2,b2=self.submit(MORE)
            self.assertTrue(j2['scope80']['fresh'])
            self.assertEqual(j2['scope80']['parent'],j['id'])
            self.assertEqual(j2['period'],'730')
            self.assertEqual(b2['ready'],3)
            self.assertEqual(len(self.app.call('desk-directory',{})['rows']),9)
            people=self.app.call('state',{})['desk']['identities']
            self.assertEqual(people['mock1@demo.example.edu']['person'],people['mock1other@demo.example.edu']['person'])
            self.assertTrue(any('page=2' in u for u in self.calls))
    def test_direct(self):
        with patch('talent.field80.request',side_effect=self.github):
            j,b=self.submit('请核对这个公开作者 https://github.com/mock2')
            self.assertEqual(b['calls'],0)
            self.assertEqual(j['results'][0]['github'],'mock2')
            self.assertEqual(len(self.calls),1)
            self.assertFalse(f.allowed_email('mock@users.noreply.github.com'))
            self.assertFalse(f.allowed_email('hr@demo.example.edu'))
            self.assertRaises(Problem,f.github_profile,'../bad')
    def test_strict_and_date(self):
        def rows(q,opts):
            return [old.work('Trainium FP8 References RLHF',date=str(today())),
                    old.work('Trainium FP8 RLHF Systems',date=str(today()-timedelta(days=20))),
                    old.work('Trainium FP8 RLHF Unknown',date='')]
        self.fixture.src.fn=rows
        self.app.engine.factory=lambda k:(ModelRouter({'deepseek':self.fixture.model}),Tools(dict(crossref=self.fixture.src)))
        j,_=self.submit(STRICT,False)
        self.assertFalse(j['results'])
        self.assertIn('未放宽限制',j['answer'])
        j2,_=self.submit('只把时间放宽至一年',False)
        self.assertEqual(j2['period'],'365')
        self.assertEqual(j2['scope80']['terms'],['Trainium','FP8','RLHF'])
        self.assertEqual(len(j2['results']),1)
    def test_person_author_affiliation(self):
        r=dict(old.REQ,text='请核对测试大学（Demo University）的 Avery Fiction。请先排除同名者。')
        f.scope(self.app.db,r)
        self.assertEqual(r['scope80']['org'],'Demo University')
        w=old.work(names=['Bruno Sample','Avery Fiction'])
        w.update(affiliations={'0':'Demo University','1':'Other Institute'},reason='test')
        self.assertFalse(f.author_filter([w],r['scope80']))
        w['affiliations']['1']='Demo University'
        self.assertTrue(f.author_filter([w],r['scope80']))
        self.assertEqual(targets(dict(r,results=[w]),{},{},None,8),['0.1'])
    def test_placeholder_no_model_call(self):
        j,_=self.submit('请核对这条公开作者档案对应的研究方向。【在竞品输入框里补上第 3 项的公开作者页网址】',False)
        self.assertIn('链接',j['answer'])
        self.assertEqual(self.fixture.model.calls,[])
    def test_clip(self):
        c=dict(url='https://scholar.google.com/citations?user=Demo_One',name='Synthetic One',org='Lab',email='',
               thread='main',confirm=True,metrics=['引用 12'])
        self.assertRaises(Problem,self.app.call,'v7-clip',dict(c,confirm=False))
        self.assertRaises(Problem,self.app.call,'v7-clip',dict(c,url='http://127.0.0.1/'))
        r=self.app.call('v7-clip',c)
        self.assertTrue(self.app.db.get(r['id'])['local75'])
        self.assertFalse(self.app.call('desk-directory',{})['rows'])
        self.app.call('v7-clip',dict(c,email='test@demo.example.edu'))
        self.assertFalse(self.app.call('desk-directory',{})['rows'][0]['verified'])
        self.assertEqual(self.fixture.model.calls,[])
    def test_forge_boundaries(self):
        api=f.Forge()
        with patch('talent.field80.request',return_value=dict(items=[
            dict(number=1,user=dict(login='bot',type='Bot'),title='KV cache',pull_request=dict(merged_at=str(today()))),
            dict(number=2,user=dict(login='a',type='User'),title='KV cache',pull_request=dict()),
            dict(number=3,user=dict(login='b',type='User'),title='KV cache',pull_request=dict(merged_at='2000-01-01'))])) as get:
            self.assertEqual(api.search('KV cache',dict(period='7',repo='vllm-project/vllm')),[])
            self.assertEqual(get.call_count,1)
        self.assertRaises(Problem,api.search,'test',dict(period='all',repo='other/private'))
    def test_institutional_separation(self):
        def rows(q,opts):
            return [old.work('Use of OpenAI API',org='Another Lab',date=str(today())),
                    old.work('My New Paper',org='Anthropic',date=str(today()))]
        r=dict(old.REQ,text='请分别找 OpenAI 和 Anthropic 各自最近一篇能核实机构署名的公开论文。')
        state={}
        hits,_,_=search73.retrieve(r,{},Tools(dict(crossref=old.Fake(rows))),lambda s,**kw:state.update(kw))
        self.assertEqual([x['count'] for x in state['diagnostics']['groups80']],[0,1])
        self.assertEqual(len(hits),1)

