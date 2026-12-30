"""No internet, candidate data, paid keys or delivery. Synthetic retrieval and reset tests."""
from pathlib import Path
import sqlite3,tempfile,time,unittest
from unittest.mock import patch
from talent.contracts import Problem,Reply,Tools,ModelRouter
from talent.server import App
from talent import search73,pipeline,discovery,papers,network7
from talent.boolean73 import Expression
from talent.enrich import targets
from talent.providers import Crossref

REQ=dict(source='all',strategy='fuzzy',mode='auto',text='那随便什么公司的先给我来八个做infra的，别重复。',
         thread='main',chat='flash',exec='flash',period='all',journal=False,offline=False,tool='auto',deep=True,contactLimit=32,budget=64)

def work(title='KV Cache Scheduling',org='Synthetic University',date='2024-01-02',names=None):
    return dict(title=title,authors=names or ['Avery Fiction'],affiliations={'0':org},date=date,
        note='',venue='Systems',url='https://research.example.edu/'+title.replace(' ','-'))

class Fake:
    def __init__(self,fn):
        self.fn=fn
        self.calls=[]
    def search(self,q,options):
        self.calls.append((q,options))
        return self.fn(q,options)
    def complete(self,model,system,payload):
        self.calls.append((system,payload))
        return Reply(dict(intent='search',query='KV Cache',alternate='LLM systems',brief='KV Cache',picks=[]),1,model)

class Retrieval(unittest.TestCase):
    def test_boolean_grammar(self):
        e=Expression('("KV cache" OR vLLM) AND scheduling NOT (survey OR overview)')
        self.assertEqual(e.queries,['KV cache scheduling','vLLM scheduling'])
        self.assertTrue(e.matches('KV-cache scheduling'))
        self.assertTrue(e.matches('scheduling in vLLM'))
        for s in ['KV cache','scheduling in vLLMs','vLLM scheduling survey','scheduling KV cache overview']:
            self.assertFalse(e.matches(s))
        self.assertTrue(Expression('A OR B AND C').matches('A'))
        self.assertTrue(Expression('（“模型推理” OR vLLM） 缓存').matches('模型推理与缓存'))
        for s in ['a OR','(a','a)','a AND OR b','NOT a','"abc','a OR NOT b','a@site.edu','A OR B OR C OR D OR E OR F OR G']:
            self.assertRaises(Problem,Expression,s)
    def test_boolean_strict_and_source_failure(self):
        ok=Fake(lambda q,o:[work('KV Cache Scheduling'),work('KV Cache Scheduling Survey'),work('vLLM scheduling')])
        bad=Fake(lambda q,o:(_ for _ in ()).throw(Problem('模拟限流')))
        steps=[]
        r,info,strict=search73.retrieve(dict(REQ,text='("KV Cache" OR vLLM) AND scheduling NOT survey',strategy='boolean'),
                {},Tools(dict(alex=bad,crossref=ok)),lambda note,**kw:steps.append(note))
        self.assertTrue(strict)
        self.assertIn('模拟限流',str(steps))
        self.assertEqual(len(r),2)
        self.assertEqual(len(ok.calls),2)
        self.assertIn('布尔式匹配 2',info)
    def test_company_separation_and_recency(self):
        def hits(q,o):
            return [work('Third party review of '+q,'Other'),work(q+' old',q,'2022-07-13'),work(q+' new',q)]
        src=Fake(hits)
        data,info,_=search73.retrieve(dict(REQ,text='换成open AI和anthropic的最新各一篇论文，最近期的就行，所有作者联系方式找出来。'),
               {'query':'OpenAI Anthropic recent papers'},Tools(dict(alex=src)),lambda *a,**kw:None)
        self.assertEqual([q for q,o in src.calls],['OpenAI','Anthropic'])
        self.assertTrue(all(o['affiliation']==q and o['latest'] for q,o in src.calls))
        self.assertEqual({r['title'] for r in data},{'OpenAI new','Anthropic new'})
    def test_valhalla_book_is_not_company(self):
        src=Fake(lambda q,o:[work('Valhalla latest paper authors','Literature')])
        result,info,_=search73.retrieve(dict(REQ,text='帮我找找英灵殿这家公司发布的最新一篇论文'),{},Tools(dict(alex=src)),lambda *a,**kw:None)
        self.assertFalse(result)
        self.assertIn('待确认',info)
        self.assertEqual(src.calls[0][0],'Valhalla Technology')
    def test_institution_adapter_params(self):
        opts=dict(period='all',affiliation='Anthropic',latest=True,journal=False)
        with patch('talent.network7.request',return_value={'results':[]}) as get:
            network7.Alex().search('Anthropic',opts)
            self.assertIn('raw_affiliation_strings.search.exact%3AAnthropic',get.call_args.args[0])
            self.assertIn('publication_date%3Adesc',get.call_args.args[0])
        with patch('talent.providers.request',return_value={'message':{'items':[]}}) as get:
            Crossref().search('Anthropic',opts)
            self.assertIn('query.affiliation=Anthropic',get.call_args.args[0])
    def test_suspect_contacts(self):
        for email in ['agk@research.example.edu','averyfiction@connect.demo.hkhkust','averyfiction@demo.eduOnline']:
            page=dict(url='https://demo.example.edu/profile',title='Avery Fiction | University',
                content='Avery Fiction · Synthetic University · KV Cache Scheduling · '+email)
            self.assertFalse(discovery.evidence(page,'Avery Fiction','KV Cache Scheduling','Synthetic University'))
            if 'avery' in email:self.assertNotIn(email.lower(),papers.addresses(email))
    def test_unique_people_and_continuation(self):
        j=dict(REQ,results=[dict(work(t),authorIds={'0':aid},reason='ok') for t,aid in [('One','A1'),('Two','A1'),('Other','A2')]])
        self.assertEqual(targets(j,{},{},None,8,True),['0.0','2.0'])
        self.assertEqual(targets(j,{}, {},None,8,True,{('id','A1')}),['2.0'])
        self.assertEqual(targets(j,{}, {'0.0':dict(deep=True,remaining=['deepseek2'])},None,1,True),['2.0'])

class Application(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'app.db'
        self.app=App(self.path)
        self.addCleanup(self.app.close)
        self.app.call('key',dict(key='fake-key-for-contact-tests'))
        self.model=Fake(None)
        self.src=Fake(lambda q,o:[work(names=['Avery Fiction','Bruno Sample','Cora Demo','Dora Trial','Evan Sample'])])
        self.app.engine.factory=lambda k:(ModelRouter({'deepseek':self.model}),Tools({'crossref':self.src}))
    def wait(self,jid,batch=False):
        for i in range(200):
            j=self.app.db.get(jid)
            if j['state']=='failed':self.fail(j['error'])
            b=self.app.db.research(jid)[0]
            if j['state']=='done' and (not batch or b.get('state') in ['done','paused','error']):return j,b
            time.sleep(.015)
        self.fail(str(j)+str(b))
    def test_zero_picks_budget_and_coauthor(self):
        front='KV Cache Scheduling. Avery Fiction, Evan Sample · {averyfiction,evansample}@demo.example.edu Abstract'
        with self.app.db.db as db:pipeline.write(db,'grobid6',True)
        with patch('talent.discovery.request',return_value={'results':[]}) as get,patch('talent.enrich.paper_pdf',return_value=({'front':front},'https://arxiv.org/pdf/1234.1234')):
            key=self.app.call('submit',dict(REQ,budget=4,contactLimit=4))['id']
            j,b=self.wait(key,True)
            self.assertEqual(b['calls'],4)
            self.assertEqual(b['done'],4)
            self.assertEqual(len(set(c.kwargs['payload']['query'].split('"')[1] for c in get.call_args_list)),4)
            self.assertEqual(b['coauthorHits'],1)
            self.assertEqual(self.app.db.research(key)[1]['0.4']['hits'][0]['email'],'evansample@demo.example.edu')
            self.assertIn('相关来源 1',j['answer'])
    def test_stop_billing_denied_channel(self):
        with patch('talent.discovery.request',side_effect=Problem('DeepSeek HTTP 403 · 无权限')) as get:
            k=self.app.call('submit',REQ)['id']
            j,b=self.wait(k,True)
            self.assertEqual(get.call_count,1)
            self.assertEqual(b['state'],'error')
            self.assertIn('403',b['message'])
    def test_production_adapters_with_fake_transports(self):
        from talent.engine import live
        from contextlib import ExitStack
        import json
        self.app.engine.factory=live
        demo='averyfiction@lab.example.edu'
        def mock(url,**kwargs):
            if 'completions' in url:
                response=dict(intent='search',brief='KV cache',query='KV cache',picks=[])
                return dict(choices=[dict(message=dict(content=json.dumps(response)))])
            if 'tools/search' in url:
                return dict(results=[dict(title='Avery Fiction | Publications',url='https://research.example.edu/fiction',
                    content='Avery Fiction Synthetic University '+demo+' Research KV Cache Scheduling')])
            if 'openalex.org' in url:
                return dict(results=[dict(title='KV Cache Scheduling',publication_date='2024-01-01',id='https://openalex.org/W123',
                    authorships=[dict(author=dict(display_name='Avery Fiction'),institutions=[dict(display_name='Synthetic University')])])])
            if 'europepmc' in url:return dict(resultList=dict(result=[]))
            if 'crossref' in url:return dict(message=dict(items=[]))
            if 'export.arxiv' in url:return b'<feed xmlns="http://www.w3.org/2005/Atom" />'
            raise AssertionError('unexpected endpoint')
        with ExitStack() as stack:
            for module in ('providers','network7','discovery','arxiv','epmc'):
                stack.enter_context(patch('talent.'+module+'.request',side_effect=mock))
            stack.enter_context(patch('talent.network7.read_public',side_effect=lambda item,cache:item))
            stack.enter_context(patch('talent.arxiv._next_request',0))
            clock=stack.enter_context(patch('talent.arxiv.time'))
            clock.monotonic.side_effect=iter(range(0,1000,10))
            k=self.app.call('submit',dict(REQ,text='帮我找 KV cache 作者'))['id']
            j,b=self.wait(k,True)
            self.assertEqual(set(j['diagnostics']['channels']),{'web','crossref','epmc','arxiv','alex'})
            self.assertTrue(all(not x['failed'] for x in j['diagnostics']['channels'].values()))
            self.assertEqual(b['state'],'done')
            contacts=self.app.call('desk-directory',dict(job=k))['rows']
            self.assertEqual([r['email'] for r in contacts],[demo])
    def test_breadth_and_followup(self):
        self.src.fn=lambda q,o:[work('KV Cache Systems '+str(i),names=['Synthetic Author'+str(i)]) for i in range(32)]
        with patch('talent.discovery.request',return_value={'results':[]}) as fetch:
            k=self.app.call('submit',dict(REQ,budget=32))['id']
            j,b=self.wait(k,True)
            self.assertEqual((b['done'],b['calls']),(32,32))
            self.assertEqual(len(set(c.kwargs['payload']['query'].split('"')[1] for c in fetch.call_args_list)),32)
            self.assertEqual(j['diagnostics']['unique'],32)
            self.assertEqual(j['diagnostics']['channels']['crossref']['failed'],0)
            self.assertTrue(self.app.db.research(k)[1]['0.0']['remaining'])
    def test_metadata_recovery_and_privacy(self):
        from talent.epmc import EuropePMC
        addr='averyfiction@lab.example.edu'
        aff=dict(authorAffiliation=[dict(affiliation='Synthetic University, '+addr)])
        raw=dict(title='KV Cache Scheduling',source='MED',id='42',authorList=dict(author=[
            dict(firstName='Avery',lastName='Fiction',authorAffiliationDetailsList=aff),
            dict(firstName='Bruno',lastName='Sample',authorAffiliationDetailsList=aff)]))
        self.app.engine.factory=lambda k:(ModelRouter({'deepseek':self.model}),Tools({'epmc':EuropePMC()}))
        with patch('talent.epmc.request',return_value={'resultList':dict(result=[raw])}),patch('talent.discovery.request',return_value={'results':[]}) as get:
            key=self.app.call('submit',dict(REQ,deep=False))['id']
            job,b=self.wait(key,True)
            self.assertEqual(job['results'][0]['printed'],{'0':[[addr,'https://europepmc.org/article/MED/42']]})
            self.assertEqual(self.app.db.research(key)[1]['0.0']['hits'][0]['email'],addr)
            self.assertNotIn(addr,str(self.model.calls)+str(get.call_args_list))
            self.assertNotIn('printed',self.app.call('state',{})['jobs'][0]['results'][0])
    def test_boolean_no_model_rewrite(self):
        key=self.app.call('submit',dict(REQ,strategy='boolean',text='"KV cache" AND scheduling NOT survey',contactLimit=0))['id']
        j,b=self.wait(key)
        self.assertTrue(j['results'][0]['reason'])
        self.assertFalse(self.model.calls)
    def test_role_only_public(self):
        self.app.call('desk-opening',dict(label='A',area='B',publicTitle='Role',pitch='pitch',query='LLM systems',internal='DO_NOT_SHARE'))
        role=self.app.db.db.execute('SELECT id FROM openings').fetchone()[0]
        key=self.app.call('submit',dict(REQ,strategy='role',opening=role,text='查作者',contactLimit=0))['id']
        self.wait(key)
        self.assertIn('LLM systems',str(self.model.calls[0]))
        self.assertNotIn('DO_NOT_SHARE',str(self.model.calls))
    def test_reset_mixed_thread(self):
        call=self.app.call
        self.assertRaises(Problem,call,'v7-reset-demo',dict(confirm=True))
        real=call('submit',dict(REQ,contactLimit=0))['id']
        self.wait(real)
        call('v7-demo',dict(enabled=True))
        demo=call('submit',dict(REQ,offline=True))['id']
        self.wait(demo)
        self.assertRaises(Problem,call,'v7-reset-demo',dict(confirm=False))
        with self.app.db.db as db:
            pipeline.write(db,'threads7',{'main':dict(title='Shared',pin={demo+'-a':True,real+'-q':True})})
        out=call('v7-reset-demo',dict(confirm=True))
        self.assertEqual(out['jobs'],1)
        self.assertEqual([j['id'] for j in self.app.db.recent()],[real])
        self.assertEqual(pipeline.read(db,'threads7',{})['main']['pin'],{real+'-q':True})
        prev=sqlite3.connect(self.path.with_suffix('.before-reset.backup'))
        self.assertEqual(prev.execute('SELECT count(*) FROM jobs').fetchone()[0],2)
        prev.close()
        self.assertEqual(call('v7-reset-demo',dict(confirm=True))['jobs'],0)

