"""Local password identities. No outbound verification, no shared workspace."""
from .vault import VAULT_SUFFIX
import hashlib
import hmac
from pathlib import Path
import re
import os
from .vault import Vault
from . import team,archive
import secrets
import sqlite3
import threading
import time
from .contracts import Problem

import sys
USE_WINDOWS_VAULT=os.name=='nt' or sys.platform=='darwin'
FIRST='owner@example.invalid'  # Synthetic test fixture only. Account identity is never preassigned.
TTL=8*3600
ITERATIONS=600000

class SignInRequired(Exception):
    pass

def derive(password,salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode(),salt,ITERATIONS)

class Accounts:
    def __init__(self,path,factory):
        self.root=Path(path).with_suffix('.workspaces')
        self.root.mkdir(mode=0o700,exist_ok=True)
        self.db=sqlite3.connect(path,check_same_thread=False)
        self.db.execute('CREATE TABLE IF NOT EXISTS users(email TEXT PRIMARY KEY, uid TEXT UNIQUE, salt BLOB, digest BLOB)')
        self.factory=factory
        self.lock=threading.RLock()
        self.sessions={}
        self.team_pending={}
        self.archives={}
        self.joined_at={}
        self.apps={}
        self.failures=[]
        from .lifecycle import initialize
        initialize(self)

    def revoke(self,t,reason="退出"):
        archive.clear(self,t)
        self.team_pending.pop(t,None)
        self.joined_at.pop(t,None)
        self.challenges.pop(t,None)
        uid,email,_=self.sessions.pop(t)
        team.event(self.apps[uid],email,reason)
        self.apps[uid].clear()

    def dispatch(self,action,d,t):
        with self.lock:
            archive.expire(self)
            now=time.monotonic()
            for sid,(_,_,expiry) in list(self.sessions.items()):
                if expiry<=now:
                    self.revoke(sid,"到期")
            if action=='me':
                owner=self.db.execute('SELECT email FROM users ORDER BY rowid LIMIT 1').fetchone()
                first=owner is None
                email=self.sessions[t][1] if t in self.sessions else ''
                return dict(first=first,email=email,role='admin' if owner and email==owner[0] else 'user')
            if action in ('register','login'):
                if t in self.sessions:
                    raise Problem('请先退出当前账号。')
                email=d['email'].strip().lower()
                pwd=d['password']
                if len(email)>254 or not re.fullmatch(r"[a-z0-9_.+-]+@[a-z0-9.-]+\.[a-z]{2,}",email):
                    raise Problem('请输入邮箱格式的账号。')
                if not isinstance(pwd,str) or not 12<=len(pwd)<=128 or not pwd.strip():
                    raise Problem('请设置 12 至 128 字符的本地密码。')
                self.failures=[x for x in self.failures if now-x<60]
                if len(self.failures)>=10:
                    raise Problem('尝试过于频繁，请稍后再试。')
                row=self.db.execute('SELECT uid,salt,digest FROM users WHERE email=?',(email,)).fetchone()
                if action=='register':
                    if row:
                        raise Problem('本机已注册该账号，请登录。')
                    uid=secrets.token_hex(16)
                    salt=secrets.token_bytes(16)
                    with self.db:
                        self.db.execute('INSERT INTO users VALUES(?,?,?,?)',(email,uid,salt,derive(pwd,salt)))
                else:
                    computed=derive(pwd,row[1] if row else bytes(16))
                    if not row or not hmac.compare_digest(computed,row[2]):
                        self.failures.append(now)
                        raise Problem('账号或本地密码错误。')
                    uid=row[0]
                for sid,(owner,_,_) in list(self.sessions.items()):
                    if owner==uid:
                        self.revoke(sid,"重新登录")
                if uid not in self.apps:
                    self.apps[uid]=self.factory(self.root/(uid+'.sqlite3'))
                if USE_WINDOWS_VAULT:
                    vault=Vault(self.root/(uid+VAULT_SUFFIX),uid,pwd)
                    self.apps[uid].unlock(vault)
                workspace=self.apps[uid].db
                with workspace.lock,workspace.db as db:archive.schema.identity(db)
                token=secrets.token_urlsafe(32)
                self.apps[uid].campaign.deadline=now+TTL
                self.apps[uid].planner.start()
                self.sessions[token]=(uid,email,now+TTL)
                self.joined_at[token]=team.now()
                if team.event(self.apps[uid],email,'注册' if action=='register' else '登录'):team.watch(self)
                return dict(email=email,token=token)
            if t not in self.sessions:
                raise SignInRequired
            if action=='logout':
                self.revoke(t)
                return {'ok':True}
            uid=self.sessions[t][0]
            app=self.apps[uid]
            if action=='archive3':return archive.handle(self,t,app,d)
            if action=='team1':
                try:return team.handle(self,t,app,d)
                except (OSError,ValueError):raise Problem(team.WARN) from None
            if action=='account-life':
                from .lifecycle import lifecycle
                return lifecycle(self,t,app,d)
            # Serialize credential changes with revocation. Network calls use their
            # snapshot or a consumed one-time approval and never modify credentials.
            if action not in ('extract81','transcribe81','probe','probe-new','confirm','desk-paper-preview','desk-paper-check'):
                return app.call(action,d)
            self.active[uid]=self.active.get(uid,0)+1
        try:return app.call(action,d)
        finally:
            with self.lock:
                self.active[uid]-=1
                if not self.active[uid]:self.active.pop(uid)

    def close(self):
        for t in list(self.archives):archive.clear(self,t)
        if getattr(self,'team_worker',None):
            self.team_stop.set()
            self.team_worker.join()
        for uid,email,_ in list(self.sessions.values()):team.event(self.apps[uid],email,'停止服务')
        for app in self.apps.values():
            app.close()
        self.db.close()
