from .vault import VAULT_SUFFIX
from .voice81 import ready as voice_ready
import base64,json,re,copy,time
from . import network7,connect7,advisor75
from .pipeline import read,write
from .plans import Plans
from .mail import SMTPPort
from .vault import valid
from .contracts import Problem,EFFORTS
from .engine import probe
from .pdf_text import read as pdf_text
from .directory import directory

class Workspace:
    def init7(self):
        self.planner=Plans(self)
        self.reset7()

    def close_google(self):
        if getattr(self,'google_flow',None):self.google_flow.close()
        self.google_flow=None

    def reset7(self):
        self.close_google()
        self.duty.reset()
        self.planner.enabled=False
        self.extra={}
        self.slots7={}
        self.check7={}
        self.testmid=None
        self.fs=connect7.Feishu()

    def unlock7(self,vault):
        for name in ('grok','openai','alex','smtp'):
            slot=copy.copy(vault)
            slot.path=vault.path.with_suffix('.'+name+VAULT_SUFFIX)
            slot.entropy=vault.entropy+b'/'+name.encode()
            if vault.legacy is not None:slot.legacy=vault.legacy+b'/'+name.encode()
            self.slots7[name]=slot
            if not slot.path.exists():continue
            val=slot.load()
            if not val:continue
            if name=='smtp':
                try:self.outbox.configure(SMTPPort(**json.loads(base64.b64decode(val))))
                except (Problem,ValueError,TypeError):slot.error='请重新连接邮箱。'
            else:self.extra[name]=val

    def jobs7(self,focus):
        with self.db.lock:
            demo=read(self.db.db,'rehearsal72',False)
            raw=self.db.recent(include_demo=demo)
            if focus and isinstance(focus,str) and len(focus)<64:
                raw+=self.db.recent(focus,200,demo)+self.db.recent('side_'+focus,30,demo)
            deleted=read(self.db.db,'threads7',{})
            jobs={j['id']:j for j in raw if not deleted.get(j['thread'].removeprefix('side_'),{}).get('deleted')}
            result=[]
            for j in sorted(jobs.values(),key=lambda x:x['created'],reverse=True):
                for r in j.get('results',[]):
                    r.pop('public80',None)
                    r.pop('seed',None)
                    r.pop('printed',None)
                result.append(self.report(j))
            return result

    def keys(self,j,overrides=None):
        cfg=read(self.db.db,'models7',{})
        keys=dict(self.extra,deepseek=self.key,host=cfg.get('host','xai'))
        if overrides:keys.update(overrides)
        return network7.context(keys,j)

    def state7(self,visible=False):
        with self.db.lock:
            rehearsal=read(self.db.db,'rehearsal72',False)
            from .coach92 import state as learning
            return dict(coach92=learning(self.db.db),relay90=self.duty.status(),**self.planner.state(not visible or rehearsal),voice81=voice_ready(),advisor=advisor75.profile(self.db.db),rehearsal=rehearsal,cfg=read(self.db.db,'models7',{}),efforts=EFFORTS,
                linked=dict(openai=bool(self.extra.get('openai')),deepseek=bool(self.key),grok=bool(self.extra.get('grok')),alex=bool(self.extra.get('alex'))),
                encrypted=[n for n,s in self.slots7.items() if s.path.exists()],
                mailKind=getattr(self.outbox.port,'service',''),mailTest=bool(self.testmid),mailCheck=self.check7,feishu=self.fs.status(),
                scholar=read(self.db.db,'scholar7',[]),vaultWarnings=[s.error for s in self.slots7.values() if s.error])

    def tools7(self,action,d):
        db=self.db.db
        if action=='clip':
            from .field80 import clip
            return clip(self,d)
        if action=='advisor':return advisor75.manage(self,d)
        if action=='reset-demo':
            from .rehearsal import clear
            return clear(self,d)
        if action=='demo':
            enabled=d.get('enabled')
            if type(enabled)!=bool:raise Problem('请选择有效模式。')
            with self.db.lock,db:
                write(db,'rehearsal72',enabled)
                if enabled:self.duty.reset()
                if not enabled:
                    plans=read(db,'plans7',{})
                    for plan in plans.values():
                        if plan['request']['offline']:plan['active']=False
                    write(db,'plans7',plans)
                self.campaign.pending.clear()
            return dict(ok=True)
        if action=='plans':
            with self.db.lock:return self.planner.manage(d)
        if action=='feishu':
            if d.get('op') in ('clear','link'):
                with self.db.lock:self.duty.current.pop('fs',None)
            return self.fs.call(d,self.db)
        if action=='pdf-text':
            raw=base64.b64decode(d['file'],validate=True)
            return dict(text=pdf_text(raw))
        if action=='mail-network':
            return connect7.probe_gmail()
        if action=='google-start':
            from .gmail443 import Flow
            self.close_google()
            self.google_flow=Flow(d)
            return dict(url=self.google_flow.url())
        if action=='google-finish':
            if self.google_flow and d.get('sender','').strip().lower()!=self.google_flow.sender:raise Problem('邮箱已更改，请重新授权。')
            if not self.google_flow:raise Problem('请先点击 Google 授权。')
            port=self.google_flow.finish()
            self.close_google()
            if self.vault:self.slots7['smtp'].forget()
            self.campaign.reset()
            self.outbox.configure(port)
            self.testmid=None
            self.check7=dict(at=time.time(),smtp=True,imap=True,api=True)
            return dict(ok=True)
        if action=='test-mail':
            port=self.outbox.port
            if d.get('read') is True:
                if not self.testmid:raise Problem('请先发送测试信。')
                return dict(found=connect7.self_test(port,self.testmid))
            if d.get('confirm') is not True or not port or port.sender!=d.get('sender'):raise Problem('请再次确认发件人。')
            self.testmid=connect7.self_test(port)
            return dict(ok=True)
        if action=='link-mail':
            stage='读取输入'
            try:
                port=SMTPPort(d['service'],d['sender'],d['password']) if d.get('password') else self.outbox.port
                if not port:raise Problem('请填写邮箱和应用授权码。')
                stage='检测'
                status=connect7.check(port)
                if port.service=='gmail' and not status['smtp']:
                    raise Problem('rc.4 发件'+(' '+str(status['smtp_port']) if 'smtp_port' in status else '')+'：'+status['smtp_reason']+'。收件 993：'+status['imap_reason']+'。')
                if not status['smtp']:raise Problem('发信登录失败。请核对邮箱、授权码和网络。收件检测'+('成功' if status['imap'] else '也失败')+'。')
                if d.get('password'):
                    stage='保存授权'
                    if d.get('remember'):
                        if not self.vault:raise Problem('当前系统不支持加密保存。')
                        self.slots7['smtp'].save(base64.b64encode(json.dumps(dict(service=port.service,sender=port.sender,password=port.password)).encode()).decode())
                    elif self.vault:self.slots7['smtp'].forget()
                    stage='更新配置'
                    self.close_google()
                    self.campaign.reset()
                    self.outbox.configure(port)
                    self.testmid=None
                self.check7=status
                return status
            except Problem:raise
            except Exception as exc:
                raise Problem('邮箱'+stage+'异常 '+connect7.diagnostic(exc)) from None
        if action in ('models','probe7'):
            cfg=network7.options(d)
            cfg['host']='grok' if d.get('host')=='grok' else 'xai'
            values={k:d[k] for k in ('deepseek','grok','openai','alex') if d.get(k)}
            if not all(valid(v) for v in values.values()):raise Problem('请检查密钥格式。')
            if cfg['host']!=read(db,'models7',{}).get('host','xai') and self.extra.get('grok') and not values.get('grok'):
                raise Problem('更换 Grok 域名时请重新输入 Key。')
            if action=='probe7':
                k=self.keys(cfg,dict(values,host=cfg['host']))
                return probe(k,[cfg['chat'],cfg['exec']],store=self.db)
            if d.get('remember') and not self.vault:raise Problem('当前系统不支持凭据加密。')
            self.enrich.stop()
            for k,v in values.items():
                if self.vault:
                    slot=self.vault if k=='deepseek' else self.slots7[k]
                    if d.get('remember'):slot.save(v)
                    else:slot.forget()
                if k=='deepseek':self.key=v
                else:self.extra[k]=v
            self.remembered=bool(self.key or self.extra.get('grok') or self.extra.get('openai'))
            with self.db.lock,db:write(db,'models7',cfg)
            return dict(ok=True)
        if action=='forget7':
            k=d['name']
            if k not in ('deepseek','grok','openai','alex'):raise Problem('不支持的供应商。')
            if k=='deepseek':self.call('forget',{})
            else:
                self.enrich.stop()
                if k in self.slots7:self.slots7[k].forget()
                self.extra.pop(k,None)
            self.remembered=bool(self.key or self.extra.get('grok') or self.extra.get('openai'))
            return dict(ok=True)
        with self.db.lock,db:
            if action=='thread':return self.planner.session(d)
            if action=='scholar':
                rows=read(db,'scholar7',[])
                if d.get('op')=='clear':rows=[]
                else:
                    if not re.fullmatch(r'https://scholar\.google\.(?:com|com\.hk|co\.uk)/(?:citations|scholar)\?[^\s<>]{1,800}',d['url']):
                        raise Problem('请使用 Google Scholar 的公开作者或论文链接。')
                    row={k:str(d[k]).strip()[:900] for k in ('title','url','org','notes','cites','h')}
                    if not row['title']:raise Problem('请填写作者或论文标题。')
                    rows=[dict(row,at=time.time())]+[x for x in rows if x['url']!=row['url']][:99]
                write(db,'scholar7',rows)
            elif action=='person':
                records={r['email']:r for r in directory(db)}
                a=d['email']; b=d.get('other','')
                if a not in records or b and (a==b or b not in records):raise Problem('请选择库中另一个地址。')
                if b and (records[a]['conflict'] or records[b]['conflict']):raise Problem('请先处理归属冲突。')
                write(db,'person7:'+a,b)
                self.campaign.pending.clear()
            else:raise Problem('操作不存在。')
            return dict(ok=True)
