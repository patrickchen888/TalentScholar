"""Account-local handoffs, approval checkpoints and audit trail. No transport writes."""
import json, time
from uuid6 import uuid6
from .contracts import Problem
from .pipeline import read, write, edit, attach
from .directory import directory
from .mail import validate

from .inbound90 import fingerprint

SCHEMA="""
CREATE TABLE IF NOT EXISTS single90(id TEXT PRIMARY KEY,mid TEXT UNIQUE,sender TEXT,reply TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS relay90(
 id TEXT PRIMARY KEY,kind TEXT,source TEXT,target TEXT,ref TEXT,created REAL,
 state TEXT,content TEXT,rev INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS relay90_view ON relay90(state,created DESC);
CREATE INDEX IF NOT EXISTS relay90_ref ON relay90(ref,kind);
CREATE TABLE IF NOT EXISTS runs90(
 id TEXT PRIMARY KEY,kind TEXT,created REAL,due REAL,title TEXT,ref TEXT,
 status TEXT,trial INTEGER,finished REAL DEFAULT 0);
CREATE INDEX IF NOT EXISTS runs90_time ON runs90(created DESC);
"""

def new_id():
    return uuid6().hex

def log(db,kind,title,status,due=0,ref='',trial=False):
    key=new_id()
    now=time.time()
    db.execute('INSERT INTO runs90 VALUES(?,?,?,?,?,?,?,?,?)',
               (key,kind,now,due,title,ref,status,int(trial),0))
    return key

def finish(db,key,status,ref=''):
    db.execute('UPDATE runs90 SET status=?,ref=?,finished=? WHERE id=?',(status,ref,time.time(),key))

def event(db,kind,source,target,ref,content,key=None):
    return db.execute("INSERT OR IGNORE INTO relay90 VALUES(?,?,?,?,?,?,'open',?,0)",
        (key or new_id(),kind,source,target,ref,time.time(),json.dumps(content,ensure_ascii=False))).rowcount

def report_job(db,j):
    # A delegated search returns a local receipt, never a model-authored instruction.
    t=j['thread']
    meta=read(db,'threads7',{}).get(t,{})
    if meta.get('deleted') or not (meta.get('assignment75')==j['id'] or j.get('scheduled')):return
    state={'done':'检索完成','failed':'执行失败','interrupted':'执行中断','cancelled':'任务已停止'}[j['state']]
    event(db,'report',t,'main',j['id'],dict(title=state,who='定时任务' if j.get('scheduled') else '搜索员',
          text='已返回 '+str(len(j.get('results') or []))+' 条来源。请打开任务核对结果和补查进度。'),
          fingerprint('report',j['id']))

def valid_thread(store,t):
    from .plans import catalog
    if t!='main' and catalog(store,False).get(t,{}).get('archived',True):
        raise Problem('请选择未归档的正式会话。')
    return t

def check_conflicts(db,addresses,skip=''):
    for key,raw in db.execute("SELECT id,content FROM relay90 WHERE kind='draft' AND state='open' AND id!=?",(skip,)):
        if set(json.loads(raw)['addresses']).intersection(addresses):
            raise Problem('同一人已有待审邀约。请在触达中心的联络助理中继续核对或撤销原稿。')

def save_draft(c,d):
    deadline,role,trial,port,messages=c.pending.get(d.get('token'),(0,None,False,None,None))
    if trial or not messages or time.monotonic()>deadline:
        raise Problem('仅可暂存有效的正式邀约预览，请重新生成。')
    db=c.db
    key=messages[0].get('checkpoint') or new_id()
    source=messages[0].get('origin','main')
    edits={}
    rows={x['email']:x for x in directory(db)}
    names=[]
    for m in messages:
        addr=m['to']
        pair=d.get('edits',{}).get(addr,m)
        validate(pair['subject'],pair['body'])
        edits[addr]=dict(subject=pair['subject'],body=pair['body'])
        names.append(m['name'] or addr)
        r=rows.get(addr)
        if not r or r['state']!='new' or r['conflict']:raise Problem('名单已变，请刷新。')
        check_conflicts(db,[addr]+r['alternates'],key)
    data=dict(title=c.role(role)['label'],who='、'.join(names)[:120],text=str(len(edits))+' 封待逐一核对',
              role=role,addresses=list(edits),edits=edits,cta=messages[0]['cta90'],sender=messages[0]['sender'])
    if messages[0].get('checkpoint'):
        change=db.execute("""UPDATE relay90 SET content=?,created=?,rev=rev+1 WHERE id=?
         AND kind='draft' AND state='open' AND rev=?""",
         (json.dumps(data,ensure_ascii=False),time.time(),key,messages[0]['checkpointRev']))
        if not change.rowcount:raise Problem('该草稿已更新，请刷新。')
    else:event(db,'draft',source,'main',role,data,key)
    c.pending.clear()
    return dict(id=key)

def consume(db,messages):
    m=messages[0]
    if m.get('checkpoint'):
        changed=db.execute("""UPDATE relay90 SET state='done',rev=rev+1,content=?
            WHERE id=? AND kind='draft' AND state='open' AND rev=?""",
            (json.dumps(dict(title='已审批',text=str(len(messages))+' 封已入队')),m['checkpoint'],m['checkpointRev']))
        if not changed.rowcount:raise Problem('待审草稿已变动，请重新核对。')

def inbound(db,rows):
    total=0
    for r in rows:
        source='main'
        if r['kind']=='mail':
            row=db.execute("SELECT content FROM dispatch4 WHERE trial=0 AND id=?",(r['ref'],)).fetchone()
            if not row:
                if not db.execute("UPDATE single90 SET reply=? WHERE id=?",(str(int(time.time())),r['ref'])).rowcount:continue
            else:source=json.loads(row[0]).get('origin','main')
            db.execute("UPDATE dispatch4 SET reply=? WHERE id=? AND reply=''",(str(int(time.time())),r['ref']))
        data={k:r[k] for k in ('title','text','who')}
        if event(db,r['kind'],source,source,r['ref'],data,r['id']):total+=1
        elif r['text']:
            # A header-only match can acquire a snippet after explicit opt-in.
            db.execute("""UPDATE relay90 SET content=?,rev=rev+1 WHERE id=? AND state='open'
                AND json_extract(content,'$.text')=''""",(json.dumps(data,ensure_ascii=False),r['id']))
    return total

def page(db,d):
    p=d.get('page',1)
    if type(p)!=int or p<1 or p>10000000:raise Problem('页码无效。')
    limit=15
    rows=[]
    tab=d.get('tab','open')
    if tab=='sessions':
        from .plans import catalog_db
        demo=read(db,'rehearsal72',False)
        listing=['main']+[k for k,v in catalog_db(db,demo).items() if not v.get('archived')]
        total=len(listing)
        counts=dict(db.execute("SELECT target,count(*) FROM relay90 WHERE state='open' GROUP BY target"))
        for t in listing[(p-1)*limit:p*limit]:
            cond='' if demo else " AND coalesce(json_extract(content,'$.offline'),0)=0"
            x=db.execute('SELECT id,state,created FROM jobs WHERE thread=?'+cond+' ORDER BY created DESC LIMIT 1',(t,)).fetchone()
            stat=db.execute('SELECT content FROM batches WHERE job=?',(x[0],)).fetchone() if x else None
            rows.append(dict(id=t,source=t,kind='session',job=x[1] if x else '',at=x[2] if x else 0,
                        pending=counts.get(t,0),progress=json.loads(stat[0]).get('message','') if stat else ''))
    elif tab=='runs':
        where='1' if read(db,'rehearsal72',False) else 'trial=0'
        total=db.execute('SELECT count(*) FROM runs90 WHERE '+where).fetchone()[0]
        for key,kind,at,due,title,ref,status,trial,end in db.execute(
                'SELECT * FROM runs90 WHERE '+where+' ORDER BY created DESC LIMIT ? OFFSET ?',(limit,(p-1)*limit)):
            j=db.execute('SELECT thread,state FROM jobs WHERE id=?',(ref,)).fetchone() if ref else None
            if j and read(db,'threads7',{}).get(j[0],{}).get('deleted'):j=None
            if j and j[1] in ('failed','interrupted'):
                task=json.loads(db.execute('SELECT content FROM jobs WHERE id=?',(ref,)).fetchone()[0])
                status=task.get('error') or '任务中断，请查看任务记录'
            rows.append(dict(id=key,kind=kind,at=at,due=due,title=title,ref=ref if j else '',
                         text=status,trial=bool(trial),end=end,job=j[1] if j else '',source=j[0] if j else ''))
    else:
        if tab not in ('open','done'):raise Problem('视图无效。')
        total=db.execute('SELECT count(*) FROM relay90 WHERE state=?',(tab,)).fetchone()[0]
        for key,kind,src,target,ref,at,st,raw,rev in db.execute(
            'SELECT * FROM relay90 WHERE state=? ORDER BY created DESC LIMIT ? OFFSET ?',(tab,limit,(p-1)*limit)):
            data=json.loads(raw)
            crm=read(db,'crm:'+data.get('who',''),{}) if kind=='mail' else {}
            rows.append(dict(crmRev=crm.get('rev',0),crmDue=crm.get('due',''),id=key,kind=kind,at=at,source=src,target=target,rev=rev,ref=ref,
                        **{k:data.get(k,'') for k in ('who','title','text','note','due')}))
    return dict(rows=rows,page=p,pages=max(1,(total+limit-1)//limit),total=total)

def timeline(db,key):
    row=db.execute('SELECT recipient,trial FROM dispatch4 WHERE id=?',(key,)).fetchone()
    if not row:row=db.execute("SELECT lower(recipient),0 FROM mail WHERE id=?",(key,)).fetchone()
    if not row or row[1]:raise Problem('仅正式邀约有记录。')
    addr=row[0]
    person=next((r for r in directory(db) if r['email']==addr),{})
    addrs=[addr]+person.get('alternates',[])
    items=[]
    for email in addrs:
        for k,t,raw,st,reply in db.execute("""SELECT id,created,content,state,reply FROM dispatch4
                WHERE trial=0 AND recipient=? ORDER BY created DESC LIMIT 40""",(email,)):
            m=json.loads(raw)
            items.append(dict(at=t,text=m['subject'],who=email,state=st,source=m.get('origin','main')))
            for when,content in db.execute("SELECT created,content FROM relay90 WHERE ref=? AND kind='mail'",(k,)):
                msg=json.loads(content)
                items.append(dict(at=when,who=email,state='replied',text=msg['text'] or '已匹配邮件头',note=msg.get('note','')))
        for sk,at,sub,st in db.execute("""SELECT id,created,subject,state FROM mail WHERE lower(recipient)=?
                    AND NOT EXISTS(SELECT 1 FROM dispatch4 d WHERE d.id=mail.id) ORDER BY created DESC LIMIT 40""",(email,)):
            items.append(dict(at=at,who=email,text=sub,state=st))
            for when,content in db.execute("SELECT created,content FROM relay90 WHERE ref=? AND kind='mail'",(sk,)):
                msg=json.loads(content)
                items.append(dict(at=when,who=email,state='replied',text=msg['text'] or '已匹配邮件头',note=msg.get('note','')))
    return dict(items=sorted(items,key=lambda x:-x['at'])[:80],addresses=addrs,
                memo=read(db,'memo90:'+addr,dict(note='',rev=0)),email=addr)

def note(d,required=False):
    s=d.get('note','')
    if not isinstance(s,str) or len(s)>800 or (required and not s.strip()):raise Problem('请填写 1 至 800 字的交接说明。')
    return s.strip()

def handle(app,d):
    c=app.campaign
    db=c.db
    op=d.get('op')
    with c.lock,db:
        if op=='page':return page(db,d)
        if op in ('watch','scan','stop'):return app.duty.control(d)
        if op=='park':return save_draft(c,d)
        if op=='handoff':
            src=valid_thread(c.store,d.get('source'))
            dst=valid_thread(c.store,d.get('target'))
            if src==dst:raise Problem('请选择另一个会话。')
            event(db,'note',src,dst,'',dict(title='会话交接',text=note(d,True)))
            return dict(ok=True)
        key=d['id']
        if op=='timeline':return timeline(db,key)
        if op=='erase':
            if d.get('confirm') is not True:raise Problem('请确认清除本条摘录。')
            record=db.execute("SELECT content FROM relay90 WHERE id=? AND rev=? AND kind IN ('mail','fs')",(key,d.get('rev'))).fetchone()
            if not record:raise Problem('未找到对应的摘录，请刷新。')
            data=json.loads(record[0])
            data.update(text='摘录已清除',title='已匹配回信' if data.get('who')!='飞书 · @我' else '群聊提及')
            db.execute('UPDATE relay90 SET content=?,rev=rev+1 WHERE id=?',(json.dumps(data,ensure_ascii=False),key))
            return dict(ok=True)
        if op=='memo':
            t=timeline(db,key)
            if t['memo']['rev']!=d.get('rev'):raise Problem('备注已被更新，请重新打开。')
            write(db,'memo90:'+t['email'],dict(note=note(d),rev=d['rev']+1))
            return dict(ok=True)
        row=db.execute("SELECT kind,source,target,ref,content,rev FROM relay90 WHERE id=? AND state='open'",(key,)).fetchone()
        if not row or d.get('rev')!=row[-1]:raise Problem('记录已处理或变更，请刷新。')
        kind,source,target,ref,raw,rev=row
        data=json.loads(raw)
        if op=='resume' and kind=='draft':
            if read(db,'rehearsal72',False):raise Problem('请先退出演练模式。')
            # A checkpoint never restores a send permission. Re-render and bind a fresh token.
            return c.preview(dict(data,origin=source),checkpoint=key,rev=rev)
        if op=='route' and kind!='draft':
            dst=valid_thread(c.store,d['target'])
            if dst==target:raise Problem('请选择其他会话。')
            db.execute('UPDATE relay90 SET target=?,rev=rev+1 WHERE id=?',(dst,key))
            return dict(ok=True)
        if op!='done':raise Problem('不支持该操作。')
        if kind=='draft':
            c.pending.clear()
            data=dict(title='已撤销草稿',text=data['title'])
        else:
            data['note']=note(d)
            if kind=='mail' and d.get('stage')=='block':
                if d.get('confirm') is not True:raise Problem('请确认不再联系。')
                addr=data['who']
                db.execute('INSERT OR IGNORE INTO suppression VALUES(?)',(addr,))
                db.execute("UPDATE dispatch4 SET state='cancelled' WHERE recipient=? AND state IN ('queued','paused')",(addr,))
                c.pending.clear()
                data['note']=('不再联系 '+data['note']).strip()
            elif kind=='mail' and d.get('stage'):
                stage=d['stage']
                if stage not in ('talk','hold','closed'):raise Problem('请选择跟进方式。')
                r=next((x for x in attach(db,directory(db),False) if x['email']==data['who']),None)
                if not r or r['conflict'] or r['state']=='blocked':raise Problem('请先到邮箱名单核对归属与联系状态。')
                if d.get('crmRev')!=r['rev']:raise Problem('跟进资料已变更，请刷新。')
                edit(db,r,dict(rev=r['rev'],chosen=stage,due=d.get('due',''),tag=r['tag'],note=r['note']))
                data['due']=d.get('due','') if stage!='closed' else ''
                data['note']=({'talk':'沟通中','hold':'暂缓','closed':'结案'}[stage]+' '+data['note']).strip()
                c.pending.clear()
        db.execute("UPDATE relay90 SET state='done',rev=rev+1,content=? WHERE id=?",(json.dumps(data,ensure_ascii=False),key))
        return dict(ok=True)
