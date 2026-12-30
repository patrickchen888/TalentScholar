"""Local, authenticated account snapshots. All entry points run under Accounts.lock."""
from .vault import VAULT_SUFFIX
import base64,copy,hmac,os,secrets,sqlite3,tempfile,time
from contextlib import closing
from . import archive_codec as codec,archive_schema as schema,team
from .contracts import Problem
from .pipeline import read,write
from .store import Store
from .vault import Vault

def destination(owner):
    return owner.root.resolve().parent/('TalentScholar-account-'+time.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(5)+'.zip')

def clear(owner,t):
    held=owner.archives.pop(t,None)
    if held and 'file' in held:held['file'].close()

def expire(owner):
    for t,item in list(owner.archives.items()):
        if time.monotonic()>item['until']:clear(owner,t)

def password(owner,uid,pwd):
    from .accounts import derive
    salt,expected=owner.db.execute('SELECT salt,digest FROM users WHERE uid=?',(uid,)).fetchone()
    now=time.monotonic()
    owner.failures[:]=[x for x in owner.failures if now-x<60]
    if len(owner.failures)>=10:raise Problem('尝试过于频繁，请稍后再试。')
    if not isinstance(pwd,str) or not 12<=len(pwd)<=128 or not hmac.compare_digest(derive(pwd,salt),expected):
        owner.failures.append(now)
        raise Problem('本机密码错误，未更改账号。')

def idle(owner,uid,app):
    db=app.db.db
    if (owner.active.get(uid) or app.campaign.syncing or any(v.get('running') for v in app.duty.current.values())
        or db.execute("SELECT 1 FROM batches WHERE json_extract(content,'$.state')='running'").fetchone()
        or db.execute("SELECT 1 FROM jobs WHERE state IN ('running','queued')").fetchone()
        or db.execute("SELECT 1 FROM dispatch4 WHERE state='sending'").fetchone()
        or db.execute("SELECT 1 FROM mail WHERE state='sending'").fetchone()):
        raise Problem('任务、收件或投递仍在执行，请等结束后重新操作。')

def vaults(root,uid,pwd):
    master=Vault(root/(uid+VAULT_SUFFIX),uid,pwd)
    slots={'deepseek':master}
    for name in schema.SLOTS[1:]:
        v=copy.copy(master)
        v.path=master.path.with_suffix('.'+name+VAULT_SUFFIX)
        v.entropy=master.entropy+b'/'+name.encode()
        if master.legacy:v.legacy=master.legacy+b'/'+name.encode()
        slots[name]=v
    return slots

def saved(app):
    out={}
    if not app.vault:return out
    for k,slot in dict(app.slots7,deepseek=app.vault).items():
        if slot.path.exists():
            out[k]=slot.load()
            if not out[k]:raise Problem('未能解锁已保存的凭据。请重新配置或移除失效凭据后再备份。')
    return out

def export(path,app,email,pwd):
    db=app.db.db
    created=False
    try:
        credentials=saved(app)
        with db:
            with path.open('x+b') as f:
                created=True
                if os.name!='nt':os.chmod(path,0o600)
                codec.encode(f,schema.records(db,email,credentials),pwd)
                f.flush()
                os.fsync(f.fileno())
            with path.open('rb') as f:
                _,(summary,checked)=codec.decode(f,lambda rows:schema.consume(rows,email),password=pwd)
                if checked!=credentials or summary['counts']!=schema.counts(db):raise ValueError()
        return summary
    except Exception as exc:
        if created:
            try:path.unlink(missing_ok=True)
            except OSError:pass
        if isinstance(exc,Problem):raise
        raise Problem('完整存档写入或回读失败，原账号保留。请检查空间、权限或重新安装。') from None

def stage(owner,h,email,pwd,old):
    from . import accounts,lifecycle
    uid=secrets.token_hex(16)
    root=owner.root
    path=root/(uid+'.sqlite3')
    # Crash before commit: this unused UID is reclaimed on next boot.
    with owner.db:owner.db.execute('INSERT INTO cleanup VALUES(?)',(uid,))
    try:
        with closing(Store(path)) as new,new.db as db:
            _,(summary,keys)=codec.decode(h['file'],lambda rows:schema.consume(rows,email,db),key=h['key'])
            if summary!=h['summary'] or schema.counts(db)!=summary['counts']:raise ValueError()
            plans=read(db,'plans7',{})
            for job in plans.values():job['active']=False
            if plans:write(db,'plans7',plans)
            # A rollback must not erase a later opt-out.
            db.executemany('INSERT OR IGNORE INTO suppression VALUES(?)',old.execute('SELECT email FROM suppression'))
            if db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:raise ValueError()
        if keys:
            if not accounts.USE_WINDOWS_VAULT:raise Problem('存档含凭据，请在 Windows 或 macOS 上恢复。')
            slots=vaults(root,uid,pwd)
            for k,v in keys.items():
                slots[k].save(v)
                if slots[k].load()!=v:raise Problem('目标设备无法保存凭据，未切换账号。')
        # Reopen through normal startup and exercise both workspace and configuration readers.
        with closing(owner.factory(path)) as check:
            if accounts.USE_WINDOWS_VAULT:
                check.unlock(Vault(root/(uid+VAULT_SUFFIX),uid,pwd))
                if any(slot.error for slot in [check.vault,*check.slots7.values()]):raise ValueError()
            check.call('state',{})
        return uid
    except Exception:
        lifecycle.purge(owner,uid)
        raise

def revision(store):
    db=store.db
    # Same connection updates incl. scheduled work invalidate a pending replacement.
    return (db.total_changes-getattr(store,'team_ticks',0),db.execute('PRAGMA data_version').fetchone()[0])

def handle(owner,t,app,d):
    from . import lifecycle
    uid,email,_=owner.sessions[t]
    op=d.get('op')
    store=app.db
    db=store.db
    if op in ('prepare','begin'):
        clear(owner,t)
        h=dict(ticket=secrets.token_urlsafe(24),until=time.monotonic()+300,path=destination(owner),phase=op)
        if op=='begin':
            size=d.get('size')
            if type(size)!=int or not 150<=size<=codec.MAX_FILE:raise Problem('请选择完整的账号 ZIP，文件上限 2 GiB。')
            h.update(file=tempfile.TemporaryFile(dir=owner.root),size=size)
        owner.archives[t]=h
        with store.lock:
            return dict(ticket=h['ticket'],path=str(h['path']),email=email,counts=schema.counts(db))
    h=owner.archives.get(t)
    if not h or h['ticket']!=d.get('ticket'):raise Problem('存档操作已失效，请重新打开。')
    final=True
    try:
        if op=='cancel':return {}
        if op=='chunk' and h['phase']=='begin':
            f=h['file']
            block=base64.b64decode(d['data'],validate=True)
            if not 0<len(block)<=524288 or f.tell()!=d.get('offset') or f.tell()+len(block)>h['size']:raise ValueError()
            f.write(block)
            final=False
            h['until']=time.monotonic()+300
            return dict(offset=f.tell())
        if op=='inspect' and h['phase']=='begin':
            if h['file'].tell()!=h['size']:raise ValueError()
            key,(summary,_)=codec.decode(h['file'],lambda rows:schema.consume(rows,email),password=d.get('password'))
            with store.lock:
                h.update(phase='ready',key=key,summary=summary,rev=revision(store),until=time.monotonic()+180)
                current=schema.counts(db)
            final=False
            return dict(summary=summary,current=current,email=email,path=str(h['path']))
        if d.get('confirm') is not True or (op,h['phase']) not in [('export','prepare'),('restore','ready')]:raise ValueError()
        pwd=d.get('password')
        password(owner,uid,pwd)
        with store.lock:
            idle(owner,uid,app)
            if op=='restore' and revision(store)!=h['rev']:raise Problem('当前工作区有新变化，请重新预览后恢复。')
            summary=export(h['path'],app,email,pwd)
            if op=='export':return dict(path=str(h['path']),summary=summary)
            paired=read(db,team.KEY,None)
            try:new=stage(owner,h,email,pwd,db)
            except Exception as exc:
                raise Problem('新工作区校验或凭据迁移失败，仍使用原账号。回退包位于 '+str(h['path'])) from exc
            lifecycle.freeze(app)
        return lifecycle.switch(owner,uid,email,pwd,app,new,paired,h['path'],dict(restored=True))
    except Problem:raise
    except Exception:
        raise Problem('存档密码错误、内容损坏或无法完成校验。请检查文件、可用空间与版本。') from None
    finally:
        if final:clear(owner,t)
