"""Local recruiting workflow. Nothing here is callable by an LLM."""
import json
import re
import secrets
import smtplib
import threading
import time
from email.utils import make_msgid
from .contracts import Problem
from .directory import canonical,directory,export_directory
from .store import uid,encode
from .mail import validate
from . import relay90, replies, imports, pipeline, papers

def field(d,key,limit=200,required=False):
    v=d.get(key,'')
    if not isinstance(v,str) or len(v)>limit or '\0' in v or (required and not v.strip()):
        raise Problem('请补齐必填信息，并检查字段长度。')
    return ' '.join(v.split())

def compose(role,profile,c,cta='wechat'):
    topic=role['area']
    place=role['city']
    title='' if c.get('web') else c['title']
    org=role['publicOrg']
    venue=c['venue']
    overlap=[]
    corpus=title.lower()
    for tag in re.split('[,，、;；/\\n]',role['keywords']):
        tag=tag.strip()
        if 2<=len(tag)<=48 and tag.lower() in corpus and tag not in overlap:
            overlap.append(tag)
    focus='、'.join(overlap[:2])
    bridge=(f'文中涉及的 {focus}，也是团队正在关注的技术方向。' if focus else
            f'很想听听您对{topic}在实际系统中落地的看法。')
    hooks=[
        (r'kv[ -]?cache|key.value cach|pagedattention','长上下文请求并发时，您觉得最值得先解决的是缓存占用还是访存开销？'),
        (r'speculative decod','我很好奇，您会怎样评估不同负载下草稿模型带来的实际加速？'),
        (r'disaggregat|prefill|decoding','在真实流量里，您会怎样平衡首字延迟和后续生成速度？'),
        (r'quantiz|low.bit|int4|fp8','我很想了解，您如何看待低精度部署时效果保持和硬件收益之间的取舍？'),
        (r'parallelism|distributed training|all.reduce','我很好奇，在更大集群上您最关注哪一类通信瓶颈？'),
        (r'reinforcement learning|rlhf|rollout','在实际训练中，您认为采样效率和反馈质量哪一环更难提升？'),
        (r'retrieval|re.ranking','对于线上检索，您会如何权衡召回覆盖和时延？')]
    for pattern,question in hooks:
        if re.search(pattern,corpus):
            bridge=(bridge if focus else '')+question
            break
    intro=f"您好，{c['name']}！\n\n我是{profile['name']}，一名专注于{profile['specialty']}的猎头顾问。"
    attribution=f'我在 {venue} 上看到您署名的论文' if venue else '我看到您署名的论文'
    roleline=('我正在为'+org+'寻访' if org else '我目前在寻访')+role['publicTitle']+('（'+place+'）' if place else '')+'。'
    wechat=profile['wechat']
    if cta=='wechat' and wechat:
        contact='如果您愿意聊聊，可以加我的微信 '+wechat+'，备注「'+topic+'」即可。'
    elif cta=='call':
        contact='近期方便约十分钟电话，聊聊您关注的方向吗？'
    else:
        contact='如果想先看看具体方向，回信告诉我就好，我会发一页岗位介绍。'
    context=attribution+'《'+title+'》。'+bridge
    if not title:
        if not c['name']:
            intro=intro.replace('您好，！','您好！',1)
        detail=' · '.join(filter(None,(c['org'],c['position'])))
        context=(f'留意到您的背景（{detail}），' if detail else '')+f'想和您交流一下{topic}方向的机会。'
    body=(intro+'\n\n'+context+'\n\n'+roleline+role['pitch']+
          '\n\n'+contact+
          '如果暂时不考虑，也欢迎直接告诉我，我会尊重您的意愿。\n\n'+profile['name'])
    subject=(f"{focus or topic}方向交流邀请 · {role['publicTitle']}")[:175]
    validate(subject,body)
    return dict(to=c['email'],subject=subject,body=body,name=c['name'],title=title,
                evidence=c['url'],paper=c['paper'],excerpt=c['excerpt'],verified=c['verified'])

class Campaign:
    def __init__(self,store,outbox):
        self.store=store
        self.db=store.db
        self.lock=store.lock
        self.outbox=outbox
        self.pending={}
        self.imports={}
        self.stop=threading.Event()
        self.wake=threading.Event()
        self.worker=None
        self.deadline=float('inf')
        self.cooldown=0
        self.error=''
        self.syncing=False
        self.syncNote=''
        self.syncThread=None
        self.epoch=0
        self.watch=False
        self.next_check=0
        self.reader=None

    def profile(self):
        row=self.db.execute("SELECT content FROM settings4 WHERE id='profile'").fetchone()
        return json.loads(row[0]) if row else dict(name='',specialty='',wechat='')

    def role(self,key,active=True):
        row=self.db.execute('SELECT content,archived FROM openings WHERE id=?',(key,)).fetchone()
        if not row or (active and row[1]):
            raise Problem('请选择一个在招岗位。')
        return json.loads(row[0])

    def save_role(self,d):
        key=d.get('id','') or uid()
        demo=self.role(key).get('demo',False) if d.get('id') else d.get('demo') is True
        r=dict(id=key,demo=demo,label=field(d,'label',100,True),area=field(d,'area',90,True),
               publicTitle=field(d,'publicTitle',90,True),publicOrg=field(d,'publicOrg',80),
               pitch=field(d,'pitch',900,True),city=field(d,'city',80),keywords=field(d,'keywords',320),
               query=field(d,'query',1200,True),internal=field(d,'internal',8000),updated=time.time(),archived=False)
        self.db.execute('INSERT OR REPLACE INTO openings VALUES(?,?,?,?)',(key,0,r['updated'],encode(r)))
        self.pending.clear()
        return r

    def change_role(self,d):
        r=self.role(d['id'],False)
        archive=d.get('archive') is True
        r.update(archived=archive,updated=time.time())
        self.db.execute('UPDATE openings SET archived=?,updated=?,content=? WHERE id=?',
                        (int(archive),r['updated'],encode(r),r['id']))
        self.pending.clear()
        if archive:
            plans=pipeline.read(self.db,'plans7',{})
            for p in plans.values():
                if p['request'].get('opening')==r['id']:
                    p['active']=False
                    p['history']=([dict(at=time.time(),status='关联岗位已归档，计划已暂停')]+p['history'])[:12]
            pipeline.write(self.db,'plans7',plans)
            self.db.execute("UPDATE dispatch4 SET state='cancelled' WHERE role=? AND state IN ('queued','paused')",(r['id'],))
        return r

    def dispatch_page(self,d):
        # Page through identifiers before reading message bodies. Older single mail may have no body. Batch deliveries also have a mail row with the same id.
        size=d.get('size',25)
        page=d.get('page',1)
        if type(size)!=int or size not in (25,50,100) or type(page)!=int or page<1:
            raise Problem('分页参数无效。')
        filters={'all':'1','busy':"state IN ('queued','sending','paused')",
                 'reply':"reply!=''",'unknown':"state='unknown'",'simulated':"state='simulated'"}
        kind=d.get('filter','all')
        if not isinstance(kind,str) or kind not in filters:raise Problem('未知记录筛选。')
        with self.lock:
            show=pipeline.read(self.db,'rehearsal72',False)
            cond=filters[kind]
            # Only constant predicates reach SQL.
            first="SELECT id,created,rowid AS seq,0 AS single FROM dispatch4 WHERE "+cond
            if not show:first+=' AND trial=0'
            if kind=='reply':
                first+=" UNION ALL SELECT id,created,rowid AS seq,1 AS single FROM mail WHERE id IN (SELECT id FROM single90 WHERE reply!='')"
            elif kind!='simulated':
                first+=""" UNION ALL SELECT id,created,rowid AS seq,1 AS single FROM mail AS m WHERE
                    NOT EXISTS(SELECT 1 FROM dispatch4 AS d WHERE d.id=m.id) AND """+cond
            total=self.db.execute('SELECT count(*) FROM ('+first+')').fetchone()[0]
            pages=max(1,(total+size-1)//size)
            page=min(page,pages)
            keys=self.db.execute(first+' ORDER BY created DESC,single,seq DESC LIMIT ? OFFSET ?',
                                 (size,(page-1)*size)).fetchall()
            rows=[]
            for key,at,seq,single in keys:
                if single:
                    to,subject,status=self.db.execute('SELECT recipient,subject,state FROM mail WHERE rowid=?',(seq,)).fetchone()
                    match=self.db.execute('SELECT reply FROM single90 WHERE id=?',(key,)).fetchone()
                    stored=self.db.execute("SELECT 1 FROM settings4 WHERE id=?",('sent3:'+key,)).fetchone()
                    rows.append(dict(id=key,name='单封邮件',single=True,hasBody=bool(stored),to=to,state=status,subject=subject,at=at,trial=False,reply=match[0] if match else ''))
                else:
                    batch,role,to,status,raw,trial,reply=self.db.execute(
                        'SELECT batch,role,recipient,state,content,trial,reply FROM dispatch4 WHERE rowid=?',(seq,)).fetchone()
                    r=json.loads(raw)
                    rows.append(dict(id=key,batch=batch,role=role,to=to,state=status,at=at,trial=bool(trial),
                                     name=r.get('name',''),sender=r.get('sender',''),subject=r.get('subject',''),reply=reply))
            return dict(page=page,size=size,total=total,pages=pages,rows=rows)

    def state(self,visible=False):
        with self.lock:
            roles=[json.loads(r[0]) for r in self.db.execute('SELECT content FROM openings ORDER BY archived,updated DESC')]
            show=not visible or pipeline.read(self.db,'rehearsal72',False)
            if not show:roles=[r for r in roles if not r.get('demo')]
            where='' if show else ' WHERE trial=0'
            counts=dict(self.db.execute('SELECT state,count(*) FROM dispatch4'+where+' GROUP BY state'))
            for st,n in self.db.execute('SELECT state,count(*) FROM mail m WHERE NOT EXISTS(SELECT 1 FROM dispatch4 d WHERE d.id=m.id) GROUP BY state'):
                counts[st]=counts.get(st,0)+n
            replies=self.db.execute("SELECT count(*) FROM dispatch4 WHERE reply!=''"+('' if show else ' AND trial=0')).fetchone()[0]
            replies+=self.db.execute("SELECT count(*) FROM single90 WHERE reply!=''").fetchone()[0]
            sent={addr:st for addr,st in self.db.execute(
                "SELECT lower(trim(recipient)),state FROM mail WHERE state NOT IN ('rejected','cancelled') ORDER BY created")}
            for addr,st,reply in self.db.execute("SELECT recipient,state,reply FROM dispatch4 WHERE trial=0 AND state NOT IN ('cancelled','rejected')"):
                sent[addr]='replied' if reply else st
            for addr, in self.db.execute("SELECT email FROM suppression"):sent[addr]='blocked'
            identities={}
            for r in directory(self.db):
                identities[r['email']]=dict(person=r['person'],state=r['state'],conflict=r['conflict'],first=r['firstSeen'],held=r['stopPerson'])
                if r['state']!='new':sent[r['email']]=r['state']
            prefs=self.db.execute("SELECT content FROM settings4 WHERE id='ui'").fetchone()
            return dict(dueCount=pipeline.due_count(self.db),views=pipeline.read(self.db,'views6',[]),pdfMode=pipeline.read(self.db,'grobid6',False),today=pipeline.today(),
                        preferences=json.loads(prefs[0]) if prefs else {},profile=self.profile(),roles=roles,replies=replies,counts=counts,history=sent,identities=identities,queueError=self.error,
                        watch=self.watch,syncing=self.syncing,syncNote=self.syncNote,
                        blocked=[v[0] for v in self.db.execute('SELECT email FROM suppression')])

    def contacts(self,d):
        trial=d.get('trial') is True
        rows=directory(self.db,d.get('job',''),d.get('role',''),trial)
        pipeline.attach(self.db,rows,trial)
        q=field(d,'q',150).casefold()
        if q:
            rows=[r for r in rows if q in ' '.join(r[k] for k in ('name','org','position','email','channel','title','tag','note')).casefold()]
        if d.get('fresh'):
            rows=[r for r in rows if r['state']=='new']
        return pipeline.filter_rows(rows,d)

    def preview(self,d,checkpoint="",rev=0):
        trial=d.get('trial') is True
        role=self.role(d['role'])
        if role.get('demo') and not trial:
            raise Problem('演练岗位只能用于模拟发送。')
        profile=self.profile()
        if trial and not profile['name']:
            profile=dict(name='演练顾问',specialty='AI Infra',wechat='')
        if not profile['name'] or not profile['specialty']:
            raise Problem('请先在「个人名片」填写姓名和专注领域。')
        port=self.outbox.port
        sender='preview@example.invalid' if trial else (port.sender if port else '')
        tags=[v.strip().casefold() for v in re.split('[,，、;；/]',role['keywords']) if len(v.strip())>=2]
        rows={c['email']:c for c in directory(self.db,d.get('job',''),trial=trial,preferred=role['id'],keywords=tags)}
        selected=d['addresses']
        if not isinstance(selected,list) or not 1<=len(selected)<=40:
            raise Problem('请选择 1 至 40 个不同地址。')
        result=[]
        seen=set()
        signatures=set()
        edits=d.get('edits',{})
        complete={r['email']:r for r in directory(self.db,trial=trial)} if d.get('job') else rows
        origin=d.get('origin') or 'main'
        if not trial and d.get('job') and not d['job'].startswith('import-'):
            origin=self.store.get(d['job'])['thread']
        if not trial and origin!='main' and not checkpoint:relay90.valid_thread(self.store,origin)
        for raw in selected:
            to=canonical(raw)
            if to in seen:
                continue
            seen.add(to)
            c=rows.get(to)
            if not c or c['state']!='new' or c['conflict']:
                raise Problem('选中地址有冲突、已在队列或已联系。请刷新后重选。')
            if not trial:relay90.check_conflicts(self.db,[to]+complete[to]['alternates'],checkpoint)
            keys=complete[to]['signatures']
            if signatures.intersection(keys):
                raise Problem('同一署名有多个邮箱，请为本次邀约只选一个。')
            signatures.update(keys)
            if not trial and (to.endswith('.invalid') or to.endswith('.test')):
                raise Problem('演示地址不能用于真实发送。')
            msg=compose(role,profile,c,d.get('cta','wechat'))
            if to in edits:
                subject,body=edits[to]['subject'],edits[to]['body']
                validate(subject,body)
                msg.update(subject=subject,body=body)
            msg.update(sender=sender,origin=origin,cta90=d.get('cta','wechat'),checkpoint=checkpoint,checkpointRev=rev)
            result.append(msg)
        token=secrets.token_urlsafe(32)
        self.pending={token:(time.monotonic()+600,role['id'],trial,port,result)}
        return dict(roleId=role["id"],token=token,messages=result,trial=trial,sender=sender,role=role['label'],cta=d.get('cta','wechat'))

    def commit(self,d):
        until,role,trial,port,messages=self.pending.pop(d['token'],(0,None,False,None,None))
        if not messages or time.monotonic()>until:
            raise Problem('预览已失效，请重新预览。')
        if d.get('consent')!=('simulate' if trial else 'send-reviewed') or d.get('checked')!=[m['to'] for m in messages]:
            raise Problem('请逐封确认地址归属及邮件正文。')
        if not trial and (port is None or self.outbox.port is not port):
            raise Problem('请配置发件邮箱后重新预览。')
        self.role(role)
        rows={r['email']:r for r in directory(self.db,trial=trial)}
        batch=uid()
        stamp=time.time()
        people=set()
        for msg in messages:
            r=rows.get(msg['to'])
            if not r or r['conflict'] or r['state']!='new':
                raise Problem('选中地址的状态发生变化，未加入本批次。请重新核对。')
            if not trial:relay90.check_conflicts(self.db,[msg['to']]+r['alternates'],msg['checkpoint'])
            if r['person'] in people:raise Problem('人选关联已更新，请重新核对。')
            people.add(r['person'])
            mid=make_msgid(domain=msg['sender'].split('@')[-1])
            self.db.execute("INSERT INTO dispatch4 VALUES(?,?,?,?,?,?,?,?,?,'')",
                            (uid(),batch,role,msg['to'],'queued',stamp,encode(msg),mid,int(trial)))
        if not trial:relay90.consume(self.db,messages)
        if self.worker is None or not self.worker.is_alive():
            self.worker=threading.Thread(target=self.run,daemon=True,name='talentscholar-outbox')
            self.worker.start()
        self.wake.set()
        return dict(batch=batch,count=len(messages))

    def run(self):
        while not self.stop.is_set():
            self.wake.wait(.6)
            self.wake.clear()
            if self.stop.is_set():
                break
            try:
                with self.lock:
                    if self.watch and time.monotonic()>=self.next_check and time.monotonic()<self.deadline:
                        self.check_replies()
                self.send_next()
            except Exception:
                with self.lock,self.db:
                    self.db.execute("UPDATE dispatch4 SET state='unknown' WHERE state='sending'")
                    self.db.execute("UPDATE dispatch4 SET state='paused' WHERE state='queued'")
                    self.error='队列已暂停，请核对发件箱。'

    def send_next(self):
        with self.lock,self.db:
            if time.monotonic()>self.deadline:
                if self.watch or self.pending or self.db.execute("SELECT 1 FROM dispatch4 WHERE state='queued'").fetchone():self.reset()
                return
            row=self.db.execute("""SELECT id,recipient,content,mid,trial FROM dispatch4
              WHERE state='queued' AND (trial=1 OR ?=1) ORDER BY created,rowid LIMIT 1""",
              (int(time.monotonic()>=self.cooldown),)).fetchone()
            if not row:return
            key,to,raw,mid,trial=row
            watch=self.reader.current.get('mail') if self.reader else None
            if not trial and watch and (watch['running'] or watch['next']<=time.time() or watch['failures']):
                return
            data=json.loads(raw)
            port=self.outbox.port
            person=next((r for r in directory(self.db,trial=bool(trial)) if r['email']==to),None)
            if (not person or person['stopPerson'] or person['conflict'] or not trial and (not port or port.sender!=data['sender']) or
                self.db.execute('SELECT 1 FROM suppression WHERE email=?',(to,)).fetchone()):
                self.db.execute("UPDATE dispatch4 SET state='cancelled' WHERE id=?",(key,))
                return
            self.db.execute("UPDATE dispatch4 SET state='sending' WHERE id=?",(key,))
            if not trial:
                self.db.execute("INSERT INTO mail(id,created,digest,recipient,subject,state) VALUES(?,?,?,?,?,?)",
                    (key,time.time(),'outreach:'+key,to,data['subject'],'sending'))
                self.cooldown=time.monotonic()+12
        status='simulated'
        if not trial:
            try:
                port.deliver(to,data['subject'],data['body'],mid=mid)
                status='accepted'
            except (smtplib.SMTPAuthenticationError,smtplib.SMTPRecipientsRefused,
                    smtplib.SMTPSenderRefused,smtplib.SMTPDataError):
                status='rejected'
            except Exception:
                status='unknown'
        with self.lock,self.db:
            self.db.execute('UPDATE dispatch4 SET state=? WHERE id=?',(status,key))
            if not trial:
                self.db.execute('UPDATE mail SET state=? WHERE id=?',(status,key))
            if status in ('unknown','rejected'):
                self.db.execute("UPDATE dispatch4 SET state='paused' WHERE state='queued' AND trial=0")
                self.error='邮件服务拒绝或结果未知。已暂停其余邮件，请核对发件箱和账号。'

    def check_replies(self):
        if self.syncing:return
        port=self.outbox.port
        if not port:raise Problem('请在发件设置中先配置邮箱及授权码。')
        self.next_check=time.monotonic()+300
        sent={}
        for key,mid,to,raw in self.db.execute("SELECT id,mid,recipient,content FROM dispatch4 WHERE trial=0 AND state IN ('accepted','unknown') AND reply=''"):
            if json.loads(raw)['sender'].lower()==port.sender.lower():
                sent[mid]=(key,to)
        if not sent:
            self.syncNote='此发件账号暂无待核对的新版本队列记录。'
            return
        self.syncing=True
        epoch=self.epoch
        self.syncNote='正在只读检查最近的邮件头…'
        def run():
            try:
                result=replies.check(port,sent)
                with self.lock,self.db:
                    if self.epoch==epoch:
                        for key in result:
                            self.db.execute("UPDATE dispatch4 SET reply=? WHERE id=?",(str(int(time.time())),key))
                        self.syncNote=time.strftime('%H:%M')+' · 匹配到 '+str(len(result))+' 条新回复，请打开邮箱查看原文。'
            except Exception:
                with self.lock:
                    if self.epoch==epoch:
                        self.syncNote='检查失败，请确认账号开启了 IMAP 并允许使用该授权码。已关闭自动检查。'
                        self.watch=False
            finally:
                with self.lock:self.syncing=False
        self.syncThread=threading.Thread(target=run,daemon=True,name='talentscholar-headers')
        self.syncThread.start()

    def reset(self):
        with self.lock,self.db:
            self.pending.clear()
            self.imports.clear()
            self.epoch+=1
            if self.reader:self.reader.current.pop('mail',None)
            self.watch=False
            self.syncNote=''
            self.db.execute("UPDATE dispatch4 SET state='cancelled' WHERE state IN ('queued','paused')")

    def import_list(self,action,d,prepared=None):
        if action in ('import-preview','paper-preview'):
            self.imports.clear()
            role=field(d,'role')
            if role and self.role(role).get('demo'):
                raise Problem('请选择正式岗位。')
            parsed=prepared if prepared else imports.parse(d)
            rows,report=imports.plan(self.db,parsed,role)
            token=secrets.token_urlsafe(32)
            if rows:
                self.imports[token]=(time.monotonic()+600,parsed,role,rows)
            return dict(**report,token=token if rows else '',sample=rows if prepared else rows[:10])
        item=self.imports.pop(d.get('token',''),None)
        if not item or time.monotonic()>item[0]:
            raise Problem('导入预览已失效，请重新选择文件。')
        _,parsed,role,rows=item
        if role:self.role(role)
        if rows!=imports.plan(self.db,parsed,role)[0]:
            raise Problem('名单已更新，请重新导入并核对。')
        if rows and rows[0].get('title'):
            allowed=d.get('addresses')
            if not isinstance(allowed,list) or not allowed or not all(isinstance(v,str) for v in allowed):
                raise Problem('请勾选已核实的论文署名。')
            chosen=set(allowed)
            if not chosen.issubset({r['email'] for r in rows}):raise Problem('预览与收件地址不符。')
            rows=[row for row in rows if row['email'] in chosen]
        job='import-'+uid()
        imports.save(self.db,rows,job,role)
        self.pending.clear()
        return dict(count=len(rows),job=job,role=role)

    def call(self,action,d):
        if action=='dispatch-page':return self.dispatch_page(d)
        if action=='paper-preview':
            epoch=self.epoch
            prepared=papers.extract(d)
            with self.lock,self.db:
                if self.epoch!=epoch:raise Problem('会话失效，请重新预览。')
                return self.import_list('paper-preview',d,prepared)
        if action=='paper-check':return dict(ok=papers.service())
        with self.lock,self.db:
            if action=='paper-mode':
                enabled=d.get('enabled') is True
                # Explicit opt-in enables the bundled PDF reader even without Docker.
                if enabled:
                    try:papers.service()
                    except Problem:pass
                pipeline.write(self.db,'grobid6',enabled)
                return dict(enabled=enabled)
            if action=='crm-view':return pipeline.views(self.db,d)
            if action in ('crm-edit','crm-history'):
                addr=canonical(d.get('email',''))
                row=next((r for r in self.contacts({}) if r['email']==addr),None)
                if not row:raise Problem('当前工作区没有该地址。')
                if action=='crm-history':return dict(events=pipeline.history(self.db,row))
                return pipeline.edit(self.db,row,d)
            if action in ('import-preview','import-commit'):return self.import_list(action,d)
            if action=='imports':
                batches=[]
                for key,stamp,count,raw in self.db.execute(
                    "SELECT job,max(updated),count(*),content FROM contacts4 WHERE job LIKE 'import-%' GROUP BY job ORDER BY max(updated) DESC LIMIT 30"):
                    row=json.loads(raw)
                    batches.append(dict(job=key,role=row['role'],stamp=stamp,count=count))
                return dict(batches=batches)
            if action=='preferences':
                if d.get('theme') not in ('dark','light','system') or type(d.get('ctrl')) is not bool:
                    raise Problem('显示设置无效。')
                values=dict(theme=d['theme'],ctrl=d['ctrl'])
                for k,lo,hi in [('left',192,420),('right',260,780)]:
                    if type(d.get(k)) is not int or not (d[k]==0 or lo<=d[k]<=hi):
                        raise Problem('侧栏宽度超出范围。')
                    values[k]=d[k]
                self.db.execute("INSERT OR REPLACE INTO settings4 VALUES('ui',?)",(encode(values),))
                return values
            if action=='inbox':
                self.check_replies()
            elif action=='watch':
                self.watch=d.get('enabled') is True
                if self.watch:
                    if not self.outbox.port:
                        self.watch=False
                        raise Problem('请先配置邮箱。')
                    self.check_replies()
                    if self.worker is None or not self.worker.is_alive():
                        self.worker=threading.Thread(target=self.run,daemon=True,name='talentscholar-outbox')
                        self.worker.start()
            elif action=='profile':
                v=dict(name=field(d,'name',60,True),specialty=field(d,'specialty',150,True),wechat=field(d,'wechat',90))
                self.db.execute("INSERT OR REPLACE INTO settings4 VALUES('profile',?)",(encode(v),))
                self.pending.clear()
            elif action=='opening':return self.save_role(d)
            elif action=='archive':return self.change_role(d)
            elif action=='directory':return dict(rows=self.contacts(d))
            elif action=='directory-export':return export_directory(self.contacts(d),d['format'])
            elif action=='prepare':return self.preview(d)
            elif action=='approve':return self.commit(d)
            elif action=='message':
                row=self.db.execute('SELECT content FROM dispatch4 WHERE id=?',(d['id'],)).fetchone()
                if not row:row=self.db.execute('SELECT content FROM settings4 WHERE id=?',('sent3:'+d['id'],)).fetchone()
                if not row:raise Problem('记录不存在。')
                return json.loads(row[0])
            elif action=='block':
                addr=canonical(d['email'])
                if d.get('enabled') is True:
                    self.db.execute('INSERT OR IGNORE INTO suppression VALUES(?)',(addr,))
                    self.db.execute("UPDATE dispatch4 SET state='cancelled' WHERE recipient=? AND state IN ('queued','paused')",(addr,))
                else:self.db.execute('DELETE FROM suppression WHERE email=?',(addr,))
            elif action=='control':
                op=d['op']
                if op not in ('pause','resume','cancel'):
                    raise Problem('未知的队列操作。')
                target={'pause':'paused','resume':'queued','cancel':'cancelled'}[op]
                src={'pause':"('queued')",'resume':"('paused')",'cancel':"('queued','paused')"}[op]
                key=d.get('id','')
                self.db.execute(f"UPDATE dispatch4 SET state=? WHERE state IN {src} AND (?='' OR id=?)",(target,key,key))
                if op=='resume':
                    self.error=''
                    self.wake.set()
            elif action=='clear-demo':
                if self.db.execute("SELECT 1 FROM dispatch4 WHERE trial=1 AND state IN ('queued','sending','paused')").fetchone():
                    raise Problem('请先完成或取消正在进行的演练。')
                pipeline.write(self.db,'trialFrom72',self.db.execute('SELECT coalesce(max(rowid),0) FROM dispatch4').fetchone()[0])
            else:raise Problem('不支持的工作台操作。')
            return dict(ok=True)

    def close(self):
        self.stop.set()
        self.wake.set()
        self.reset()
        if self.worker:self.worker.join()
        if self.syncThread:self.syncThread.join()
