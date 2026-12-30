"""Read values only. No automation of Excel, no filesystem extraction, no network."""
import base64
import csv
import io
import re
import time
import zipfile
from xml.etree import ElementTree as ET

from .contracts import Problem
import json
from .directory import directory, canonical
from .discovery import norm

MAX = 5 * 1024 * 1024
ALIASES = {
    'name':'姓名 姓名name 人选名字 人选姓名 中文名 真实姓名 用户姓名 学者姓名 联系人名字 中文姓名 候选人姓名 联系人姓名 候选人 人选 名字 联系人 作者 姓名中文 英文名 姓名英文 name fullname candidatename candidate contactname author authorname',
    'first':'firstname givenname 名', 'last':'lastname familyname surname 姓',
    'org':'公司 任职公司 目前公司 所在机构 公司或学校 单位 机构 学校 公司名 公司名称 现公司 所在公司 当前公司 所属公司 所在单位 所属机构 工作单位 公司与具体部门 公司部门 公司机构 公司学校 company organization organisation institution employer currentcompany university affiliation companyname org',
    'combined':'公司职位 公司及职位 公司岗位 机构职位 companytitle companyposition',
    'position':'岗位 当前职务 工作岗位 现任职位 岗位职称 职称 现职位 职位 岗位名称 职位名称 职务 现岗位 现职 当前岗位 当前职位 具体职位 title job jobtitle position role currentposition currenttitle designation',
    'email':'邮箱 电子邮箱地址 常用邮件 邮箱信息 主邮箱 联系方式邮箱 邮箱地址 电子邮件 电子邮件地址 电子邮箱 电子信箱 个人邮箱 邮件地址 工作邮箱 公司邮箱 常用邮箱 备用邮箱 学校邮箱 邮箱email 联系邮箱 邮件 mail email emailaddress workemail personalemail primaryemail secondaryemail emailid emailwork emailaddresswork emailaddresspersonal emailpersonal businessemail contactemail emails',
}
LOOKUP = {norm(v): k for k, words in ALIASES.items() for v in words.split()}
FIELDS = ('name','org','position')
MAIL = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,63}")

IGNORE = re.compile('备注|推荐人|猎头|负责人|顾问|面试官|招聘方|招聘经理|推荐顾问|recruiter|referrer|hiringmanager|note|owner',re.I)

def kind(value):
    if len(value)>90 or '@' in value or IGNORE.search(norm(value)):
        return None
    key = norm(value)
    if re.fullmatch(r'(?:候选人|人选|联系|私人|个人|主|次|学校|公司|工作|备用)?(?:邮箱|email|mail)(?:地址)?[0-9]*',key):
        return 'email'
    return LOOKUP.get(key) or LOOKUP.get(key.rstrip('0123456789')) or LOOKUP.get(norm(re.split(r'[(（/|]',value)[0]))

def read_csv(raw):
    for charset in (['utf-16'] if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else ['utf-8-sig','gb18030']):
        try:
            text = raw.decode(charset)
            break
        except UnicodeError:
            pass
    else:
        raise Problem('无法识别字符编码，请另存为 CSV UTF-8。')
    if '\x00' in text:
        raise Problem('请选择标准 CSV 或 XLSX。')
    try:
        sep = csv.Sniffer().sniff(text[:4096],delimiters=',;\t|').delimiter
    except csv.Error:
        sep = max(',\t;|',key=lambda v:sum(line.count(v) for line in text.splitlines()[:20]))
    yield 'CSV', csv.reader(io.StringIO(text,newline=''),delimiter=sep,strict=True)

def sheet_rows(root, shared):
    for row in root.findall('.//{*}sheetData/{*}row'):
        cells = []
        for cell in row.findall('{*}c'):
            m = re.match('[A-Z]{1,3}',cell.get('r',''))
            col = len(cells)+1
            if m:
                col = 0
                for ch in m[0]:
                    col = col*26 + ord(ch)-64
            if col>256 or col<=len(cells):
                raise Problem('工作表列超限或顺序异常，请仅保留所需列。')
            cells.extend(['']*(col-len(cells)))
            if cell.find('{*}f') is not None or cell.get('t')=='e':
                continue
            value = cell.findtext('{*}v','')
            if cell.get('t')=='s':
                if not value.isdigit():
                    raise ValueError
                value = shared[int(value)]
            elif cell.get('t')=='inlineStr':
                value = ''.join(t.text or '' for t in cell.iterfind('.//{*}t'))
            cells[-1] = value
        yield cells

def read_book(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(z.infolist())>500 or sum(f.file_size for f in z.infolist())>32*1024**2:
            raise Problem('工作簿解压后过大，请拆分或另存为 CSV。')
        def xml(path):
            data = z.read(path)
            if b'<!' in data or b'\0' in data:
                # Reject DTDs and non-UTF8 XML. Ordinary XML comments are allowed.
                if b'\0' in data or re.search(br'<!\s*(DOCTYPE|ENTITY)', data,re.I):
                    raise ValueError
            return ET.fromstring(data)
        shared = []
        if 'xl/sharedStrings.xml' in z.namelist():
            shared = [''.join(t.text or '' for t in s.iterfind('.//{*}t'))
                      for s in xml('xl/sharedStrings.xml').findall('{*}si')]
        rels = {r.get('Id'):r.get('Target','') for r in xml('xl/_rels/workbook.xml.rels')
                if r.get('TargetMode')!='External'}
        seen = set()
        for s in xml('xl/workbook.xml').findall('.//{*}sheet'):
            if s.get('state','visible')!='visible':
                continue
            target = rels.get(next((v for k,v in s.attrib.items() if k.endswith('}id')),''),'')
            if not target.startswith('/'):
                target = 'xl/'+target
            target = target.lstrip('/')
            if target.startswith('xl/worksheets/') and target not in seen:
                seen.add(target)
                yield s.get('name','工作表'), sheet_rows(xml(target),shared)

def clean(v):
    s = ' '.join(v.split())
    return '' if s.casefold() in ('n/a','na','none','null','-','—','未知','暂无','无') or s.startswith(('=','+','-','@')) else s

def emails(v):
    for part in re.split(r'[\s,;，；、<>《》：:|/]+',v.strip()):
        if not MAIL.fullmatch(part) or len(part)>254 or '..' in part:
            continue
        local,domain = part.split('@')
        if local.startswith('.') or local.endswith('.') or any(not t or t.startswith('-') or t.endswith('-') or len(t)>63 for t in domain.split('.')):
            continue
        yield canonical(part)

def parse(d):
    try:
        raw = base64.b64decode(d['file'],validate=True)
        if not 0<len(raw)<=MAX:
            raise Problem('请选择不超过 5 MB 的非空文件。')
        ext = d['ext'].lower()
        if ext not in ('xlsx','csv'):
            raise Problem('支持 .xlsx 或 .csv，旧版 .xls 请先另存为 .xlsx。')
        return extract(read_book(raw) if ext=='xlsx' else read_csv(raw))
    except Problem:
        raise
    except Exception:
        raise Problem('无法读取文件。请取消加密，检查格式并另存为 XLSX 或 CSV UTF-8。') from None

def extract(sheets):
    records, conflicts, summary = {}, set(), []
    total = skipped = repeats = cell_count = chars = 0
    for sheet, source in sheets:
        table = []
        for raw in source:
            cell_count += len(raw)
            chars += sum(len(x) for x in raw)
            if len(raw)>256 or cell_count>300000 or chars>10000000 or total+len(table)>10000:
                raise Problem('请拆成每批 1 万行以内、256 列以内的小表。')
            if any(x.strip() for x in raw):
                table.append([clean(x) for x in raw])
        if not table:
            continue
        headers = [[kind(v) for v in row] for row in table[:30]]
        header = max(range(len(headers)),key=lambda i:('email' in headers[i],len(set(headers[i])-{None})))
        cols = headers[header]
        if not any(cols):
            explicit=next((i for i,row in enumerate(table[:30]) if any(IGNORE.search(norm(v)) for v in row if '@' not in v)),None)
            if explicit is not None:
                header,cols=explicit,headers[explicit]
        if (not any(cols) and not any(IGNORE.search(norm(v)) for v in table[header])) or any('@' in v for v in table[header]):
            header,cols = -1,[]
        mapping = {i:k for i,k in enumerate(cols) if k}
        data = table[header+1:]
        if 'email' not in cols:
            # Fall back to columns containing standalone addresses, never parse notes as prose.
            for row in data:
                for i,v in enumerate(row):
                    if i in mapping or '@' not in v:
                        continue
                    if header>=0 and i<len(table[header]) and IGNORE.search(norm(table[header][i])):
                        continue
                    if all(MAIL.fullmatch(x) for x in re.split(r'[\s,;，；、|/]+',v) if x):
                        mapping[i]='email'
        summary.append(dict(sheet=sheet,fields=sorted(set(mapping.values())),rows=len(data)))
        for i,row in enumerate(data,header+2):
            total += 1
            fields, addrs = {}, []
            for col,k in mapping.items():
                if col>=len(row) or not row[col]:
                    continue
                if k=='email':
                    addrs.extend(emails(row[col]))
                elif '@' not in row[col] and len(row[col])<=160:
                    fields.setdefault(k,row[col])
            if not addrs:
                skipped += 1
                continue
            parts=re.split(r'\s*(?:[·|｜]| / | - )\s*',fields.get('combined',''),maxsplit=1)
            if len(parts)==2:
                fields.setdefault('org',parts[0])
                fields.setdefault('position',parts[1])
            if header>=0 and '姓' in table[header] and '名' in table[header]:
                fallback=fields.get('last','')+fields.get('first','')
            else:
                fallback=' '.join(fields.get(k,'') for k in ('first','last')).strip()
            name=fields.get('name') or fallback
            fields['name']=name
            ref = f'{len(summary)}.{i}'
            for email in addrs:
                if email in records:
                    prev=records[email]
                    if name and prev['name'] and norm(name)!=norm(prev['name']):
                        conflicts.add(email)
                    else:
                        repeats += 1
                    for k in FIELDS:
                        prev[k]=prev[k] or fields.get(k,'')
                else:
                    records[email]=dict(email=email,ref=ref,sheet=sheet,**{k:fields.get(k,'') for k in FIELDS})
                if len(records)>10000 or repeats>50000:
                    raise Problem('邮箱数量过多，请分批导入。')
    if total>10000:
        raise Problem("单批最多 10000 行。")
    if not records:
        raise Problem('没有识别到有效邮箱。请检查邮箱列、分隔符，公式请先粘贴为值。')
    return records, conflicts, dict(total=total, skipped=skipped,repeats=repeats,sheets=summary)

def plan(db,parsed,role):
    records,conflicts,summary=parsed
    existing={r['email']:r for r in directory(db)}
    linked_emails={r['email'] for r in directory(db,role=role)} if role else set()
    cited={(email,json.loads(content)['title']) for email,content in db.execute("SELECT email,content FROM contacts4")} if any(r.get('title') for r in records.values()) else set()
    updates=[]
    duplicate=conflict=filled=0
    for email,row in records.items():
        prev=existing.get(email)
        if email in conflicts or (prev and (prev['conflict'] or (row['name'] and prev['name'] and norm(row['name'])!=norm(prev['name'])))):
            conflict+=1
            continue
        if prev:
            linked=role and email in linked_emails
            if not any(row[k] and not prev[k] for k in FIELDS) and (not role or linked) and (not row.get('title') or (email,row['title']) in cited):
                duplicate+=1
                continue
            filled+=1
            row={**row,**{k:prev[k] or row[k] for k in FIELDS}}
        updates.append(row)
    return updates,dict(**summary,added=len(updates)-filled,filled=filled,duplicates=duplicate,conflicts=conflict)

def save(db,rows,job,role):
    stamp=time.time()
    for row in rows:
        item=dict(job=job,role=role,title='',paper='',date='',venue='',reason='',url='',
                  excerpt='工作表 · '+row['sheet'],why='来自本地名单，请核对邮箱归属',channel='名单导入',
                  verified=False,strong=False,trial=False,created=stamp)
        item.update(row)
        if row.get('title'):
            item.update(url=row['paper'],excerpt=row['name']+' · '+row['email']+' · '+row['title'])
        db.execute('INSERT INTO contacts4 VALUES(?,?,?,?,?)',
                   (job,row['ref'],row['email'],stamp,json.dumps(item,ensure_ascii=False)))
