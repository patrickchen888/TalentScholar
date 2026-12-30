"""Local Whisper CLI adapter. Audio never enters a job, database or hosted model."""
import array, sys, base64, binascii, io, os, subprocess, tempfile, threading, wave
from pathlib import Path
from .contracts import Problem

HOME=Path(__file__).resolve().parent.parent/'voice'
MODEL='ggml-small.bin'
BIN='whisper-cli.exe' if os.name=='nt' else 'whisper-cli'
LOCK=threading.BoundedSemaphore(1)
MAX_SECONDS=120

def ready():
    return (HOME/BIN).is_file() and (HOME/MODEL).is_file()

def decode(value,limit):
    if not isinstance(value,str) or not 1<=len(value)<=4*((limit+2)//3):
        raise Problem('文件过大或内容为空。')
    try:
        raw=base64.b64decode(value,validate=True)
    except (ValueError,binascii.Error):
        raise Problem('无法读取文件内容。') from None
    if not 0<len(raw)<=limit:raise Problem('文件大小超出限制。')
    return raw

def transcribe(d):
    if not ready():raise Problem('请先配置本地 Whisper。')
    lang=d.get('lang','auto')
    if lang not in ('zh','en','auto'):raise Problem('不支持该语种。')
    data=decode(d.get('audio'),MAX_SECONDS*32000+44)
    try:
        with wave.open(io.BytesIO(data),'rb') as src:
            n=src.getnframes()
            if (src.getnchannels(),src.getframerate(),src.getsampwidth())!=(1,16000,2) or not 3200<=n<=16000*MAX_SECONDS:
                raise Problem('请录制 0.2 至 120 秒的语音。')
            frames=src.readframes(n)
        if len(frames)!=2*n:raise Problem('录音不完整，请重试。')
    except (ValueError,wave.Error,EOFError,OverflowError):
        raise Problem('录音格式无效。') from None
    pcm=array.array('h',frames)
    if sys.byteorder!='little':pcm.byteswap()
    # Reject digital silence and a solitary mic click before decoding.
    if sum(abs(x)>80 for x in pcm)<160:
        raise Problem('没有检测到清晰声音，请检查麦克风后重试。')
    if not LOCK.acquire(False):raise Problem('本地听写正在处理上一段，请稍后重试。')
    try:
        # Relative ASCII paths also work for Windows usernames containing non-ASCII characters.
        with tempfile.TemporaryDirectory(dir=HOME,prefix='ts-') as tmp:
            with wave.open(str(Path(tmp)/'audio.wav'),'wb') as out:
                out.setparams((1,2,16000,n,'NONE','not compressed'))
                out.writeframes(frames)
            args=[str(HOME/BIN),'-m','../'+MODEL,'-f','audio.wav','-nt','-np','-l',lang,
                  '-t',str(min(8,os.cpu_count() or 2)),'-otxt','-of','draft']
            p=subprocess.run(args,cwd=tmp,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,timeout=135,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if p.returncode:raise Problem('Whisper 启动失败。请检查模型及配套 DLL。')
            text=(Path(tmp)/'draft.txt').read_text('utf-8-sig').strip()
            if not text or text in ('[BLANK_AUDIO]','[silence]'):raise Problem('未听清语音，请重试。')
            return {'text':text}
    except subprocess.TimeoutExpired:raise Problem('本地转写超时，请分段录入。') from None
    except (ValueError,OSError):raise Problem('本地听写组件不可用，请检查 Whisper 配置。') from None
    finally:LOCK.release()

