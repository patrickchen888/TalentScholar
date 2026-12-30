"""Private follow-up records. Delivery status stays entirely in the outbox."""
import datetime
import json
import time
from .contracts import Problem

STAGES={'new':'待核对','ready':'拟邀约','sent':'已触达','talk':'沟通中','wechat':'微信已加','call':'已约电话','referred':'已推荐','hold':'暂缓','closed':'已结案'}
def today():
    return datetime.date.today().isoformat()

def read(db,key,fallback):
    row=db.execute('SELECT content FROM settings4 WHERE id=?',(key,)).fetchone()
    return json.loads(row[0]) if row else fallback

def write(db,key,item):
    db.execute('INSERT OR REPLACE INTO settings4 VALUES(?,?)',(key,json.dumps(item,ensure_ascii=False)))

def attach(db,rows,trial):
    plans={} if trial else {k[4:]:json.loads(v) for k,v in db.execute("SELECT id,content FROM settings4 WHERE id GLOB 'crm:*'")}
    for r in rows:
        v=plans.get(r['email'],{})
        auto={'replied':'talk','accepted':'sent','simulated':'sent'}.get(r['state'],'new')
        chosen=v.get('chosen','auto')
        stage=auto if chosen=='auto' else chosen
        if stage in ('new','ready','sent') and auto=='talk':stage='talk'
        if stage in ('new','ready') and auto=='sent':stage='sent'
        if r['state']=='blocked':stage='closed'
        r.update(stage=stage,stageLabel=STAGES[stage],chosen=chosen,due=v.get('due',''),tag=v.get('tag',''),
                 note=v.get('note',''),rev=v.get('rev',0))
    return rows

def due(r):
    return bool(r['due'] and r['due']<=today() and r['stage']!='closed' and r['state']!='blocked')

def due_count(db):
    keys=db.execute("SELECT id,content FROM settings4 WHERE id GLOB 'crm:*'")
    active={k[4:] for k,v in keys if (info:=json.loads(v)).get('due') and info['due']<=today() and info['chosen']!='closed'}
    if not active:return 0
    return len(active.intersection(r[0] for r in db.execute('SELECT DISTINCT email FROM contacts4 EXCEPT SELECT email FROM suppression')))

def filter_rows(rows,d):
    st=d.get('stage','')
    view=d.get('view','')
    if st:rows=[r for r in rows if r['stage']==st]
    if view=='due':rows=sorted((r for r in rows if due(r)),key=lambda r:r['due'])
    if view=='reply':rows=[r for r in rows if r['state']=='replied']
    if view=='attention':rows=[r for r in rows if r['conflict'] or r['state'] in ('unknown','rejected')]
    if view=='papers':rows=[r for r in rows if r.get('hasPaperSource')]
    return rows

def string(d,k,n):
    text=d.get(k,'')
    if not isinstance(text,str) or len(text)>n or '\0' in text:
        raise Problem('请检查字段长度和内容。')
    return text.strip()

def edit(db,row,d):
    if d.get('rev')!=row['rev']:
        raise Problem('跟进信息已更新，请刷新后再修改。')
    chosen=string(d,'chosen',15)
    date=string(d,'due',10)
    if chosen!='auto' and chosen not in STAGES:
        raise Problem('跟进阶段无效。')
    if date:
        try:
            assert_date=datetime.date.fromisoformat(date)
            if assert_date.isoformat()!=date:raise ValueError
        except ValueError:
            raise Problem('请使用年-月-日格式。') from None
    key='crm:'+row['email']
    old=read(db,key,{})
    patch=dict(chosen=chosen,due=date,tag=string(d,'tag',60),note=string(d,'note',1200))
    if row['state']=='blocked' and date:
        raise Problem('不再联系的地址不能添加跟进提醒。')
    if chosen=='closed':patch['due']=''
    changes=[]
    for k,label in [('chosen','阶段'),('due','提醒'),('tag','标签'),('note','备注')]:
        if patch[k]==old.get(k,'auto' if k=='chosen' else ''):continue
        val=patch[k]
        if k=='chosen':val=STAGES.get(val,'自动')
        changes.append(label+' · '+(val or '已清空'))
    if changes:
        event=dict(at=time.time(),text='\n'.join(changes))
        patch.update(rev=row['rev']+1,events=[event]+old.get('events',[])[:49])
        write(db,key,patch)
    return dict(ok=True)

def history(db,row):
    addr=row['email']
    events=read(db,'crm:'+addr,{}).get('events',[])
    for at,kind,raw,reply in db.execute("SELECT created,state,content,reply FROM dispatch4 WHERE trial=0 AND recipient=? ORDER BY created DESC LIMIT 40",(addr,)):
        msg=json.loads(raw)
        events.append(dict(at=at,state=kind,text='邀约 · '+msg['subject']))
        if reply and str(reply).isdigit():
            events.append(dict(at=int(reply),state='replied',text='检测到关联回复 · '+msg['subject']))
    for at,kind,title in db.execute("SELECT created,state,subject FROM mail WHERE lower(trim(recipient))=? ORDER BY created DESC LIMIT 40",(addr,)):
        events.append(dict(at=at,state=kind,text='邮件 · '+title))
    return sorted(events,key=lambda e:-e['at'])

def views(db,d):
    name=string(d,'name',32)
    if not name:raise Problem('请输入视图名称。')
    saved=read(db,'views6',[])
    other=[v for v in saved if v['name']!=name]
    if d.get('delete') is not True:
        if len(other)>=12:raise Problem('最多保存 12 个视图，请先删除不用的视图。')
        stage=string(d,'stage',15)
        view=string(d,'view',15)
        if stage and stage not in STAGES or view not in ('','due','reply','papers','attention'):
            raise Problem('筛选条件无效。')
        other.insert(0,dict(name=name,q=string(d,'q',150),stage=stage,view=view,fresh=d.get('fresh') is True,
                            layout='board' if d.get('layout')=='board' else 'grid'))
    write(db,'views6',other)
    return dict(views=other)

