import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from .contracts import Problem
from . import relay90
from .directory import SCHEMA,refresh_contacts

def uid():
    return uuid.uuid4().hex

def encode(data):
    return json.dumps(data,ensure_ascii=False)

class Store:
    """One local writer. Transitions update snapshot and history atomically."""
    def __init__(self,path):
        self.lock=threading.RLock()
        self.db=sqlite3.connect(path,check_same_thread=False,timeout=5)
        with self.db as db:
            # Some Python 3.10 Windows builds use SQLite without JSON1.
            try:db.execute("SELECT json_extract('{}','$.offline')")
            except sqlite3.OperationalError:
                db.create_function('json_extract',2,lambda raw,path:json.loads(raw).get(path[2:]))
            if db.execute('PRAGMA user_version').fetchone()[0] not in (0,1):
                raise Problem('数据库版本过新，已停止。请先备份。')
            if (str(path)!=':memory:' and db.execute("SELECT 1 FROM sqlite_master WHERE name='jobs'").fetchone()
                    and (db.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('contacts4','leads','settings4')").fetchone()[0]!=3
                        or not db.execute("SELECT 1 FROM sqlite_master WHERE name='relay90'").fetchone()
                        or not db.execute("SELECT 1 FROM settings4 WHERE id='v7-backup'").fetchone())):
                backup=Path(path).with_suffix('.before-v090-'+uid()+'.backup')
                with backup.open('xb'):
                    pass
                dest=sqlite3.connect(backup)
                try:
                    db.backup(dest)
                    if dest.execute('PRAGMA quick_check').fetchone()[0]!='ok':
                        raise Problem('旧版数据库备份校验失败，升级停止。')
                finally:
                    dest.close()
            db.executescript("""
            CREATE TABLE IF NOT EXISTS leads(job TEXT,ref TEXT,content TEXT,PRIMARY KEY(job,ref));
            CREATE TABLE IF NOT EXISTS batches(job TEXT PRIMARY KEY,content TEXT);
            CREATE TABLE IF NOT EXISTS notes(job TEXT,ref TEXT,content TEXT,PRIMARY KEY(job,ref));
            CREATE TABLE IF NOT EXISTS jobs(
              id TEXT PRIMARY KEY, thread TEXT, created REAL, state TEXT, content TEXT);
            CREATE INDEX IF NOT EXISTS idx_thread ON jobs(thread,created);
            CREATE TABLE IF NOT EXISTS mail(
              id TEXT PRIMARY KEY, created REAL, state TEXT, digest TEXT, recipient TEXT, subject TEXT);
            PRAGMA user_version=1;
            """)
            db.executescript(SCHEMA)
            db.executescript(relay90.SCHEMA)
            db.execute("UPDATE runs90 SET status='服务中断 · 未自动重跑',finished=? WHERE finished=0",(time.time(),))
            db.execute('CREATE INDEX IF NOT EXISTS dispatch_created72 ON dispatch4(created)')
            db.execute('CREATE INDEX IF NOT EXISTS dispatch_trial72 ON dispatch4(trial,created)')
            db.execute('CREATE INDEX IF NOT EXISTS mail_created72 ON mail(created)')
            # Earlier batch mirrors could have the subject and recipient shifted.
            db.execute("""UPDATE mail SET digest='outreach:'||id,
                recipient=(SELECT recipient FROM dispatch4 WHERE dispatch4.id=mail.id),
                subject=(SELECT json_extract(content,'$.subject') FROM dispatch4 WHERE dispatch4.id=mail.id)
                WHERE digest!='outreach:'||id AND EXISTS(SELECT 1 FROM dispatch4 WHERE dispatch4.id=mail.id AND trial=0)""")
            db.execute("INSERT OR IGNORE INTO settings4 VALUES('v7-backup','1')")
            if not db.execute("SELECT 1 FROM settings4 WHERE id='migrated'").fetchone():
                for job, in db.execute('SELECT job FROM leads UNION SELECT job FROM notes').fetchall():
                    refresh_contacts(db,job)
                db.execute("INSERT INTO settings4 VALUES('migrated','1')")
            db.execute("UPDATE dispatch4 SET state='cancelled' WHERE state IN ('queued','paused')")
            db.execute("UPDATE dispatch4 SET state='unknown' WHERE state='sending'")
            for job,data in db.execute('SELECT job,content FROM batches').fetchall():
                record=json.loads(data)
                if record['state']=='running':
                    record.update(state='stopped',message='进程中断，已保留已完成的查询。')
                    db.execute('UPDATE batches SET content=? WHERE job=?',(encode(record),job))
            for (payload,) in db.execute("SELECT content FROM jobs WHERE state IN ('queued','running')").fetchall():
                job=json.loads(payload)
                self._write(job,'interrupted','进程中断，未自动重跑。')
            db.execute("UPDATE mail SET state='unknown' WHERE state='sending'")

    def _write(self,j,status,note):
        j['state']=status
        j['events'].append([time.time(),note])
        self.db.execute("INSERT OR REPLACE INTO jobs VALUES(?,?,?,?,?)",
                        (j['id'],j['thread'],j['created'],status,encode(j)))
        if status in ('done','interrupted','cancelled','failed') and not j.get('offline'):
            relay90.report_job(self.db,j)

    def new(self,req):
        with self.lock,self.db:
            pending=self.db.execute("SELECT thread FROM jobs WHERE state IN ('queued','running')").fetchall()
            if len(pending)>=5 or (req['thread'],) in pending:
                raise Problem('该会话已有运行中的任务或队列满，请等待。')
            j=dict(req,id=uid(),created=time.time(),events=[],tokens=0,results=[],answer='',draft=None)
            self._write(j,'queued','已进入本地队列')
            return j['id']

    def get(self,id):
        with self.lock:
            r=self.db.execute("SELECT content FROM jobs WHERE id=?",(id,)).fetchone()
            if not r:
                raise Problem('没有找到任务。')
            return json.loads(r[0])

    def update(self,id,status,note,**changes):
        with self.lock,self.db:
            j=self.get(id)
            if j['state'] not in ('queued','running'):
                return False
            j.update(changes)
            self._write(j,status,note)
            return True

    def recent(self,thread=None,limit=80,include_demo=True):
        with self.lock:
            sql='SELECT content FROM jobs'
            args=[]
            if thread:
                sql+=' WHERE thread=?'
                args.append(thread)
            if not include_demo:sql+=(' AND ' if thread else ' WHERE ')+"coalesce(json_extract(content,'$.offline'),0)=0"
            raw=self.db.execute(sql+' ORDER BY created DESC LIMIT ?',args+[limit]).fetchall()
            return [json.loads(v[0]) for v in raw]

    def research(self,id):
        with self.lock:
            state=self.db.execute('SELECT content FROM batches WHERE job=?',(id,)).fetchone()
            found={ref:json.loads(data) for ref,data in self.db.execute('SELECT ref,content FROM leads WHERE job=?',(id,))}
            return (json.loads(state[0]) if state else {}),found

    def save_research(self,id,progress,items=()):
        with self.lock,self.db:
            self.db.execute('INSERT OR REPLACE INTO batches VALUES(?,?)',(id,encode(progress)))
            for ref,data in items:
                self.db.execute('INSERT OR REPLACE INTO leads VALUES(?,?,?)',(id,ref,encode(data)))

            if items:
                refresh_contacts(self.db,id)

    def notes(self,id):
        with self.lock:
            return {r:json.loads(d) for r,d in self.db.execute('SELECT ref,content FROM notes WHERE job=?',(id,))}

    def annotate(self,id,ref,record):
        with self.lock,self.db:
            self.db.execute('INSERT OR REPLACE INTO notes VALUES(?,?,?)',(id,ref,encode(record)))

            refresh_contacts(self.db,id)

    def reserve_mail(self,mid,digest,recipient,subject,snapshot=None):
        with self.lock,self.db:
            addr=recipient.strip().lower()
            from .directory import directory
            person=next((r for r in directory(self.db) if r['email']==addr),{})
            relay90.check_conflicts(self.db,[addr]+person.get('alternates',[]))
            if any(r['email']==addr and (r['conflict'] or r['stopPerson']) for r in directory(self.db)):
                raise Problem('该人选可能已联系、被禁止或存在身份冲突。')
            if (self.db.execute("SELECT 1 FROM suppression WHERE email=?",(addr,)).fetchone()
                or self.db.execute("SELECT 1 FROM dispatch4 WHERE recipient=? AND trial=0 AND state NOT IN ('cancelled','rejected')",(addr,)).fetchone()
                or self.db.execute("SELECT 1 FROM mail WHERE lower(trim(recipient))=? AND state!='rejected'",(addr,)).fetchone()):
                raise Problem('此地址已联系、已排队或禁止联系，已阻止重复发送。')
            if self.db.execute("SELECT 1 FROM mail WHERE id=? OR (digest=? AND state!='rejected')",(mid,digest)).fetchone():
                raise Problem('此邮件已尝试发送。请先核对发件箱，系统不会重复发送。')
            self.db.execute("INSERT INTO mail(id,created,state,digest,recipient,subject) VALUES(?,?,?,?,?,?)",
                            (mid,time.time(),'sending',digest,recipient,subject))
            if snapshot:
                from .pipeline import write
                write(self.db,'sent3:'+mid,{k:snapshot[k] for k in ('sender','to','subject','body')})

    def mail_done(self,mid,state):
        with self.lock,self.db:
            self.db.execute('UPDATE mail SET state=? WHERE id=?',(state,mid))

    def mails(self):
        with self.lock:
            return [dict(at=t,state=s,recipient=r,subject=sub) for t,s,r,sub in
                    self.db.execute('SELECT created,state,recipient,subject FROM mail ORDER BY created DESC LIMIT 12')]

    def close(self):
        self.db.close()
