"""Confirmed, account-scoped reset. Only explicitly marked synthetic rows are owned here."""
import sqlite3,tempfile
from contextlib import closing
from pathlib import Path
from .pipeline import read,write
from .contracts import Problem

def clear(app,d):
    db=app.db.db
    with app.db.lock:
        if d.get('confirm') is not True or not read(db,'rehearsal72',False):
            raise Problem('请先开启演练模式，并确认清除。')
        jobs=list(db.execute("SELECT id,thread,state FROM jobs WHERE json_extract(content,'$.offline')=1"))
        if any(s in ('running','queued') for _,_,s in jobs) or db.execute(
                "SELECT 1 FROM dispatch4 WHERE trial=1 AND state='sending'").fetchone():
            raise Problem('仍有演练正在执行，请稍后重试。')
        ids={k for k,_,_ in jobs}
        plans=read(db,'plans7',{})
        keep={key:p for key,p in plans.items() if not p['request'].get('offline')}
        for p in keep.values():
            p['history']=[h for h in p.get('history',[]) if h.get('id') not in ids]
        # One private pre-reset snapshot per workspace. Never replace the original on failure.
        path=db.execute('PRAGMA database_list').fetchone()[2]
        if path:
            src=Path(path)
            temp=None
            try:
                with tempfile.NamedTemporaryFile(dir=src.parent,delete=False) as handle:
                    temp=Path(handle.name)
                with closing(sqlite3.connect(temp)) as backup:
                    db.backup(backup)
                    if backup.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise OSError()
                temp.replace(src.with_suffix('.before-reset.backup'))
            except (OSError,sqlite3.Error):
                raise Problem('无法备份工作区，尚未清除。请检查磁盘和目录权限。') from None
            finally:
                if temp:temp.unlink(missing_ok=True)
        marks=read(db,'threads7',{})
        with db:
            for table in ('contacts4','leads','batches','notes'):
                db.executemany('DELETE FROM '+table+' WHERE job=?',[(key,) for key in ids])
            db.execute("DELETE FROM contacts4 WHERE json_extract(content,'$.trial')=1")
            db.executemany('DELETE FROM jobs WHERE id=?',[(key,) for key in ids])
            count=db.execute('DELETE FROM dispatch4 WHERE trial=1').rowcount
            openings=db.execute("DELETE FROM openings WHERE json_extract(content,'$.demo')=1").rowcount
            for t,meta in list(marks.items()):
                if t!='main' and any(thread==t for _,thread,_ in jobs) and not db.execute(
                       "SELECT 1 FROM jobs WHERE thread IN (?,?)",(t,'side_'+t)).fetchone():
                    del marks[t]
                    continue
                for action in ('pin','feedback'):
                    if action in meta:
                        meta[action]={k:v for k,v in meta[action].items() if k.rsplit('-',1)[0] not in ids}
            write(db,'threads7',marks)
            db.execute("DELETE FROM runs90 WHERE trial=1")
            write(db,'plans7',keep)
            db.execute("DELETE FROM settings4 WHERE id='trialFrom72'")
        for token,value in list(app.campaign.pending.items()):
            if value[2]:app.campaign.pending.pop(token,None)
        return dict(jobs=len(jobs),roles=openings,messages=count,plans=len(plans)-len(keep))
