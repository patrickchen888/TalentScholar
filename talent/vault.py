"""Per-login Windows DPAPI storage, with account-password-bound additional entropy."""
import ctypes
from ctypes import wintypes
import hashlib
import os
import tempfile
from .contracts import Problem

class Blob(ctypes.Structure):
    _fields_=[('size',wintypes.DWORD),('data',ctypes.c_void_p)]

def dpapi(raw,entropy,*,decrypt=False):
    crypt=ctypes.WinDLL('crypt32',use_last_error=True)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    fn=crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    ptr=ctypes.POINTER(Blob)
    fn.argtypes=[ptr,ctypes.c_void_p,ptr,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ptr]
    fn.restype=wintypes.BOOL
    free=kernel.LocalFree
    free.argtypes=[ctypes.c_void_p]
    free.restype=ctypes.c_void_p
    buf=ctypes.create_string_buffer(raw)
    extra=ctypes.create_string_buffer(entropy)
    source=Blob(len(raw),ctypes.addressof(buf))
    salt=Blob(len(entropy),ctypes.addressof(extra))
    output=Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN, user scope. No machine-wide key.
        if not fn(ctypes.byref(source),None,ctypes.byref(salt),None,None,1,ctypes.byref(output)):
            raise OSError('Windows credential operation failed')
        return ctypes.string_at(output.data,output.size)
    finally:
        ctypes.memset(buf,0,len(buf))
        ctypes.memset(extra,0,len(extra))
        if output.data:
            ctypes.memset(output.data,0,output.size)
            free(output.data)

def valid(k):
    return isinstance(k,str) and 12<=len(k)<=512 and k.isascii() and k.isprintable() and ' ' not in k

# Legacy DPAPI derivation domain, only for reading unversioned credentials.
V4_HEADER=b'TS4\x00'
V3_SALT_PREFIX=bytes.fromhex('6970672f76332f6b65792f')

class Vault:
    def __init__(self,path,uid,password):
        self.path=path
        def derive(prefix):
            return hashlib.pbkdf2_hmac('sha256',password.encode(),prefix+uid.encode(),600000)
        self.entropy=derive(b'TalentScholar/v4/key/')
        self.legacy=None
        for item in path.parent.glob(path.stem+'*.dpapi'):
            try:
                with item.open('rb') as f:
                    if f.read(len(V4_HEADER))!=V4_HEADER:
                        self.legacy=derive(V3_SALT_PREFIX)
                        break
            except OSError:continue
        self.error=''

    def load(self):
        if not self.path.exists():
            return ''
        try:
            raw=self.path.read_bytes()
            current=raw.startswith(V4_HEADER)
            key=self.entropy if current else self.legacy
            if key is None:raise ValueError()
            value=dpapi(raw[len(V4_HEADER):] if current else raw,key,decrypt=True).decode('ascii')
            if valid(value):
                if not current:
                    try:self.save(value)
                    except Problem:self.error='已解锁旧凭据，未能更新本地格式，原件已保留。'
                return value
        except (OSError,ValueError,AttributeError):
            pass
        self.error='无法解锁已保存的 Key。请使用原 Windows 用户，或在设置中重新配置。'
        return ''

    def save(self,key):
        if not valid(key):
            raise Problem('请检查 API Key 格式。')
        temp=None
        try:
            data=dpapi(key.encode('ascii'),self.entropy)
            if not data or dpapi(data,self.entropy,decrypt=True)!=key.encode('ascii'):
                raise OSError()
            with tempfile.NamedTemporaryFile(dir=self.path.parent,delete=False) as f:
                temp=f.name
                f.write(V4_HEADER+data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp,self.path)
            self.error=''
        except (OSError,AttributeError):
            raise Problem('Windows 加密保存失败，未覆盖原有配置。可取消勾选“记住”仅本次使用。') from None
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

# Same account archive format on both systems. Never mix native vault files.
import sys
VAULT_SUFFIX = '.dpapi'
if sys.platform == 'darwin':
    from .mac_vault import Vault
    VAULT_SUFFIX = '.vault'
