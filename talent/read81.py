"""Read-only local document extraction. No external references, macro execution or remote OCR."""
import base64, io, os, re, shutil, struct, subprocess, sys, threading, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from talent.contracts import Problem
from talent.voice81 import decode

MAX=12000
LIMIT=12*1024**2
CAP=threading.BoundedSemaphore(2)
PRIVATE=re.compile(r'(?i)(?:\b(?:sk|xai)-[\w-]{10,}|bearer\s+\S+|[\w.+-]{1,100}@[\w.-]{1,180}\.[a-z]{2,}|(?:密码|密钥|token|授权码|api[_ ]?key)\s*[=:：]\s*\S+|(?<!\d)(?:\+?\d[ \t().-]?){9,14}\d(?!\d))')

def validate_png(raw):
    if raw[:16]!=b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' or len(raw)<33 or raw[-8:]!=b'IEND\xaeB\x60\x82':
        raise Problem('图片格式无效。')
    w,h=struct.unpack('>II',raw[16:24])
    if not 0<w<=3000 or not 0<h<=3000:raise Problem('请缩小图片后重试。')

# Fixed code only. No user text, path or parameter is interpreted as script.
WINOCR=r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Foundation,ContentType=WindowsRuntime]
$asTask=([System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq ('IAsyncOperation' + [char]96 + '1')
}|Select-Object -First 1)
function Resolve-WinTask($op,[Type]$type) {
  $task=$asTask.MakeGenericMethod($type).Invoke($null,@($op))
  return $task.GetAwaiter().GetResult()
}
$bytes=[Convert]::FromBase64String([Console]::In.ReadToEnd())
$stream=[IO.MemoryStream]::new($bytes)
$access=[System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($stream)
$decoder=Resolve-WinTask ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($access)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bmp=Resolve-WinTask ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$lang=[Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | Where-Object {$_.LanguageTag -match '^zh'} | Select-Object -First 1
if ($lang) {$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)}
else {$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()}
if (!$engine) {exit 2}
$result=Resolve-WinTask ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
foreach($line in $result.Lines){[Console]::WriteLine($line.Text)}
"""

def recognize(raw):
    validate_png(raw)
    def run(args,data):
        p=subprocess.run(args,input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                         timeout=23,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return '' if p.returncode else p.stdout.decode('utf-8-sig','replace').strip()
    if os.name=='nt':
        ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
        code=base64.b64encode(WINOCR.encode('utf-16le')).decode()
        try:
            text=run([str(ps),'-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',code],base64.b64encode(raw))
            if text:return text
        except (OSError,subprocess.TimeoutExpired):pass
        tool=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Tesseract-OCR/tesseract.exe'
    else:
        if sys.platform=='darwin':
            try:
                tool_path=Path(__file__).resolve().parents[1]/'vision.js'
                text=run(['/usr/bin/osascript','-l','JavaScript',str(tool_path)],raw)
                if text:return text
            except (OSError,subprocess.TimeoutExpired):pass
        tool=shutil.which('tesseract')
    if tool and Path(tool).is_file():
        langs=run([str(tool),'--list-langs'],b'').splitlines()
        selected='+'.join(x for x in ('chi_sim','eng','chi_tra') if x in langs)
        if selected:return run([str(tool),'stdin','stdout','-l',selected,'--psm','6'],raw)
    return ''

def document(ext,raw):
    if ext in ('txt','csv','md','tsv','json','log'):
        encoding='utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'
        try:text=raw.decode(encoding)
        except UnicodeDecodeError:text=raw.decode('gb18030')
        if '\0' in text:raise ValueError
        yield text
    elif ext=='xlsx':
        from talent.imports import read_book
        for sheet,rows in read_book(raw):
            yield '【'+sheet+'】'
            for row in rows:yield '\t'.join(row)
    elif ext in ('docx','pptx'):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if len(z.infolist())>3000 or sum(i.file_size for i in z.infolist())>48*1024**2:raise ValueError
            paths=['word/document.xml'] if ext=='docx' else sorted(
                (n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide[0-9]{1,4}\.xml',n)),key=lambda n:int(n[16:-4]))
            for i,path in enumerate(paths):
                data=z.read(path)
                if len(data)>12*1024**2 or b'\0' in data or re.search(br'<!\s*(DOCTYPE|ENTITY)',data,re.I):raise ValueError
                if ext=='pptx':yield '【幻灯片 '+str(i+1)+'】'
                for p in ET.fromstring(data).iterfind('.//{*}p'):
                    yield ''.join(t.text or '' for t in p.iterfind('.//{*}t'))
    elif ext=='pdf':
        from pypdf import PdfReader
        if not raw.startswith(b'%PDF-'):raise ValueError
        pdf=PdfReader(io.BytesIO(raw))
        if pdf.is_encrypted:raise ValueError
        for i in range(min(40,len(pdf.pages))):
            content=pdf.pages[i].extract_text().strip()
            if content:yield '【第 '+str(i+1)+' 页】\n'+content
        if len(pdf.pages)>40:yield '（仅解析前 40 页）'
    else:raise ValueError

def extract(d):
    raw=decode(d.get('data'),LIMIT)
    ext=d.get('ext')
    if ext not in ('png','txt','md','csv','tsv','json','log','docx','xlsx','pptx','pdf'):
        raise Problem('暂不支持该文件类型。旧版 Office 文件请另存为新版。')
    if not CAP.acquire(False):raise Problem('请等待当前文件解析完成。')
    try:
        if ext=='png':
            text=recognize(raw)
        else:
            result=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).resolve()),ext],input=raw,
                    stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=18,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if result.returncode:raise ValueError
            text=result.stdout.decode('utf8')
        text=text.strip()
        if not text and ext!='png':raise Problem('没有可读文字。扫描件请先将所需页面转为图片。')
        clipped=len(text)>MAX
        text,n=PRIVATE.subn('〔已遮盖〕',text)
        return dict(text=text[:MAX],cut=clipped,masked=n)
    except (ValueError,OSError,subprocess.TimeoutExpired):
        raise Problem('无法读取，请检查文件格式、大小、加密状态或本地识别组件。') from None
    finally:CAP.release()

if __name__=='__main__':
    total=0
    for part in document(sys.argv[1],sys.stdin.buffer.read(LIMIT+1)):
        if not part.strip():continue
        sys.stdout.buffer.write((part[:MAX+1]+'\n').encode('utf8'))
        total+=len(part)+1
        if total>MAX:break

