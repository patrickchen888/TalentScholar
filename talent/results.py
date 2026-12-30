"""Local projections. A signature belongs to a work, not to an inferred person."""
import base64
import csv
import io
import re
from xml.sax.saxutils import escape
from zipfile import ZipFile,ZIP_DEFLATED
from .contracts import Problem

PAPER='标题 一句话 作者 发表 年份 被引 相关度 链接'.split()
AUTHOR='姓名 公司 职位 地区 邮箱 匹配度 总被引 h指数 链接 简介 代表作 来源 备注'.split()
AUTHOR[7]='h 指数'
FIELDS=('company','position','region','email','bio','remark','language')
TYPES={'journal-article':'期刊论文','proceedings-article':'会议论文','posted-content':'预印本 / 发布稿'}

def project(j,notes,leads=None):
    papers=[]
    people=[]
    for i,r in enumerate(j['results']):
        venue=' · '.join(filter(None,[r['venue'],TYPES.get(r['note'],r['note'] if j['source'] in ('crossref','fusion') and 'arxiv.org' not in r['url'] or j['offline'] else '')]))
        reason=r.get('reason','')
        match='主题相关' if reason and reason!='待核对' else ''
        papers.append([r['title'],reason or r['note'],', '.join(r['authors']),venue,r['date'][:4],
                       r.get('citations',''),match,r['url']])
        for n,author in enumerate(r['authors']):
            ref=f'{i}.{n}'
            record=notes.get(ref,{})
            note=record.get('remark','')
            if record.get('language'):
                note+=('\n' if note else '')+'中文沟通依据（手录） '+record['language']
            lead=(leads or {}).get(ref,{})
            found=lead.get('hits',[])
            mail=record.get('email','')
            if not mail and lead.get('status')=='match' and found:
                mail=found[0]['email']
            if found:
                note+=('\n' if note else '')+'公开邮箱线索（请核实） '+ ' | '.join(
                    h['email']+' '+h['url']+' '+h['why'] for h in found)
            elif lead:
                note+=('\n' if note else '')+{'none':'未查到公开邮箱','error':'查询失败','skipped':'未执行'}.get(lead['status'],'')
            profile=[author,record.get('company',r.get('affiliations',{}).get(str(n),'')),
                     record.get('position',''),record.get('region',''),mail,
                     '论文相关' if match else '','','',r['url'],record.get('bio',''),r['title'],
                     '虚构样本' if j['offline'] else j['source'],note]
            people.append(dict(row=profile,paper=i,ref=ref,notes=record,lead=lead))
    j['papers']=papers
    j['people']=people
    return j

def printable(x):
    return re.sub('[\x00-\x08\x0b-\x0c\x0e-\x1f\ufffe\uffff]','',str(x))[:32000]

def csv_bytes(table):
    f=io.StringIO(newline='')
    w=csv.writer(f)
    for row in table:
        w.writerow([("'" if re.match(r'^[\s\ufeff]*[=+\-@＝＋－＠]',s) else '')+s for s in map(printable,row)])
    return f.getvalue().encode('utf-8-sig')

def xlsx(tables):
    """OOXML text cells keep untrusted content literal, with no formulas or macros."""
    data=io.BytesIO()
    ns='http://schemas.openxmlformats.org/'
    rel=ns+'officeDocument/2006/relationships'
    sheet=ns+'spreadsheetml/2006/main'
    def links(body):
        return '<Relationships xmlns="'+ns+'package/2006/relationships">'+body+'</Relationships>'
    def link(i,kind,target):
        return f'<Relationship Id="rId{i}" Type="{rel}/{kind}" Target="{target}"/>'
    def part(file,kind):
        return f'<Override PartName="/xl/{file}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.{kind}+xml"/>'
    with ZipFile(data,'w',ZIP_DEFLATED) as z:
        z.writestr('_rels/.rels',links(link(1,'officeDocument','xl/workbook.xml')))
        types=part('workbook','sheet.main')
        sheets=rels=''
        for i,(title,table) in enumerate(tables,1):
            path=f'worksheets/sheet{i}'
            types+=part(path,'worksheet')
            sheets+=f'<sheet name="{title}" sheetId="{i}" r:id="rId{i}"/>'
            rels+=link(i,'worksheet',path+'.xml')
            widths=''.join(f'<col min="{n}" max="{n}" width="{50 if v in ("标题","一句话","作者","链接","简介","代表作","备注") else 23}" customWidth="1"/>' for n,v in enumerate(table[0],1))
            rows=[]
            for no,row in enumerate(table,1):
                cells=''.join(f'<c r="{chr(65+k)}{no}" t="inlineStr"><is><t xml:space="preserve">{escape(printable(x))}</t></is></c>' for k,x in enumerate(row))
                rows.append(f'<row r="{no}">{cells}</row>')
            z.writestr('xl/'+path+'.xml',f'<worksheet xmlns="{sheet}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews><cols>{widths}</cols><sheetData>{"".join(rows)}</sheetData><autoFilter ref="A1:{chr(64+len(table[0]))}{len(table)}"/></worksheet>')
        z.writestr('xl/workbook.xml',f'<workbook xmlns="{sheet}" xmlns:r="{rel}"><sheets>{sheets}</sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels',links(rels))
        z.writestr('[Content_Types].xml',f'<Types xmlns="{ns}package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>{types}</Types>')
    return data.getvalue()

def export(j,d):
    kind=d['kind']
    fmt=d['format']
    if kind not in ('papers','people','both') or fmt not in ('csv','xlsx') or (kind=='both' and fmt!='xlsx'):
        raise Problem('导出格式无效。')
    tables=[]
    for k,title,header in [('people','候选人',AUTHOR),('papers','论文',PAPER)]:
        if kind not in (k,'both'):
            continue
        rows=j[k]
        ids=list(range(len(rows))) if kind=='both' else d['ids']
        if not isinstance(ids,list) or any(type(i)!=int or not 0<=i<len(rows) for i in ids):
            raise Problem('请重新选择导出范围。')
        if not ids and kind!='both':
            raise Problem('没有可导出的结果。')
        table=[header]+[(rows[i]['row'] if k=='people' else rows[i]) for i in dict.fromkeys(ids)]
        tables.append((title,table))
    raw=csv_bytes(tables[0][1]) if fmt=='csv' else xlsx(tables)
    return dict(content=base64.b64encode(raw).decode())
