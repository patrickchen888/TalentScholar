"""Optional per-account handoff via a private, locally synced folder. No network listener."""
import os, re, time, json, secrets, sqlite3, threading, tempfile
from pathlib import Path
from .contracts import Problem
from .pipeline import read, write
from . import coach92, advisor75

KEY='team1'
MARK='invite.ts'
NAME='TalentScholar-member.json'
WARN='无法更新本地同步文件。请检查文件夹、权限和同步软件。'
def now():return int(time.time())

def directory(value):
    if not isinstance(value,str) or len(value)>480 or value.startswith(('\\','//')):
        raise Problem('请使用已同步到本机的个人子目录。')
    path=Path(value)
    if not path.is_absolute() or '..' in path.parts or not re.fullmatch('TS-[0-9a-f]{24}',path.name):
        raise Problem('请粘贴管理员分给你的 TS- 开头的专属文件夹完整路径。')
    if os.name=='nt':
        import ctypes
        if not re.fullmatch('[a-zA-Z]:',path.drive) or ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor))!=3:
            raise Problem('请使用本机固定磁盘上的同步目录。')
    if any(p.is_symlink() or getattr(p,'is_junction',lambda:False)() for p in [path,*path.parents]):
        raise Problem('不支持目录链接。')
    mark=path/MARK
    if mark.is_symlink() or not mark.is_file() or mark.stat().st_size>80 or mark.read_text(encoding='utf8').strip()!='TalentScholar/1 '+path.name:
        raise Problem('未找到匹配的邀请标记。请等待文件同步完成。')
    return path

def owned(file,ident):
    if file.is_symlink() or not file.is_file() or file.stat().st_size>300000:return False
    x=json.loads(file.read_text(encoding='utf8'))
    return isinstance(x,dict) and x.get('format')=='TalentScholar.member.1' and x.get('pair')==ident

def payload(db,c):
    intern=None
    if c['intern']:
        p=advisor75.profile(db)
        # Never publish new or edited free text without another explicit review.
        chosen=[i for i in coach92.allowed(p) if coach92.digest([p['lessons'][i][k] for k in ('key','value')]) in c['approved']]
        intern=coach92.package(p,coach92.load(db),dict(selected=chosen,name=bool(p['intern']) and coach92.digest(p['intern'])==c['name']))['file']
    return dict(format='TalentScholar.member.1',pair=c['pair'],email=c['email'],registered=c['registered'],
                since=c['since'],updated=now(),online=c['online'],events=c['events'],tokens=c['tokens'],
                calls=c['calls'],unknown=c['unknown'],intern=intern)

def publish(db,c,first=False):
    path=directory(c['path'])
    file=path/NAME
    raw=json.dumps(payload(db,c),ensure_ascii=False).encode()
    if first:
        # Exclusive creation prevents accidental reuse of another user's slot.
        try:
            with file.open('xb') as out:out.write(raw)
        except FileExistsError:raise Problem('此目录已绑定账号，请申请新的专属子目录。') from None
    else:
        if not owned(file,c['pair']):raise Problem('配对文件缺失或已被替换，未写入。')
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(dir=path,delete=False) as f:
                tmp=Path(f.name)
                f.write(raw)
            os.replace(tmp,file)
        finally:
            if tmp:tmp.unlink(missing_ok=True)
    c.update(last=now(),error='')

def remove(c):
    if not c:return True
    try:
        f=directory(c['path'])/NAME
        if not owned(f,c['pair']):return False
        f.unlink()
        return True
    except (OSError,ValueError,Problem):return False

def sync(db,c):
    try:publish(db,c)
    except (OSError,Problem,ValueError):c['error']=WARN
    write(db,KEY,c)

def event(app,email,kind):
    store=app.db
    with store.lock,store.db as db:
        if kind=='注册':write(db,'registered1',now())
        c=read(db,KEY,None)
        if not c:return False
        c['online']=kind in ('注册','登录')
        c['events']=([[now(),kind]]+c['events'])[:40]
        sync(db,c)
        return True

def count(store,n):
    if not store or not hasattr(store,'lock'):return
    try:
        with store.lock,store.db as db:
            c=read(db,KEY,None)
            if not c:return
            c['calls']+=1
            if type(n)==int and 0<n<=100000000:c['tokens']+=n
            else:c['unknown']+=1
            write(db,KEY,c)
    except sqlite3.Error:pass

def watch(owner):
    if getattr(owner,'team_worker',None):return
    owner.team_stop=threading.Event()
    def loop():
        while not owner.team_stop.wait(10):
            with owner.lock:
                if owner.team_stop.is_set():return
                for sid,(uid,_,deadline) in list(owner.sessions.items()):
                    if deadline<=time.monotonic():
                        owner.revoke(sid,'到期')
                        continue
                    store=owner.apps[uid].db
                    with store.lock,store.db as db:
                        c=read(db,KEY,None)
                        if c and now()-c['last']>=20:
                            before=db.total_changes
                            sync(db,c)
                            store.team_ticks=getattr(store,'team_ticks',0)+db.total_changes-before
    owner.team_worker=threading.Thread(target=loop,daemon=True,name='team-snapshots')
    owner.team_worker.start()

def options(db):
    p=advisor75.profile(db)
    name=p['intern']
    try:coach92.portable(name,24)
    except Problem:name=''
    items=[dict(i=i,key=p['lessons'][i]['key'],value=p['lessons'][i]['value']) for i in coach92.allowed(p)]
    return dict(name=name,items=items,rev=coach92.digest(p))

def handle(owner,sid,app,d):
    _,email,_=owner.sessions[sid]
    store=app.db
    with store.lock,store.db as db:
        c=read(db,KEY,None)
        op=d.get('op')
        if op=='status':
            result=dict(email=email,connected=bool(c),**options(db))
            past=[json.loads(r[0]) for r in db.execute("SELECT content FROM settings4 WHERE id GLOB 'teamHistory3:*'")]
            result['past']=dict(records=len(past),calls=sum(x.get('calls',0) for x in past),tokens=sum(x.get('tokens',0) for x in past))
            if c:
                result.update({k:c[k] for k in ('path','since','tokens','unknown','calls','last','error','intern')})
                result.update(chosen=[r['i'] for r in result['items'] if coach92.digest([r['key'],r['value']]) in c['approved']],
                              nickname=bool(c['name']) and coach92.digest(result['name'])==c['name'])
            return result
        if op=='preview':
            if d.get('stop') is True and c:
                draft=None
            else:
                opt=options(db)
                if d.get('rev')!=opt['rev']:raise Problem('带教已变化，请重新检查。')
                path=directory(c['path'] if c else d.get('path'))
                if not c and (path/NAME).exists():raise Problem('此目录已绑定，请另选目录。')
                draft=c or dict(email=email,pair=secrets.token_hex(16),path=str(path),registered=read(db,'registered1',None),
                    online=True,since=now(),events=[[now(),'加入'],[owner.joined_at.get(sid,now()),'登录']],calls=0,tokens=0,unknown=0)
                selected=d.get('selected') if d.get('intern') is True else []
                if not isinstance(selected,list) or any(type(i)!=int or i not in [r['i'] for r in opt['items']] for i in selected):
                    raise Problem('请重新选择带教条目。')
                draft.update(intern=d.get('intern') is True,approved=[coach92.digest([r['key'],r['value']]) for r in opt['items'] if r['i'] in selected],
                             name=coach92.digest(opt['name']) if opt['name'] and d.get('name') is True and d.get('intern') is True else '')
            ticket=secrets.token_urlsafe(24)
            owner.team_pending[sid]=(ticket,time.monotonic()+180,draft,options(db)['rev'])
            return dict(ticket=ticket,path=(draft or c)['path'],email=email,stop=draft is None,
                        file=payload(db,draft)['intern'] if draft else None)
        held=owner.team_pending.pop(sid,None)
        if (op!='confirm' or d.get('confirm') is not True or not held or held[0]!=d.get('ticket') or
            held[1]<time.monotonic() or held[3]!=options(db)['rev']):raise Problem('确认已失效，请重试。')
        draft=held[2]
        if not draft:
            removed=remove(c)
            write(db,KEY,None)
            return dict(stopped=True,removed=removed)
        if c:
            for k in ('calls','tokens','unknown','events'):draft[k]=c[k]
        try:publish(db,draft,first=not c)
        except (OSError,ValueError):raise Problem(WARN) from None
        write(db,KEY,draft)
        watch(owner)
        return dict(ok=True)
