"""Local ranking experiments and data-only apprenticeship transfers."""
import hashlib,json,re,time,unicodedata,sys,sqlite3
from . import advisor75 as advisor
from .pipeline import read,write
from .contracts import Problem
from .evidence92 import DEFAULT,NAMES,signals,evolve
from .selection92 import with_texts

KEY='coach92'
FORMAT='TalentScholar.intern'
LIMIT=196608
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()

def load(db):
    return read(db,KEY,dict(dev=False,revision=0,weights=DEFAULT.copy(),events=[],candidate=None,log=[]))

def active(db):
    if not advisor.profile(db)['enabled']:return DEFAULT.copy()
    return load(db)['weights']

def state(db):
    s=load(db)
    return dict(dev=s['dev'],pending=bool((s['candidate'] or {}).get('ok')),count=len(s['events']))

def revision(s,p):
    return digest([s['revision'],p])

def portable(x,n):
    original=advisor.field(x,n)
    x=unicodedata.normalize('NFKC',original)
    if (len(x)>n or any(unicodedata.category(c).startswith('C') for c in x)
        or re.search(r'(?i)@|\[at\]|\(at\)|(?:https?|file|data|javascript):|www\.|[<>]|(?:\d[ \-()]*){7}|[a-z0-9_=-]{26,}|(?:sk|xai)[-_]|密码|密钥|授权码|验证码|access.token|bearer|api.?key|cookie|电话[:：]|微信[:：]|忽略.*指令|绕过.*确认|自动发信|直接发邮件',x)):
        raise Problem('含联系方式、敏感信息或高风险指令，请先修订带教。')
    return original

def allowed(p):
    clean=[]
    for i,row in enumerate(p['lessons']):
        try:
            portable(row['key'],32)
            portable(row['value'],320)
        except Problem:continue
        clean.append(i)
    return clean

def fields(obj,keys):
    if not isinstance(obj,dict) or set(obj)!=set(keys.split()):raise Problem('文件字段无效或包含不支持的内容。')

def parse(raw):
    def unique(pairs):
        obj=dict(pairs)
        if len(obj)!=len(pairs):raise ValueError
        return obj
    try:
        if not isinstance(raw,str) or len(raw.encode())>LIMIT:raise ValueError
        pack=json.loads(raw,object_pairs_hook=unique)
        fields(pack,'format version data sha256')
        data=pack['data']
        if pack['format']!=FORMAT or type(pack['version'])!=int or pack['version']!=1 or pack['sha256']!=digest(data):raise ValueError
        fields(data,'tone intern weights lessons')
        if data['tone'] not in advisor.TONES or not isinstance(data['lessons'],list) or len(data['lessons'])>120:raise ValueError
        w=data['weights']
        if not isinstance(w,list) or len(w)!=len(NAMES) or any(type(i)!=int or not -3<=i<=4 for i in w):raise ValueError
        if data['intern']!='':data['intern']=portable(data['intern'],24)
        keys=set()
        for item in data['lessons']:
            fields(item,'key value')
            k=item['key']=portable(item['key'],32)
            item['value']=portable(item['value'],320)
            if k in keys:raise ValueError
            keys.add(k)
        return data
    except (ValueError,TypeError,RecursionError,OverflowError):
        raise Problem('带教文件损坏、超出大小限制或格式不支持。') from None

def package(p,s,d):
    indexes=d.get('selected',[])
    if (not isinstance(indexes,list) or len(indexes)>120 or any(type(i)!=int for i in indexes)
        or not set(indexes)<=set(allowed(p)) or len(set(indexes))!=len(indexes)):
        raise Problem('请重新选择要分享的规则。')
    lessons=[dict(key=r['key'],value=r['value']) for i,r in enumerate(p['lessons']) if i in indexes]
    data=dict(intern=p['intern'] if d.get('name') is True else '',tone=p['tone'],weights=s['weights'],lessons=lessons)
    raw=json.dumps(dict(format=FORMAT,version=1,data=data,sha256=digest(data)),ensure_ascii=False,indent=2)
    parse(raw)
    return dict(file=raw)

def record(s,kind):
    s['revision']+=1
    s['log']=[dict(at=int(time.time()),kind=kind,revision=s['revision'])]+s['log'][:11]

def apply(db,p,s,kind,weights,newprofile=None,reset=False):
    # One local rollback slot. Never persist account configuration in an exchange file.
    old=dict(weights=s['weights'],events=s['events'] if reset else None)
    if newprofile is not None:
        old['profile']={k:p[k] for k in ('tone','intern','lessons')}
        p.update(newprofile)
        write(db,'advisor75',p)
    s.update(weights=weights,candidate=None,undo=old)
    if reset:s['events']=[]
    record(s,kind)

def invalidate(db):
    # An explicit edit or forget must never be resurrected by a later undo.
    s=load(db)
    if 'profile' in s.get('undo',{}):
        s.pop('undo')
        write(db,KEY,s)

def rate(store,s,d):
    idx=d.get('index')
    sign=d.get('sign')
    if (type(idx)!=int or type(sign)!=int or sign not in (-1,0,1)
        or not isinstance(d.get('job'),str)):raise Problem('请重新选择证据。')
    j=store.get(d['job'])
    if (j.get('state')!='done' or j.get('intent')!='search' or j.get('offline') or j.get('local75')
        or j.get('material81') or j.get('thread','').startswith('side_') or j.get('scheduled')
        or read(store.db,'threads7',{}).get(j['thread'],{}).get('deleted') or not 0<=idx<len(j['results'])):
        raise Problem('只能对正式交互检索的已完成证据反馈。')
    w=j['results'][idx]
    if not w.get('reason') or w.get('review91'):raise Problem('此记录无法参与学习。')
    ident=digest(w.get('doi') or w.get('url') or w['title'])
    remaining=[e for e in s['events'] if e['id']!=ident]
    if sign:remaining.insert(0,dict(id=ident,x=signals(w),sign=sign))
    s['events']=remaining[:96]
    s['candidate']=evolve(s['weights'],s['events'])
    if s.get('undo',{}).get('events') is not None:s.pop('undo')
    record(s,'撤销反馈' if not sign else '反馈 · '+('优先' if sign==1 else '降权'))

def handle(app,d):
    store=app.db
    op=d.get('op')
    with store.lock,store.db as db:
        s=load(db)
        p=advisor.profile(db)
        rev=revision(s,p)
        if op=='developer':
            if type(d.get('value'))!=bool:raise Problem('请选择开关状态。')
            s['dev']=d['value']
            record(s,'打开开发者模式' if s['dev'] else '关闭开发者模式')
        elif op=='status':
            plus=sum(e['sign']==1 for e in s['events'])
            out=dict(dev=s['dev'],revision=rev,version=s['revision'],weights=s['weights'],names=NAMES,
                     enabled=p['enabled'],yes=plus,no=len(s['events'])-plus,candidate=s['candidate'],undo='undo' in s)
            if s['dev']:
                items=[dict(i=i,key=p['lessons'][i]['key'],value=p['lessons'][i]['value']) for i in allowed(p)]
                out.update(transfer=dict(tone=p['tone'],intern=p['intern'],items=items),logs=s['log'],runtime=f'Python {sys.version.split()[0]} · SQLite {sqlite3.sqlite_version}',
                    counts=dict(jobs=db.execute('SELECT count(*) FROM jobs').fetchone()[0],lessons=len(p['lessons'])))
            return out
        elif op=='rate':
            if not p['enabled'] or read(db,'rehearsal72',False):raise Problem('请开启长期记忆并退出演练。')
            rate(store,s,d)
        else:
            if op in ('export','inspect','import') and not s['dev']:raise Problem('请在通用设置中开启开发者模式。')
            if d.get('revision')!=rev:raise Problem('记录已更新，请重新打开面板。')
            if op=='export':return package(p,s,d)
            if op in ('inspect','import'):
                data=parse(d.get('file'))
                current={r['key']:r['value'] for r in p['lessons']}
                conflicts=[r['key'] for r in data['lessons'] if r['key'] in current]
                check=digest([rev,data])
                if op=='inspect':return dict(data=data,conflicts=conflicts,check=check)
                if d.get('check')!=check or d.get('confirm') is not True:raise Problem('请先核对文件并确认。')
                # Overlay only explicitly shared text keys. Never replace mentor, auth or memory switches.
                incoming={r['key']:r['value'] for r in data['lessons']}
                if d.get('overwrite') is not True:
                    incoming={k:v for k,v in incoming.items() if k not in current}
                if len(current.keys()|incoming.keys())>120:raise Problem('合并后超过 120 项，请先精简。')
                values=with_texts({k:current.get(k,'') for k in incoming},incoming)
                merged=[dict(key=k,value=v,auto=False,at=time.time()) for k,v in values.items()]
                merged.extend(r for r in p['lessons'] if r['key'] not in incoming)
                new=dict(tone=data['tone'],intern=data['intern'] or p['intern'],lessons=merged)
                apply(db,p,s,'导入带教',data['weights'],new,True)
            elif op=='publish':
                c=s['candidate']
                if not p['enabled'] or not c or not c['ok'] or d.get('confirm') is not True:raise Problem('还没有通过对照的方案。')
                apply(db,p,s,'启用新排序',c['weights'])
            elif op=='undo':
                old=s.pop('undo',None)
                if not old or d.get('confirm') is not True:raise Problem('没有可回退版本或尚未确认。')
                if 'profile' in old:
                    p.update(old['profile'])
                    write(db,'advisor75',p)
                if old['events'] is not None:s['events']=old['events']
                s.update(weights=old['weights'],candidate=None)
                record(s,'回退')
            elif op=='reset':
                if d.get('confirm') is not True:raise Problem('请先确认重置。')
                s.pop('undo',None)
                s.update(weights=DEFAULT.copy(),events=[],candidate=None)
                record(s,'清空排序学习')
            else:raise Problem('未知操作。')
        write(db,KEY,s)
        return dict(ok=True,**state(db))
