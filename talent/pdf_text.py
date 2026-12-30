"""Standalone, time-bounded local text extraction. Raw PDF lives only in memory."""
import subprocess,sys
from pathlib import Path

def read(raw):
    from .contracts import Problem
    if not raw.startswith(b'%PDF-') or len(raw)>12*1024**2:raise Problem('PDF 文件无效。')
    try:
        p=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).resolve())],input=raw,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=16,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        text=p.stdout.decode('utf8').strip()
        if not p.returncode and text:return text
    except (OSError,ValueError,subprocess.TimeoutExpired):pass
    raise Problem('文字提取失败，请改用 TEI 或粘贴可核实的署名。')

if __name__=='__main__':
    import io
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from pypdf import PdfReader
    reader=PdfReader(io.BytesIO(sys.stdin.buffer.read(12*1024**2+1)))
    sys.stdout.buffer.write(reader.pages[0].extract_text()[:16000].encode('utf-8'))
