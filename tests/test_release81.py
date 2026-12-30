"""Attachment and voice tests with synthetic content and no external calls."""
import base64,io,json,subprocess,tempfile,unittest,wave,zipfile
from pathlib import Path
from unittest.mock import patch
import test_release73 as old
from talent import read81,voice81
from talent.contracts import Reply,Problem
from setup_voice import verify,ASSETS

PNG='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
def enc(data):
    return base64.b64encode(data).decode()
def wave81(sample=b'\0\0'):
    f=io.BytesIO()
    with wave.open(f,'wb') as w:
        w.setparams((1,2,16000,8000,'NONE','not compressed'))
        w.writeframes(sample*8000)
    return dict(audio=enc(f.getvalue()),lang='en')

class Input(unittest.TestCase):
    def test_multilingual(self):
        info=read81.extract(dict(data=enc(('推理优化\nx@lab.example.com\n'+('。'*12100)).encode('gb18030')),ext='txt'))
        self.assertTrue(info['cut'])
        self.assertIn('推理优化',info['text'])
        self.assertEqual(info['masked'],1)
        self.assertNotIn('@',info['text'])
    def test_office_formats(self):
        for ext,path in [('docx','word/document.xml'),('pptx','ppt/slides/slide2.xml')]:
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:
                z.writestr(path,'<r><p><t>工程</t><t>师</t></p></r>')
                z.writestr('other.xml','<r><p><t>hidden</t></p></r>')
            text=read81.extract(dict(data=enc(b.getvalue()),ext=ext))['text']
            self.assertIn('工程师',text)
            self.assertNotIn('hidden',text)
    def test_bad_files(self):
        for ext in ['doc','pdf','png','docx','xlsx','pptx']:
            with self.assertRaises(Problem):read81.extract(dict(data=enc(b'Not a file'),ext=ext))
    def test_ocr(self):
        with patch.object(read81,'recognize',return_value='AI Infra 13912345678') as service:
            result=read81.extract(dict(ext='png',data=PNG))
            self.assertEqual(result['masked'],1)
            service.assert_called_once_with(base64.b64decode(PNG))
    def test_voice_guard(self):
        with patch.object(voice81,'ready',return_value=True),patch.object(subprocess,'run') as runner:
            for d in [wave81(),dict(audio='invalid'),dict(wave81(),lang='invalid')]:
                self.assertRaises(Problem,voice81.transcribe,d)
            runner.assert_not_called()
    def test_cleanup(self):
        def fake(args,cwd,**kw):
            self.assertNotIn('shell',kw)
            self.assertIn('en',args)
            Path(cwd,'draft.txt').write_text('LLM Inference',encoding='utf-8')
            return subprocess.CompletedProcess(args,0)
        with tempfile.TemporaryDirectory() as tmp,patch.object(voice81,'HOME',Path(tmp)),patch.object(voice81,'ready',return_value=True):
            with patch.object(subprocess,'run',side_effect=fake):
                self.assertEqual(voice81.transcribe(wave81(b'\0\1'))['text'],'LLM Inference')
            with patch.object(subprocess,'run',side_effect=subprocess.TimeoutExpired('fake',10)):
                self.assertRaises(Problem,voice81.transcribe,wave81(b'\0\1'))
            self.assertFalse(list(Path(tmp).iterdir()))
    def test_voice_installer(self):
        root=Path(__file__).resolve().parents[1]/'voice'
        if (root/"whisper-cli.exe").is_file():verify(root)
        self.assertTrue({'whisper-cli.exe','whisper.dll','ggml-cpu-x64.dll','ggml-small.bin'}<=set(ASSETS))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertRaises(ValueError,verify,Path(tmp))

class Reading(unittest.TestCase):
    def setUp(self):
        self.fixture=old.Application()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.app=self.fixture.app
        self.d=dict(thread='main',chat='pro',offline=False,consent=True,text='分析材料',items=[dict(text='internal data')])
    def test_material_only(self):
        with patch.object(self.fixture.model,'complete',return_value=Reply({'answer':'结论'},4,'fake')) as model:
            row,_=self.fixture.wait(self.app.call('material81',self.d)['id'])
            self.assertEqual(row['answer'],'结论')
            self.assertEqual(row['intent'],'chat')
            self.assertNotIn('internal data',json.dumps(row))
            self.assertNotIn('png',str(model.call_args))
            self.assertFalse(self.fixture.src.calls)
    def test_consent(self):
        self.app.extra['openai']='fake'
        for change in [dict(consent=False),dict(offline=True),dict(items=[]),dict(items=[dict(text='a')]*5),
                       dict(items=[dict(png=PNG)],vision=True),dict(chat='gpt-5.4',items=[dict(png=PNG)])]:
            self.assertRaises(Problem,self.app.call,'material81',dict(self.d,**change))
        self.assertEqual(self.app.db.recent(),[])
    def test_vision(self):
        self.app.extra['openai']='fake'
        data=dict(self.d,chat='gpt-5.4-mini',items=[dict(png=PNG,text='figure')],vision=True)
        with patch('talent.network7.request',return_value={'output':[{'type':'message','content':[{'type':'output_text','text':'{"answer":"Chart"}'}]}]}) as adapter:
            row,_=self.fixture.wait(self.app.call('material81',data)['id'])
            self.assertEqual(row['answer'],'Chart')
            self.assertNotIn(PNG,str(row))
            payload=adapter.call_args.kwargs['payload']
            self.assertFalse(payload['store'])
            self.assertNotIn('tools',payload)
            self.assertIn('data:image/png;base64,'+PNG,str(payload))

    def test_deepseek_vision(self):
        data=dict(self.d,chat='flash',items=[dict(png=PNG,text='图')])
        reply={'choices':[{'message':{'content':'{"answer":"图中标有 GPU"}'}}]}
        with patch('talent.providers.request',return_value=reply) as adapter:
            self.assertRaises(Problem,self.app.call,'material81',data)
            adapter.assert_not_called()
            row,_=self.fixture.wait(self.app.call('material81',dict(data,vision=True))['id'])
            self.assertEqual(row['answer'],'图中标有 GPU')
            self.assertNotIn(PNG,str(row))
            adapter.assert_called_once()
            payload=adapter.call_args.kwargs['payload']
            self.assertEqual(payload['model'],'deepseek-flash')
            self.assertNotIn('tools',payload)
            self.assertEqual(payload['messages'][1]['content'][-1]['image_url']['url'],'data:image/png;base64,'+PNG)
