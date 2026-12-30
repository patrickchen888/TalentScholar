"""Synthetic profile and search coverage. No online access or mail."""
import tempfile,unittest,threading
from pathlib import Path
from unittest.mock import patch
from talent import window74,profiles74,directions74,search73
from talent.sources import PublicText
from talent.discovery import lookup
from talent.providers import Crossref
from talent.network7 import Alex
import test_release73 as prior

class Release74(unittest.TestCase):
    def test_window_settings_and_launch(self):
        with tempfile.TemporaryDirectory() as tmp,patch('talent.window74.subprocess.Popen') as pop,patch('talent.window74.threading.Thread'):
            file=Path(tmp)/'window.json'
            window74.launch('test.exe','http://127.0.0.1:8765/',tmp)
            cmd=pop.call_args.args[0]
            self.assertIn('--start-maximized',cmd)
            self.assertRegex(cmd[1],r'/#ts-window-[a-f0-9]{16}$')
            value=dict(rect=[-1600,35,-400,935],maximized=False)
            window74.save(file,value)
            self.assertEqual(window74.load(file),value)
            window74.launch('test.exe','http://127.0.0.1:8765/',tmp)
            self.assertIn('--window-size=1200,900',pop.call_args.args[0])
            window74.save(file,dict(rect=[-32000,-32000,-31999,-31999],maximized=False))
            self.assertEqual(window74.load(file),value)
            file.write_text('{')
            self.assertIsNone(window74.load(file))
    def test_topics(self):
        labels=['模型服务化','CUDA','分布式训练','低精度','RL Infra','TPU','AI compiler','资源调度','agent infra','AIOps','Kubernetes','模型压缩','VLA','视频生成','后训练','FDE','RTL','DevOps']
        self.assertEqual(len(labels),len(directions74.DIRECTIONS))
        for label,entry in zip(labels,directions74.DIRECTIONS):
            self.assertIn(entry[3],directions74.expand(label,[]),label)
        self.assertEqual(directions74.expand('只找 CUDA',['CUDA']),['CUDA'])
        self.assertEqual(directions74.expand('Trainium',[]),['Trainium accelerator performance'])
        self.assertLessEqual(len(directions74.expand('CUDA TPU MLIR 后训练',[])),3)
    def test_target(self):
        self.assertEqual(directions74.requested('一个人都没有嘛？那随便什么公司的先给我来八个做infra的，别重复。'),8)
        self.assertEqual(directions74.requested('请来十二位做推理的，近两个月'),12)
        self.assertEqual(directions74.requested('找五位做 AI infra 的人，同一人多个地址只算一次'),5)
        for text in ['近3个月','2026年发的2篇论文','一家公司的一个团队','两篇论文、各三个邮箱','最新各一篇']:
            self.assertEqual(directions74.requested(text),0)
    def test_filters(self):
        self.assertEqual(search73.score(prior.work('GPU data research'),['GPU']),0)
        rows=[prior.work('GPU systems'),prior.work('KV Cache')]
        rows[1]['localScore']=1
        selected,count=search73.select(rows,dict(picks=[dict(id=1)]),False)
        self.assertEqual([r['pickedBy'] for r in selected],['model','local'])
    def test_profile_boundaries(self):
        item=dict(url='https://demo.example.edu/paper',title='A paper',content='Avery Fiction',
            links=[('/profile','Avery Fiction'),('/other','Bruno Sample'),('https://username.github.io','Homepage'),
            ('https://www.linkedin.com/sharing/share-offsite/?url=xyz','Avery Fiction')])
        self.assertEqual(list(profiles74.destinations(item,'Avery Fiction')),[('https://demo.example.edu/profile','机构页面')])
        for u in ['http://demo.example.edu','https://evil.example@github.com/user','https://github.com/share','https://localhost/','https://github.com/user/repo','https://demo.edu/login','https://a.edu:7777/']:
            self.assertFalse(profiles74.kind(u))
        self.assertFalse(list(profiles74.destinations(dict(item,content='No recruiters'),'Avery Fiction')))
    def test_profile_link_and_mailto(self):
        main=PublicText()
        main.feed('<a href="https://avery.github.io/">Avery Fiction</a><a href="/other">Second Person</a>')
        person=PublicText()
        person.feed('<h1>Avery Fiction</h1>Synthetic University, Research <a href="mailto:avery.fiction%40demo.example.edu?subject=Hello">Contact</a>')
        def fetch(item,cache):
            return dict(item,title='Avery Fiction | Research',content=' '.join(person.words))
        key=dict(allowance=1,remaining=1,tools=['deepseek'],deepseek='fake',cache={})
        with patch('talent.network7.read_public',side_effect=fetch) as get,patch('talent.discovery.request',return_value={'results':[]}):
            page=dict(url='https://demo.example.edu/paper',title='A paper',content='Avery Fiction',links=main.links)
            lead=lookup(key,prior.work(),0,threading.Event(),True,page)
            self.assertEqual(get.call_count,1)
            self.assertEqual(lead['hits'][0]['email'],'avery.fiction@demo.example.edu')
            self.assertEqual(lead['hits'][0]['url'],'https://avery.github.io/')
            self.assertEqual(lead['calls'],1)
    def test_profile_ids_preserved(self):
        url='https://orcid.org/0000-0000-0000-0000'
        with patch('talent.providers.request',return_value=dict(message=dict(items=[dict(
            title=['KV Cache'],DOI='10.1234/synthetic',author=[dict(given='Avery',family='Fiction',ORCID=url)])]))):
            a=Crossref().search('KV Cache',prior.REQ)[0]
        with patch('talent.network7.request',return_value=dict(results=[dict(id='https://openalex.org/W123',title='KV Cache',
                authorships=[dict(author=dict(display_name='Avery Fiction',id='https://openalex.org/A123'))])])):
            b=Alex().search('KV Cache',prior.REQ)[0]
        result=search73.merge(a,b)
        self.assertEqual(result['orcids']['0'],url.split('/')[-1])
        self.assertEqual(result['authorIds']['0'],'A123')
    def test_only_one_person_with_two_mailboxes(self):
        setup=prior.Application()
        setup.setUp()
        self.addCleanup(setup.doCleanups)
        def mock(key,work,n,*args):
            hits=[dict(email='address'+str(n)+v+'@demo.example.edu',strong=True,url=work['url'],why='test',channel='test') for v in ['a','b']]
            return dict(hits=hits,calls=1,status='review')
        with patch('talent.enrich.lookup',side_effect=mock):
            k=setup.app.call('submit',dict(prior.REQ,text='帮我找两名推理服务作者'))['id']
            job,b=setup.wait(k,True)
            self.assertEqual((b['goal'],b['ready'],b['done']),(2,2,2))
            self.assertEqual(b['pdfMode'],'disabled')
            self.assertEqual(b['state'],'done')
            self.assertEqual(len(setup.app.call('desk-directory',dict(job=k))['rows']),4)
