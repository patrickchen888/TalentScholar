"""Password-confirmed, workspace-scoped reset and local account closure."""
from .vault import VAULT_SUFFIX
import os, re, secrets, sqlite3, time
from contextlib import closing
from pathlib import Path
from . import advisor75, coach92, team, archive
from .contracts import Problem
from .pipeline import read,write
from .store import Store

def initialize(owner):
    owner.challenges={}
    owner.active={}
    owner.db.execute('PRAGMA secure_delete=ON')
    owner.db.execute('CREATE TABLE IF NOT EXISTS cleanup(uid TEXT PRIMARY KEY)')
    for uid, in owner.db.execute('SELECT uid FROM cleanup').fetchall():
        purge(owner,uid)

def purge(owner,uid):
    # Only unlink retired workspace files. Never traverse directories or a live ID.
    if not re.fullmatch('[0-9a-f]{32}',uid) or owner.db.execute('SELECT 1 FROM users WHERE uid=?',(uid,)).fetchone():
        return False
    try:
        for path in owner.root.glob(uid+'.*'):
            path.unlink(missing_ok=True)
        with owner.db:owner.db.execute('DELETE FROM cleanup WHERE uid=?',(uid,))
        return True
    except (OSError,sqlite3.Error):return False

def snapshot(store):
    p=advisor75.profile(store.db)
    s=coach92.load(store.db)
    if not s['dev']:raise Problem('请先在通用设置中开启开发者模式。')
    return dict(count=len(p['lessons'])),coach92.revision(s,p)

def fresh(owner,store):
    # Allow-list only settings. No sender, profile, CRM, leads, text rules or auth.
    old=store.db
    keep={k:read(old,k,None) for k in ('ui','models7','rehearsal72','grobid6')}
    p=advisor75.profile(old)
    keep['advisor75']={k:p[k] for k in ('mentor','intern','tone','enabled','share')}
    keep['advisor75']['lessons']=[]
    uid=secrets.token_hex(16)
    try:
        with closing(Store(owner.root/(uid+'.sqlite3'))) as clean,clean.db as db:
            archive.schema.identity(db)
            for k,v in keep.items():
                if v is not None:write(db,k,v)
            c=coach92.load(db)
            c['dev']=True
            write(db,coach92.KEY,c)
            if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError()
        return uid
    except Exception:
        purge(owner,uid)
        raise Problem('无法建立新工作区，未清除原账号。请检查磁盘和目录权限。') from None

def lifecycle(owner,t,app,d):
    uid,email,_=owner.sessions[t]
    kind=d.get('kind')
    if kind not in ('reset','delete'):raise Problem('请选择账号操作。')
    store=app.db
    now=time.monotonic()
    with store.lock:
        info,rev=snapshot(store)
        if d.get('stage')=='preview':
            token=secrets.token_urlsafe(24)
            path=archive.destination(owner)
            owner.challenges[t]=(kind,rev,token,now+180,path)
            return dict(info,path=str(path),email=email,ticket=token)
        c=owner.challenges.pop(t,None)
        if (d.get('stage')!='confirm' or d.get('confirm') is not True or not c or
            c[:2]!=(kind,rev) or c[2]!=d.get('ticket') or now>c[3]):
            raise Problem('确认已失效，请重新打开账号操作。')
        pwd=d.get('password')
        archive.password(owner,uid,pwd)
        archive.idle(owner,uid,app)
        paired=read(store.db,team.KEY,None)
        archive.export(c[4],app,email,pwd)
        new=fresh(owner,store) if kind=='reset' else None
        freeze(app)
    return switch(owner,uid,email,pwd,app,new,paired,c[4],info)

def freeze(app):
    app.planner.enabled=False
    app.campaign.deadline=0
    app.duty.current.clear()

def switch(owner,uid,email,pwd,app,new,paired,path,info):
    from .accounts import TTL,USE_WINDOWS_VAULT,Vault
    # Workers may need the store lock to finish. The auth lock still excludes new calls.
    for key,s in list(owner.sessions.items()):
        if s[0]==uid:
            archive.clear(owner,key)
            owner.sessions.pop(key)
            owner.challenges.pop(key,None)
            owner.team_pending.pop(key,None)
            owner.joined_at.pop(key,None)
    owner.apps.pop(uid)
    try:
        app.close()
        with owner.db:
            if new:owner.db.execute('DELETE FROM cleanup WHERE uid=?',(new,))
            if new:owner.db.execute('UPDATE users SET uid=? WHERE uid=?',(new,uid))
            else:owner.db.execute('DELETE FROM users WHERE uid=?',(uid,))
            owner.db.execute('INSERT INTO cleanup VALUES(?)',(uid,))
    except Exception:
        if new:purge(owner,new)
        raise Problem('账号切换失败，原工作区保留，请重新登录。备份位于 '+str(path)) from None
    result=dict(info,teamRemoved=team.remove(paired),path=str(path),removed=purge(owner,uid),deleted=not new)
    if new:
        try:
            newapp=owner.apps[new]=owner.factory(owner.root/(new+'.sqlite3'))
            if USE_WINDOWS_VAULT:newapp.unlock(Vault(owner.root/(new+VAULT_SUFFIX),new,pwd))
            newapp.campaign.deadline=time.monotonic()+TTL
            newapp.planner.start()
            token=secrets.token_urlsafe(32)
            owner.sessions[token]=(new,email,newapp.campaign.deadline)
            owner.joined_at[token]=team.now()
            result['token']=token
        except Exception:result['login']=True
    return result
