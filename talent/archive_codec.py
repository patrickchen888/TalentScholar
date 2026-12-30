"""Versioned encrypted container. Never extract archive paths or execute imported SQL."""
import hashlib,json,os,secrets,sys,zipfile,zlib
from pathlib import Path
from .contracts import Problem

if os.name=='nt':
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'crypto_win'))

MAGIC=b'TSACC001'
MEMBER='account.tsa'
MAX_FILE=2*1024**3
MAX_RAW=8*1024**3
MAX_ROW=128*1024**2
BLOCK=256*1024

def aes(key,header):
    from Cryptodome.Cipher import AES
    c=AES.new(key,AES.MODE_GCM,nonce=header[24:],mac_len=16)
    c.update(header)
    return c

def selfcheck():
    header=MAGIC+os.urandom(28)
    key=os.urandom(32)
    a=aes(key,header)
    data,tag=a.encrypt_and_digest(b'TalentScholar')
    if aes(key,header).decrypt_and_verify(data,tag)!=b'TalentScholar':raise ValueError()

def derive(password,header):
    if not isinstance(password,str) or not 12<=len(password)<=128:
        raise Problem('请输入导出时的本机密码。')
    return hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),header[8:24],600000,32)

def encode(file,records,password):
    header=MAGIC+secrets.token_bytes(28)
    key=derive(password,header)
    cipher=aes(key,header)
    compressor=zlib.compressobj(6)
    total=0
    with zipfile.ZipFile(file,'w',zipfile.ZIP_STORED) as z,z.open(MEMBER,'w',force_zip64=True) as member:
        member.write(header)
        for record in records:
            line=json.dumps(record,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()+b'\n'
            total+=len(line)
            if len(line)>MAX_ROW or total>MAX_RAW:raise Problem('存档数据超出当前版本容量，已停止。')
            data=compressor.compress(line)
            if data:member.write(cipher.encrypt(data))
        member.write(cipher.encrypt(compressor.flush()))
        member.write(cipher.digest())
    if file.tell()>MAX_FILE:raise Problem('压缩后超过 2 GiB，未完成存档。')
    return key

def _read(z,key,header):
    with z.open(MEMBER) as f:
        if f.read(36)!=header:raise ValueError()
        n=z.getinfo(MEMBER).file_size-52
        if n<=0:raise ValueError()
        cipher=aes(key,header)
        while n:
            buf=f.read(min(BLOCK,n))
            if not buf:raise ValueError()
            n-=len(buf)
            yield cipher.decrypt(buf)
        cipher.verify(f.read(16))
        if f.read(1):raise ValueError()

def _records(blocks):
    dec=zlib.decompressobj()
    pending=bytearray()
    total=0
    for buf in blocks:
        while buf:
            data=dec.decompress(buf,BLOCK)
            buf=dec.unconsumed_tail
            total+=len(data)
            if total>MAX_RAW or dec.unused_data:raise ValueError()
            for piece in data.splitlines(keepends=True):
                pending.extend(piece)
                if len(pending)>MAX_ROW:raise ValueError()
                if piece.endswith(b'\n'):
                    yield json.loads(pending.decode('utf-8'))
                    pending.clear()
    if pending or not dec.eof:raise ValueError()

def decode(file,consumer,*,password=None,key=None):
    file.seek(0,2)
    size=file.tell()
    if not 150<=size<=MAX_FILE:raise ValueError()
    # Our writer emits a single entry, no ZIP comment or multi-volume records.
    file.seek(-22,2)
    end=file.read(22)
    if end[:4]!=b'PK\x05\x06' or end[8:12]!=b'\1\0\1\0' or int.from_bytes(end[12:16],'little')>512 or end[20:]!=b'\0\0':
        raise ValueError()
    file.seek(0)
    with zipfile.ZipFile(file) as z:
        if z.namelist()!=[MEMBER]:raise ValueError()
        entry=z.getinfo(MEMBER)
        if entry.compress_type!=zipfile.ZIP_STORED or entry.flag_bits or entry.file_size!=entry.compress_size or entry.file_size>size:raise ValueError()
        with z.open(MEMBER) as f:header=f.read(36)
        if len(header)!=36 or not header.startswith(MAGIC):raise Problem('无法识别存档容器，请使用兼容的客户端。')
        if key is None:key=derive(password,header)
        # Authenticate before parsing, then verify the stream again before staging commits.
        for _ in _read(z,key,header):pass
        stream=_records(_read(z,key,header))
        result=consumer(stream)
        if any(True for _ in stream):raise ValueError()
        return key,result
