"""Account-local, evidence-backed address index. Never infer a name from an address."""
import json
from .mail import address
from .contracts import Problem
from .discovery import norm
from .results import csv_bytes,xlsx,AUTHOR
import base64

SCHEMA="""
CREATE TABLE IF NOT EXISTS settings4(id TEXT PRIMARY KEY, content TEXT);
CREATE TABLE IF NOT EXISTS openings(id TEXT PRIMARY KEY, archived INTEGER, updated REAL, content TEXT);
CREATE TABLE IF NOT EXISTS contacts4(job TEXT,ref TEXT,email TEXT,updated REAL,content TEXT,
 PRIMARY KEY(job,ref,email));
CREATE INDEX IF NOT EXISTS ix_contact ON contacts4(email);
CREATE TABLE IF NOT EXISTS suppression(email TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS dispatch4(id TEXT PRIMARY KEY,batch TEXT,role TEXT,recipient TEXT,
 state TEXT, created REAL, content TEXT, mid TEXT, trial INTEGER, reply TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_outbox ON dispatch4(state,created);
CREATE INDEX IF NOT EXISTS ix_mail ON mail(recipient);
"""

def canonical(value):
    return address(value.strip()).casefold()

def refresh_contacts(db,job):
    raw=db.execute('SELECT content FROM jobs WHERE id=?',(job,)).fetchone()
    if not raw:
        return
    j=json.loads(raw[0])
    notes={ref:json.loads(d) for ref,d in db.execute('SELECT ref,content FROM notes WHERE job=?',(job,))}
    leads={ref:json.loads(d) for ref,d in db.execute('SELECT ref,content FROM leads WHERE job=?',(job,))}
    db.execute('DELETE FROM contacts4 WHERE job=?',(job,))
    for i,r in enumerate(j['results']):
        for n,name in enumerate(r['authors']):
            ref=f'{i}.{n}'
            info=notes.get(ref,{})
            saved=info.get('email','').strip().casefold()
            hits=leads.get(ref,{}).get('hits',[])
            found={h['email'].strip().casefold():h for h in hits}
            if saved:
                found.setdefault(saved,{})
            for email,hit in found.items():
                try:
                    email=canonical(email)
                except Problem:
                    continue
                rec=dict(email=email,github=r.get('github',''),web=r.get('web',False),aid=r.get('authorIds',{}).get(str(n),''),orcid=r.get('orcids',{}).get(str(n),''),name=name,ref=ref,job=job,role=j.get('opening',''),title=r['title'],
                  venue=r['venue'],paper=r['url'],date=r['date'],reason=r.get('reason',''),
                  org=info.get('company',r.get('affiliations',{}).get(str(n),'')),position=info.get('position',''),
                  url=hit.get('url',''),excerpt=hit.get('excerpt',''),why=hit.get('why','手录'),
                  channel=hit.get('channel',hit.get('part','手录')),verified=email==saved,
                  strong=hit.get('strong',False),trial=j['offline'],created=j['created'])
                db.execute('INSERT INTO contacts4 VALUES(?,?,?,?,?)',
                           (job,ref,email,j['created'],json.dumps(rec,ensure_ascii=False)))

def directory(db,job='',role='',trial=False,preferred='',keywords=()):
    rows={}
    all_names={}
    owners={}
    for addr,content in db.execute('SELECT email,content FROM contacts4 ORDER BY updated DESC'):
        r=json.loads(content)
        if r['trial']!=trial:
            continue
        names=all_names.setdefault(addr,set())
        if r['name']:names.add(norm(r['name']))
        owners.setdefault(addr,set()).add(r['job']+':'+r['ref'])
        if r.get('github'):owners[addr].add('gh:'+r['github'].lower())
        if r.get('aid'):owners[addr].add('oa:'+r['aid'])
        if r.get('orcid'):owners[addr].add('orcid:'+r['orcid'])
        if job and r['job']!=job or role and r['role']!=role:
            continue
        rows.setdefault(addr,[]).append(r)
    blocked={v for v, in db.execute('SELECT email FROM suppression')}
    history={}
    if not trial:
        for a,s in db.execute("SELECT lower(trim(recipient)),state FROM mail WHERE state NOT IN ('rejected','cancelled') ORDER BY created"):
            history[a]=s
    cutoff=0
    if trial:
        saved=db.execute("SELECT content FROM settings4 WHERE id='trialFrom72'").fetchone()
        if saved:cutoff=int(saved[0])
    for a,s,reply in db.execute("SELECT recipient,state,reply FROM dispatch4 WHERE trial=? AND rowid>? AND state NOT IN ('rejected','cancelled') ORDER BY created",(int(trial),cutoff)):
        history[a]='replied' if reply else s
    # A known address, same author ID or explicit manual link can bridge several signatures.
    parent={}
    def root(x):
        while x in parent and parent[x]!=x:
            parent[x]=parent.get(parent[x],parent[x])
            x=parent[x]
        return x
    for addr,keys in owners.items():
        if len(all_names[addr])>1:continue
        for k in sorted(keys):
            parent[root(k)]=root(addr)
    if not trial:
        for key,raw in db.execute("SELECT id,content FROM settings4 WHERE id LIKE 'person7:%'"):
            a=key[8:]; b=json.loads(raw)
            if a in owners and b in owners:parent[root(a)]=root(b)
    groups={}
    for a in owners:groups.setdefault(root(a),[]).append(a)
    held=set()
    if not trial:
        for k,v in db.execute("SELECT id,content FROM settings4 WHERE id LIKE 'crm:%'"):
            if json.loads(v).get('chosen') in ('talk','wechat','call','sent','referred','closed','hold'):held.add(k[4:])
    result=[]
    for a,items in rows.items():
        def order(r):
            affinity=sum(tag in r['title'].casefold() for tag in keywords)
            return (bool(preferred and r['role']==preferred),affinity,r['verified'],r['strong'],bool(r['reason']),bool(r['title']),r['created'])
        items.sort(key=order,reverse=True)
        r=items[0].copy()
        if len(all_names[a])<=1:
            for k in ('name','org','position'):
                r[k]=next((v[k] for v in items if v[k]),'')
        r.update(hasPaperSource=any(v['channel'] in ('GROBID','署名区') for v in items),conflict=len(all_names[a])>1,state='blocked' if a in blocked else history.get(a,'new'),
                 papers=len({v['title'] for v in items if v['title']}),links=list(dict.fromkeys(v['url'] for v in items if v['url']))[:8],
                 signatures=list(dict.fromkeys(v['job']+':'+v['ref'] for v in items)))
        others=groups[root(a)]
        r['firstSeen']=min(x['created'] for x in items)
        r.update(person=root(a),alternates=[x for x in others if x!=a])
        r['stopPerson']=any(x in blocked or x in held or x!=a and x in history for x in others)
        r['signatures'].append('person:'+root(a))
        if r['state']=='new' and any(x in blocked or x in history or x in held for x in others):
            r['state']='blocked' if any(x in blocked for x in others) else 'related'
        result.append(r)
    return sorted(result,key=lambda r:(r['state']!='new',r['conflict'],not r['verified'],not r['strong']))

def export_directory(rows,fmt):
    if not rows or fmt not in ('xlsx','csv'):
        raise Problem('没有可导出的地址，或格式不支持。')
    table=[AUTHOR+['核实状态','触达状态','论文数','邮箱出处','跟进阶段','下次跟进','标签']]
    for r in rows:
        flag='姓名冲突' if r['conflict'] else '已核实' if r['verified'] else '待核实'
        table.append([r['name'],r['org'],r['position'],'',r['email'],'','','',r['paper'],'',r['title'],
                      r['channel'],r['why'],flag,r['state'],r['papers'],'\n'.join(r['links']),r.get('stageLabel',''),r.get('due',''),r.get('tag','')])
    raw=csv_bytes(table) if fmt=='csv' else xlsx([('唯一邮箱',table)])
    return dict(content=base64.b64encode(raw).decode(),count=len(rows))
