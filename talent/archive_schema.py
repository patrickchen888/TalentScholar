"""The portable record schema is independent of the local SQLite file format."""
import json,time,re,math,secrets
from . import team
from .contracts import Problem
from .pipeline import read,write
from .vault import valid

VERSION=1
BUILD='1.0.0-rc.4'
TABLES={
    'settings4':'id content','jobs':'id thread created state content',
    'leads':'job ref content','notes':'job ref content','batches':'job content',
    'mail':'id created state digest recipient subject','single90':'id mid sender reply',
    'openings':'id archived updated content','contacts4':'job ref email updated content',
    'dispatch4':'id batch role recipient state created content mid trial reply',
    'suppression':'email','relay90':'id kind source target ref created state content rev',
    'runs90':'id kind created due title ref status trial finished'}
SLOTS=('deepseek','openai','grok','alex','smtp')

def check_schema(db):
    names={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    if names!=set(TABLES):raise Problem('存在未适配的业务表，停止存档以免漏存。')
    for name,cols in TABLES.items():
        if {r[1] for r in db.execute('PRAGMA table_info('+name+')')}!=set(cols.split()):
            raise Problem('存档字段与当前数据库不符，请更新程序。')

def identity(db):
    ref=read(db,'internId3',None)
    if not ref:
        ref=secrets.token_hex(16)
        write(db,'internId3',ref)
    if not isinstance(ref,str) or not re.fullmatch('[a-f0-9]{32}',ref):raise ValueError()
    return ref

def counts(db):
    return {name:db.execute('SELECT count(*) FROM '+name).fetchone()[0] for name in TABLES}

def records(db,email,credentials):
    check_schema(db)
    ref=identity(db)
    yield dict(format='TalentScholar.account',schema=VERSION,app=BUILD,created=int(time.time()),
               email=email,internId=ref,counts=counts(db),columns=TABLES)
    yield credentials
    for name,cols in TABLES.items():
        for row in db.execute('SELECT rowid,'+','.join(cols.split())+' FROM '+name+' ORDER BY rowid'):
            if name=='settings4' and row[1]==team.KEY and row[2]!='null':
                old=json.loads(row[2])
                archived={k:old[k] for k in ('since','events','tokens','calls','unknown','last') if k in old}
                row=(row[0],'teamHistory3:'+secrets.token_hex(12),json.dumps(archived))
            yield [name,*row]
    yield ['end']

def consume(rows,email,db=None):
    head=next(rows)
    if type(head)!=dict or head.get('format')!='TalentScholar.account':raise ValueError()
    if head.get('email')!=email:raise Problem('登录邮箱不匹配，请使用存档原账号邮箱。')
    version=head.get('schema')
    if type(version)!=int or version not in READERS:raise Problem('此存档版本尚不受支持，请升级到兼容版本。')
    return READERS[version](head,rows,db)

def read_v1(h,rows,db):
    if (h['columns']!=TABLES or not re.fullmatch('[0-9a-f]{32}',h['internId']) or
            type(h['created']) is not int or not 0<h['created']<10**11 or not isinstance(h['app'],str)):raise ValueError()
    keys=next(rows)
    if not isinstance(keys,dict) or set(keys)-set(SLOTS) or not all(valid(k) for k in keys.values()):raise ValueError()
    if db is not None:
        check_schema(db)
        for name in TABLES:db.execute('DELETE FROM '+name)
    stats=dict.fromkeys(TABLES,0)
    found=False
    nickname=''
    sql={name:'INSERT INTO '+name+'(rowid,'+','.join(cols.split())+') VALUES('+','.join(['?']*(len(cols.split())+1))+')' for name,cols in TABLES.items()}
    for row in rows:
        if row==['end']:break
        if not isinstance(row,list) or not row:raise ValueError()
        name=row[0]
        if name not in TABLES or len(row)!=len(TABLES[name].split())+2 or type(row[1])!=int:raise ValueError()
        if any(not (v is None or type(v) in (int,str) or type(v)==float and math.isfinite(v)) for v in row[2:]):raise ValueError()
        if name=='settings4':
            obj=json.loads(row[3])
            if row[2]=='internId3':
                if obj!=h['internId']:raise ValueError()
                found=True
            if row[2]=='advisor75':nickname=str(obj.get('intern',''))[:24]
            if row[2]==team.KEY and obj:
                # Preserve the prior counters locally without giving the archive a write path.
                obj={k:obj[k] for k in ('since','events','tokens','calls','unknown','last') if k in obj}
                row[2]='teamHistory3:'+secrets.token_hex(12)
                row[3]=json.dumps(obj)
        if db is not None:db.execute(sql[name],row[1:])
        stats[name]+=1
    else:raise ValueError()
    if not found or h['counts']!=stats:raise ValueError()
    return dict(created=h['created'],app=h['app'],internId=h['internId'],nickname=nickname,counts=stats,slots=sorted(keys)),keys

READERS={1:read_v1}
