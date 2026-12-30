import os
import base64
import json
from pathlib import Path
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .contracts import MODELS, Problem
from .pipeline import read
from .engine import Engine, probe
from .mail import SMTPPort, Outbox, message, validate, address
from .store import Store
from .campaign import Campaign
from .enrich import Enrichment
from .vault import valid
from .accounts import Accounts, SignInRequired
from .results import project, export, FIELDS

WEB=Path(__file__).resolve().parent.parent/'web'
FILES={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/theme.css':('theme.css','text/css')}

FILES['/comfort.js']=('comfort.js','text/javascript')
FILES['/comfort.css']=('comfort.css','text/css')
for name in ('coach92.js','coach92.css','relay90.js','relay90.css','composer81.js','composer81.css','field.js','field.css','input80.js','advisor.js','pro.js','pro.css','tabulator.js','workbench.js','workbench.css'):
    FILES['/'+name]=(name,'text/css' if name.endswith('css') else 'text/javascript')
FILES['/desk.js']=('desk.js','text/javascript')
FILES['/desk.css']=('desk.css','text/css')
FILES['/manifest.webmanifest']=('manifest.webmanifest','application/manifest+json')
for n in ('192','512'):
    FILES['/icon'+n+'.png']=('icon'+n+'.png','image/png')

from .workspace7 import Workspace

class App(Workspace):
    def __init__(self,path):
        self.key=''
        self.vault=None
        self.remembered=False
        self.db=Store(path)
        self.engine=Engine(self.db)
        self.outbox=Outbox(self.db)
        self.campaign=Campaign(self.db,self.outbox)
        self.enrich=Enrichment(self.db)
        self.engine.enrich=self.enrich
        from .duty90 import Duty
        self.duty=Duty(self,path)
        self.campaign.reader=self.duty
        self.init7()

    def unlock(self,vault):
        self.vault=vault
        self.key=vault.load()
        self.unlock7(vault)
        self.remembered=bool(self.key or self.extra.get('grok') or self.extra.get('openai'))

    def clear(self):
        with self.db.lock:self.reset7()
        self.enrich.stop()
        self.vault=None
        self.remembered=False
        self.key=''
        self.campaign.reset()
        self.outbox.configure(None)

    def report(self,j):
        if j['state'] in ('queued','running'):
            j['papers']=j['people']=[]
            return j
        j['batch'],leads=self.db.research(j['id'])
        return project(j,self.db.notes(j['id']),leads)

    def call(self,action,d):
        if action in ('confirm','v7-test-mail','desk-approve') and not (
                action=='desk-approve' and d.get('consent')=='simulate' or
                action=='v7-test-mail' and d.get('read') is True):
            with self.db.lock:
                if read(self.db.db,'rehearsal72',False):raise Problem('演练模式下无法提交真实邮件。请先关闭演练模式。')
        if action=='coach92':
            from .coach92 import handle
            return handle(self,d)
        if action=='relay90':
            from .relay90 import handle
            return handle(self,d)
        if action in ('desk-watch','desk-inbox') and 'mail' in self.duty.current:
            raise Problem('联络助理已在检查邮箱，请勿重复开启。')
        if action=='extract81':
            from .read81 import extract
            return extract(d)
        if action=='transcribe81':
            from .voice81 import transcribe
            return transcribe(d)
        if action=='material81':
            from .material81 import submit
            return submit(self,d)
        if action.startswith('v7-'):return self.tools7(action[3:],d)
        if action.startswith('desk-'):
            return self.campaign.call(action[5:],d)
        if action=='find-emails':
            orig=self.db.get(d['id'])
            key=self.keys(dict(orig,contactLimit=1)) if 'tool' in orig or self.extra else self.key
            return self.enrich.start(d['id'],key,d.get('limit',8),d.get('refs'),deep=d.get('deep') is True)
        if action=='stop-emails':
            self.enrich.stop(d['id'])
            return {'ok':True}
        if action in ('annotate','export'):
            j=self.report(self.db.get(d['id']))
            if not j['papers']:
                raise Problem('当前任务暂无稳定结果。')
            if action=='export':
                return export(j,d)
            if not any(r['ref']==d['ref'] for r in j['people']):
                raise Problem('无此署名。')
            data={k:d['record'].get(k,'') for k in FIELDS}
            if any(not isinstance(v,str) or len(v)>800 for v in data.values()):
                raise Problem('字段不得超过 800 字。')
            if data['email']:
                address(data['email'])
            self.db.annotate(j['id'],d['ref'],data)
            return {'ok':True}
        if action=='recent-mail':return dict(rows=self.db.mails())
        if action=='state':
            p=self.outbox.port
            return dict(v7=self.state7(visible=True),desk=self.campaign.state(visible=True),configured=bool(self.key or self.extra.get('grok') or self.extra.get('openai')),remembered=self.remembered,
                        canRemember=self.vault is not None,vaultError=self.vault.error if self.vault else '',
                        saved=bool(self.vault and self.vault.path.exists()),sender=p.sender if p else '',jobs=self.jobs7(d.get('focus','')),
                        models={k:b.model for k,b in MODELS.items()})
        if action=='key':
            k=d.get('key','')
            if not valid(k):
                raise Problem('请检查 API Key 格式。')
            remember=d.get('remember',self.vault is not None)
            if remember:
                if not self.vault:
                    raise Problem('当前系统不支持加密保存，请仅在本次会话使用。')
                self.vault.save(k)
            self.enrich.stop()
            self.remembered=bool(remember)
            self.key=k
        elif action=='forget':
            self.enrich.stop()
            if self.vault:
                self.vault.forget()
            self.remembered=False
            self.key=''
        elif action=='probe-new':
            if not valid(d.get('key')):
                raise Problem('请检查 API Key 格式。')
            return probe(d['key'],d.get('slots'),store=self.db)
        elif action=='probe':
            return probe(self.key,d.get('slots'),store=self.db)
        elif action=='submit':
            if d.get('opening'):
                with self.db.lock:
                    role=self.campaign.role(d['opening'])
                    if role.get('demo') and not d.get('offline'):
                        raise Problem('演练岗位仅支持离线运行。')
            if self.hidden(d):raise Problem('会话已删除。')
            key=self.keys(d) if not d.get('offline') and ('tool' in d or self.extra or d.get('source') in ('alex','web','all') or d.get('strategy')=='boolean' or str(d.get('exec')).startswith(('grok','gpt-'))) else self.key
            return self.engine.submit(d,key)
        elif action=='cancel':
            self.engine.cancel(d['id'])
        elif action=='mail-config':
            port=SMTPPort(d['service'],d['sender'],d['password'])
            self.campaign.reset()
            self.outbox.configure(port)
        elif action=='mail-clear':
            self.close_google()
            if 'smtp' in self.slots7:self.slots7['smtp'].forget()
            self.check7={};self.testmid=None
            self.campaign.reset()
            self.outbox.configure(None)
        elif action=='eml':
            validate(d['subject'],d['body'])
            # Draft only. An empty sender is removed before export.
            m=message('draft@example.invalid',address(d['to']),d['subject'],d['body'])
            del m['From']
            m['X-Unsent']='1'
            return {'content':base64.b64encode(m.as_bytes()).decode()}
        elif action=='review':
            return self.outbox.review(d['to'],d['subject'],d['body'])
        elif action=='confirm':
            if d.get('consent')!='send-one':
                raise Problem('请逐封确认发送。')
            return self.outbox.confirm(d['token'])
        else:
            raise Problem('操作不存在。')
        return {'ok':True}

    def hidden(self,j):
        with self.db.lock:
            return read(self.db.db,'threads7',{}).get(str(j.get('thread','')).removeprefix('side_'),{}).get('deleted',False)

    def close(self):
        self.planner.stop.set()
        self.clear()
        if self.planner.worker:self.planner.worker.join(timeout=2)
        self.engine.pool.shutdown(wait=True,cancel_futures=True)
        self.duty.close()
        self.campaign.close()
        self.enrich.close()
        self.db.close()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def respond(self,status,data,mime='application/json'):
        if isinstance(data,dict):
            data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime if mime=='image/png' else mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',
            "default-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-src https://arxiv.org/pdf/; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass

    def do_GET(self):
        if self.headers.get('Host')!=self.server.host or self.path not in FILES:
            return self.respond(404,{})
        file,mime=FILES[self.path]
        raw=(WEB/file).read_bytes().replace(b'__TS_CSRF__',self.server.token.encode())
        self.respond(200,raw,mime)

    def do_POST(self):
        if (self.headers.get('Host')!=self.server.host or self.headers.get('Origin')!='http://'+self.server.host
            or self.headers.get('Content-Type')!='application/json'
            or self.headers.get('X-TS-Session')!=self.server.token or not self.path.startswith('/api/')):
            return self.respond(403,{'error':'请求来源或会话不匹配。请刷新当前本地页面。'})
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<={'/api/transcribe81':5200000,'/api/material81':28500000,'/api/extract81':16800000,'/api/desk-import-preview':7100000,'/api/desk-paper-preview':16800000,'/api/v7-pdf-text':16800000}.get(self.path,1000000):
                raise Problem('请求长度无效。')
            d=json.loads(self.rfile.read(size))
            if not isinstance(d,dict):
                raise Problem('请求格式无效。')
            data=self.server.app.dispatch(self.path[5:],d,self.headers.get('X-TS-Auth',''))
        except SignInRequired:
            return self.respond(401,{'error':'请重新登录。'})
        except Problem as e:
            return self.respond(400,{'error':str(e)})
        except (ValueError,TypeError,KeyError,AttributeError):
            return self.respond(400,{'error':'参数错误。'})
        except Exception:
            return self.respond(500,{'error':'本地服务异常。涉及邮件时请先检查发件箱。'})
        self.respond(200,data)

class Server(ThreadingHTTPServer):
    # POSIX TIME_WAIT must not block an immediate restart. Never allow Windows port sharing.
    allow_reuse_address=os.name=="posix"
    daemon_threads=False
    def __init__(self,dbpath,port):
        super().__init__(('127.0.0.1',port),Handler)
        self.host='127.0.0.1:'+str(self.server_port)
        self.token=secrets.token_urlsafe(32)
        self.app=Accounts(dbpath,App)

    def get_request(self):
        sock,addr=super().get_request()
        sock.settimeout(12)
        return sock,addr

    def handle_error(self,*args):
        pass
