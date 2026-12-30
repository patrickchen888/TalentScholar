"""Mac local secrets. Account export continues to use the original TSACC001 codec."""
import hashlib,os,tempfile
from Cryptodome.Cipher import AES
from .contracts import Problem
V4_HEADER=b'TSM1\x00'
def sealed(raw,entropy,*,decrypt=False):
    nonce=raw[:12] if decrypt else os.urandom(12)
    if decrypt and len(raw)<28:raise ValueError()
    key=hashlib.sha256(b'TalentScholar/Mac/keys/v1\0'+entropy).digest()
    cipher=AES.new(key,AES.MODE_GCM,nonce=nonce,mac_len=16)
    cipher.update(V4_HEADER)
    if decrypt:return cipher.decrypt_and_verify(raw[12:-16],raw[-16:])
    body,tag=cipher.encrypt_and_digest(raw)
    return nonce+body+tag

def valid(k):
    return isinstance(k,str) and 12<=len(k)<=512 and k.isascii() and k.isprintable() and ' ' not in k

class Vault:
    def __init__(self,path,uid,password):
        self.path=path
        self.entropy=hashlib.pbkdf2_hmac('sha256',password.encode(),b'TalentScholar/Mac/v1/'+uid.encode(),600000)
        self.legacy=None
        self.error=''

    def load(self):
        if not self.path.exists():return ''
        try:
            raw=self.path.read_bytes()
            if not raw.startswith(V4_HEADER):raise ValueError()
            value=sealed(raw[len(V4_HEADER):],self.entropy,decrypt=True).decode('ascii')
            if valid(value):return value
        except (OSError,ValueError,AttributeError):pass
        self.error='无法解锁保存的凭据。请核对账号或在设置中重新配置。'
        return ''

    def save(self,key):
        if not valid(key):
            raise Problem('请检查 API Key 格式。')
        temp=None
        try:
            data=sealed(key.encode('ascii'),self.entropy)
            if not data or sealed(data,self.entropy,decrypt=True)!=key.encode('ascii'):
                raise OSError()
            with tempfile.NamedTemporaryFile(dir=self.path.parent,delete=False) as f:
                temp=f.name
                f.write(V4_HEADER+data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp,self.path)
            self.error=''
        except (OSError,AttributeError):
            raise Problem('本机加密保存失败，未覆盖原有配置。可取消勾选“记住”仅本次使用。') from None
        finally:
            if temp and os.path.exists(temp):
                try:
                    os.unlink(temp)
                except OSError:
                    pass

    def forget(self):
        try:
            self.path.unlink(missing_ok=True)
            self.error=''
        except OSError:
            raise Problem('未能删除密钥，请检查本机文件权限。') from None
