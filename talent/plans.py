"""Account-local search-only scheduler using persisted occurrence claims, Beijing time."""
import time,datetime as dt,re,threading
from .pipeline import read,write
from . import relay90
from .contracts import Problem
from .engine import checked
from .store import uid
TZ=dt.timezone(dt.timedelta(hours=8))

def next_run(p,now):
    base=dt.datetime.fromtimestamp(now,TZ)
    try:
        clock=dt.datetime.strptime(p['clock'],'%H:%M').time()
        kind=p['kind']
        if kind=='once':
            val=dt.datetime.combine(dt.date.fromisoformat(p['day']),clock,TZ).timestamp()
            return val if val>now else 0
        for n in range(9):
            d=base.date()+dt.timedelta(days=n)
            if kind=='daily' or kind=='weekday' and d.weekday()<5 or kind=='week' and d.weekday()==int(p['dow']):
                val=dt.datetime.combine(d,clock,TZ).timestamp()
                if val>now:return val
    except (ValueError,KeyError,OverflowError,TypeError):pass
    raise Problem('请检查计划日期、时间和周期。')

def catalog(store,include_demo=True):
    return catalog_db(store.db,include_demo)

def catalog_db(db,include_demo=True):
    meta=read(db,'threads7',{})
    threads={}
    visible='' if include_demo else " WHERE coalesce(json_extract(content,'$.offline'),0)=0"
    for ident,raw in db.execute('SELECT thread,content FROM jobs'+visible+' GROUP BY thread HAVING max(created) ORDER BY max(created) DESC'):
        if not ident.startswith('side_') and ident!='main':
            t=meta.get(ident,{})
            if not t.get('deleted'):
                import json
                last=json.loads(raw)
                threads[ident]=dict(title=t.get('title') or last['text'][:22],updated=last.get('created'),archived=t.get('archived',False))
    return threads

class Plans:
    def __init__(self,app):
        self.app=app
        self.store=app.db
        self.db=app.db.db
        self.stop=threading.Event()
        self.worker=None
        self.enabled=False

    def start(self):
        self.enabled=True
        if not self.worker:
            self.worker=threading.Thread(target=self.loop,daemon=True,name='ts-search-clock')
            self.worker.start()

    def loop(self):
        while not self.stop.wait(12):
            try:self.tick(time.time())
            except Exception:continue

    def tick(self,now):
        with self.store.lock:
            if not self.enabled or time.monotonic()>=self.app.campaign.deadline:return
            plans=read(self.db,'plans7',{})
            for p in plans.values():
                if not p['active']:continue
                if p['request']['offline'] and not read(self.db,'rehearsal72',False):
                    p['active']=False
                    with self.db:write(self.db,'plans7',plans)
                    continue
                last=next((h['id'] for h in p['history'] if h.get('id')),None)
                if last and last!=p.get('checked'):
                    job=self.store.get(last)
                    batch=self.store.research(last)[0]
                    text=(job.get('error') or '')+' '+(batch.get('message') or '')
                    if re.search(r'HTTP (?:401|402|403)|密钥无效|余额不足|无权限',text):
                        p.update(active=False,checked=last)
                        with self.db:write(self.db,'plans7',plans)
                        continue
                    if job['state'] in ('done','failed','cancelled') and (batch.get('state') in ('done','error','paused','stopped') or job['state']!='done'):
                        p['checked']=last
                        with self.db:write(self.db,'plans7',plans)
                if p['next'] and p['next']<=now:self.run(p,plans,now)

    def run(self,p,plans,now,manual=False):
        due=now if manual else p['next']
        if not manual:
            # Claim before submission. Multiple missed occurrences coalesce into one run.
            p['next']=next_run(p,now)
            p['active']=bool(p['next'])
        catchup=not manual and now-due>=60
        record=dict(at=now,due=due,catchup=catchup,status='已领取 · 中断后不重复提交')
        p['history']=([record]+p['history'])[:12]
        with self.db:
            write(self.db,'plans7',plans)
            rid=relay90.log(self.db,'manual' if manual else 'catchup' if catchup else 'plan',p['title'],'已领取',due,trial=p['request']['offline'])
        if catchup and p.get('missed')=='skip':
            record['status']='按设置跳过错过的时段'
            with self.db:
                write(self.db,'plans7',plans)
                relay90.finish(self.db,rid,record['status'])
            return
        try:
            j=p['request']
            if j['opening']:self.app.campaign.role(j['opening'])
            if j['thread']!='main' and catalog(self.store).get(j['thread'],{}).get('archived',True):
                raise Problem('会话已归档或删除')
            if any(h.get('id') and (self.store.get(h['id'])['state'] in ('running','queued') or
                   self.store.research(h['id'])[0].get('state')=='running') for h in p['history'][1:]):
                raise Problem('前次任务仍在运行')
            resp=self.app.call('submit',dict(j,scheduled=True))
            record.update(id=resp['id'],status='已提交')
        except Problem as e:
            record['status']=str(e)
            if str(e)!='前次任务仍在运行':p['active']=False
        except Exception:
            p['active']=False
            record['status']='提交异常，已暂停，请核对历史后再运行'
        with self.db:
            write(self.db,'plans7',plans)
            relay90.finish(self.db,rid,record['status'],record.get('id',''))

    def manage(self,d):
        op=d['op']; k=d.get('id') or uid()
        if not isinstance(k,str) or not re.fullmatch('[a-zA-Z0-9_-]{1,64}',k):raise Problem('计划编号无效。')
        now=time.time()
        plans=read(self.db,'plans7',{})
        if op!='save' and k not in plans:raise Problem('计划已移除')
        if op=='save':
            if d.get('confirm') is not True:raise Problem('请确认任务权限和预算。')
            req=checked(dict(d['request'],mode='search',offline=d['request'].get('offline') is True,incremental=True))
            if not req['offline']:self.app.keys(req)
            if req['opening'] and self.app.campaign.role(req['opening']).get('demo') and not req['offline']:raise Problem('演练岗位不能用于线上。')
            if req['thread']!='main' and catalog(self.store).get(req['thread'],{}).get('archived',True):raise Problem('请选择有效会话。')
            p={x:d.get(x,'') for x in ('kind','clock','day','dow')}
            p['missed']='skip' if d.get('missed')=='skip' else 'once'
            p['checked']=next((h['id'] for h in plans.get(k,{}).get('history',[]) if h.get('id')),None)
            p.update(id=k,title=str(d.get('title') or req['text']).strip()[:48],request=req,active=True,history=plans.get(k,{}).get('history',[]))
            p['next']=next_run(p,now)
            if not p['next']:raise Problem('请设置未来的日期与时间。')
            plans[k]=p
            if len(plans)>30:raise Problem('最多保存 30 个计划。')
        elif op=='delete':del plans[k]
        elif op=='run':self.run(plans[k],plans,now,True)
        elif op=='toggle':
            p=plans[k];p['active']=not p['active']
            if p['active']:
                p['next']=next_run(p,now)
                if not p['next']:raise Problem('请编辑已过期的时间。')
        else:raise Problem('未知计划操作。')
        with self.db:write(self.db,'plans7',plans)
        return {'ok':True}

    def session(self,d):
        t=d['thread']; op=d['op']
        if t!='main' and t not in catalog(self.store):raise Problem('找不到会话。')
        meta=read(self.db,'threads7',{})
        m=meta.setdefault(t,{})
        if op in ('pin','feedback'):
            j=self.store.get(d['job'])
            if j['thread']!=t:raise Problem('该消息不在当前会话。')
            key=j['id']+('-q' if d.get('user') else '-a')
            a=m.setdefault(op,{})
            if key in a:del a[key]
            else:a[key]=str(d.get('value','1'))[:600]
        elif t=='main':raise Problem('主会话受保护。')
        elif op=='rename':
            title=d['title'].strip()
            if not 1<=len(title)<=48:raise Problem('标题应为 1–48 个字。')
            m['title']=title
        elif op=='restore':m['archived']=False
        elif op in ('archive','delete'):
            m['archived']=True;m['deleted']=op=='delete'
            plans=read(self.db,'plans7',{})
            for p in plans.values():
                if p['request']['thread']==t:
                    p['active']=False
                    p['history']=([dict(at=time.time(),status='目标会话已归档或删除，计划已暂停')]+p['history'])[:12]
            write(self.db,'plans7',plans)
        else:raise Problem('未知会话操作。')
        write(self.db,'threads7',meta)
        return {'ok':True}

    def state(self,include_demo=True):
        with self.store.lock:
            plans=read(self.db,'plans7',{})
            if not include_demo:plans={k:p for k,p in plans.items() if not p['request']['offline']}
            for p in plans.values():
                for h in p['history']:
                    if 'id' in h:
                        j=self.store.get(h['id'])
                        batch=self.store.research(h['id'])[0]
                        h['status']=batch.get('message') or j.get('error') or j['state']
            return dict(plans=list(plans.values()),threads=catalog(self.store,include_demo),marks=read(self.db,'threads7',{}))
