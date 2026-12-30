"""Europe PMC core publication records. Send public topic/affiliation only."""
import re
from urllib.parse import urlencode
from .contracts import Problem
from .providers import request,clean,dates
from .discovery import MAIL

class EuropePMC:
    def search(self,q,opts):
        start,end=dates(opts['period'])
        term=re.sub(r'[^\w. +\-]',' ',q).strip()
        if not term:return []
        expr='AFF:"'+term+'"' if opts.get('affiliation') else term
        if start:expr+=f' AND FIRST_PDATE:[{start} TO {end}]'
        if opts.get('latest'):expr+=' sort_date:y'
        args=urlencode(dict(query=expr,resultType='core',format='json',pageSize=15))
        data=request('https://www.ebi.ac.uk/europepmc/webservices/rest/search?'+args)
        rows=(data.get('resultList') or {}).get('result')
        if not isinstance(rows,list):raise Problem('Europe PMC 题录不可用。')
        out=[]
        for row in rows[:15]:
            source=clean(row.get('source'),12)
            uid=clean(row.get('id'),65)
            title=clean(row.get('title'),350)
            if not title or not re.fullmatch('[A-Z]+',source) or not re.fullmatch(r'[A-Za-z0-9._-]+',uid):continue
            names=[];aff={}
            for a in ((row.get('authorList') or {}).get('author') or [])[:120]:
                name=' '.join(filter(None,[clean(a.get('firstName'),60),clean(a.get('lastName'),60)]))
                name=name or clean(a.get('fullName'),120)
                if not name or '@' in name:continue
                parts=(a.get('authorAffiliationDetailsList') or {}).get('authorAffiliation') or []
                aff[str(len(names))]=' / '.join(clean(v.get('affiliation'),450) for v in parts[:3] if isinstance(v,dict))
                names.append(name)
            if names:
                out.append(dict(title=title,authors=names,affiliations=aff,venue=clean(row.get('journalTitle')) or 'Europe PMC',
                    date=clean(row.get('firstPublicationDate') or row.get('pubYear'),10),
                    url=f'https://europepmc.org/article/{source}/{uid}',note=MAIL.sub('…',clean(row.get('abstractText'),420))))
        return out
