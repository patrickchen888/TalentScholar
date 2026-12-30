"""Single account reader. Huey carries opaque wake-up IDs only, never Python pickles or send jobs."""
import time, json, threading, re, datetime as dt
from huey.storage import SqliteStorage
from .contracts import Problem
import imaplib
from . import inbound90, relay90
from .pipeline import read,write
from .plans import TZ

def interval(now):
    hour=dt.datetime.fromtimestamp(now,TZ).hour
    return 180 if 9<=hour<19 else 3600

class Duty:
    def __init__(self,app,path):
        self.app=app
        self.c=app.campaign
        self.db=self.c.db
        self.path=str(path)+'.reader90' if str(path)!=':memory:' else ':memory:'
        self.queue=None
        self.worker=None
        self.stop=threading.Event()
        self.wake=threading.Event()
        self.reset()

    def reset(self):
        self.current={}
        self.last=''
        self.version=relay90.new_id()
        if self.queue:
            self.queue.flush_queue()
            self.queue.flush_schedule()
        self.wake.set()

    def status(self):
        tasks={k:dict(next=v['next'],watch=v['watch'],body=v['body'],chat=v['chat'],
                       running=v['running']) for k,v in self.current.items()}
        counts=dict(self.db.execute("SELECT target,count(*) FROM relay90 WHERE state='open' GROUP BY target"))
        return dict(tasks=tasks,counts=counts,total=sum(counts.values()),last=self.last,version=self.version)

    def control(self,d):
        channel=d.get('channel')
        if channel not in ('mail','fs'):raise Problem('请选择通道。')
        if d['op']=='stop':
            self.current.pop(channel,None)
            self.last='已停止本次检查'
            self.wake.set()
            return dict(ok=True)
        if d.get('confirm') is not True or read(self.db,'rehearsal72',False):
            raise Problem('请在正式模式下确认只读检查。')
        if channel in self.current:raise Problem('该通道正在检查或值守，请先停止。')
        port=self.c.outbox.port
        fs=self.app.fs
        chat=''
        if channel=='mail':
            if not port:raise Problem('请先连接邮箱。')
            if self.c.syncing:raise Problem('请等待上次邮件检查完成。')
            self.c.watch=False
        else:
            if not fs.status()['name'] or not fs.im:
                raise Problem('请到插件重新授权飞书群消息读取。')
            chat=d.get('chat','')
            if not re.fullmatch('oc_[A-Za-z0-9_-]{5,100}',chat):raise Problem('请填写指定飞书群的 chat_id。')
        if not self.queue:
            self.queue=SqliteStorage('ts-reader',filename=self.path,strict_fifo=True)
            # Prior process authorizations are never replayed.
            self.queue.flush_schedule()
            self.queue.flush_queue()
        task=dict(id=relay90.new_id(),channel=channel,watch=d['op']=='watch',
                  chat=chat,body=channel=='mail' and d.get('body') is True,
                  epoch=self.c.epoch,auth=fs.auth if chat else None,
                  next=time.time(),running=False,failures=0)
        self.queue.enqueue(task['id'].encode())
        self.current[channel]=task
        self.last='已排队'
        if not self.worker or not self.worker.is_alive():
            self.worker=threading.Thread(target=self.loop,daemon=True,name='ts-reader')
            self.worker.start()
        self.wake.set()
        return dict(ok=True)

    def live(self,t):
        return (self.current.get(t['channel']) is t and not self.stop.is_set()
            and (t['chat'] or self.c.epoch==t['epoch']) and time.monotonic()<self.c.deadline and
            (not t['chat'] or (self.app.fs.auth is t['auth'] and time.time()<self.app.fs.expiry)))

    def loop(self):
        while not self.stop.is_set():
            self.wake.wait(2 if self.current else 30)
            self.wake.clear()
            try:
                with self.c.lock:
                    for k,t in list(self.current.items()):
                        if not self.live(t):
                            self.current.pop(k,None)
                            self.last='连接已失效，已停止检查'
                    if not self.current:continue
                    for item in self.queue.read_schedule(dt.datetime.now(TZ)):self.queue.enqueue(item)
                    raw=self.queue.dequeue()
                    task=next((v for v in self.current.values() if raw==v['id'].encode()),None)
                if task:self.execute(task)
            except Exception:
                with self.c.lock:
                    self.current.clear()
                    self.last='本地检查队列已暂停，请核对运行记录。'

    def execute(self,t):
        mail=t['channel']=='mail'
        with self.c.lock,self.db:
            if not self.live(t):return
            t['running']=True
            port=self.c.outbox.port
            if mail:
                sent={mid:(k,to) for k,mid,to,raw in self.db.execute("""SELECT id,mid,recipient,content
                     FROM dispatch4 WHERE trial=0 AND state IN ('accepted','unknown')""")
                      if json.loads(raw)['sender'].lower()==port.sender.lower()}
                for mid,k,to in self.db.execute("""SELECT s.mid,m.id,m.recipient FROM single90 s JOIN mail m ON m.id=s.id
                      WHERE s.sender=? AND m.state IN ('accepted','unknown')""",(port.sender.lower(),)):
                    sent[mid]=(k,to)
                key=inbound90.fingerprint('imap',port.service,port.sender.lower(),t['body'])
            else:
                owner=self.app.fs.user['open_id']
                key=inbound90.fingerprint('im',owner,t['chat'])
            cursor=read(self.db,'cursor90:'+key,{})
            rid=relay90.log(self.db,t['channel'],('匹配回信与摘录' if t['body'] else '匹配邮件头') if mail else '飞书群提及',
                            '检查中',t['next'])
        ok=False
        retry=True
        try:
            live=lambda:self.live(t)
            if mail:rows,new,more=inbound90.mailbox(port,sent,cursor,t['body'],live)
            else:rows,new,more=inbound90.mentions(t['auth'][2],owner,t['chat'],cursor,live)
            with self.c.lock,self.db:
                if live():
                    n=relay90.inbound(self.db,rows)
                    write(self.db,'cursor90:'+key,new)
                    message='新增 '+str(n)+' 条'+(' · 还有未检查的消息' if more else '')
                    if mail and not sent:message='当前邮箱暂无可匹配的已发邀约'
                    ok=True
        except Exception as exc:
            ok=False
            retry=not isinstance(exc,(imaplib.IMAP4.error,Problem))
            message='检查失败，请核对'+('邮箱 IMAP 授权与网络' if mail else '飞书授权、群 ID 和网络')
        with self.c.lock,self.db:
            if not self.live(t):
                relay90.finish(self.db,rid,'已停止 · 迟到结果未写入')
                return
            t['running']=False
            t['failures']=0 if ok else t['failures']+1
            if retry and t['watch'] and t['failures']<3:
                delay=(15 if more else interval(time.time())) if ok else 60*t['failures']
                if not ok:message+=' · '+str(delay)+' 秒后重查'
                t['next']=time.time()+delay
                self.queue.add_to_schedule(t['id'].encode(),dt.datetime.fromtimestamp(t['next'],TZ))
            else:
                if not ok and mail:
                    changed=self.db.execute("UPDATE dispatch4 SET state='paused' WHERE trial=0 AND state='queued'")
                    if changed.rowcount:self.c.error='回信检查失败，请先核对收件箱再继续队列。'
                if t['failures']>=3:message+=' · 连续失败，值守已停'
                elif t['watch'] and not retry:message+=' · 已停止，请重新授权或检查配置'
                self.current.pop(t['channel'],None)
            relay90.finish(self.db,rid,message)
            self.last=('邮箱' if mail else '飞书')+' · '+message
            self.version=relay90.new_id()
            self.wake.set()

    def close(self):
        self.stop.set()
        self.wake.set()
        if self.worker:self.worker.join()
        if self.queue:self.queue.close()
