"""Bounded, account-local evidence ranking. No names, credentials or contact data."""
import re
from .selection92 import find_dominator_programs

NAMES=['合并改动','研究论文','基准评测','实现细节','量化指标','检索词覆盖']
DEFAULT=[1,0,1,1,1,1]
REVIEW=re.compile(r'\b(?:survey|systematic review|literature review|review of|scoping review|bibliometric|tutorial|perspectives? on)\b|综述|文献回顾',re.I)
ENGINEERING=re.compile(r'优化|工程师|实现|实际贡献|本人贡献|开发者|贡献者|加速|算子|部署|\b(?:infra|engineer|kernel|cuda|triton|vllm|sglang|inference|serving|benchmark)\b',re.I)
ADVISORY='综述或教程可补充背景，不能单独证明本人做过工程优化'

def signals(w):
    text=(w.get('title','')+' '+w.get('note','')[:900]).lower()
    return [int(bool(x)) for x in (
        w.get('project'),not (w.get('project') or w.get('web') or w.get('direct80')),
        re.search(r'benchmark|evaluat|experiment|profiling|基准|评测|实验',text),
        re.search(r'kernel|kv[ -]?cache|batching|schedul|paging|prefill|decod|cuda|triton|offload|quantiz|compile|算子|调度|编译|量化',text),
        re.search(r'throughput|latency|speedup|goodput|\bp(?:95|99)\b|\d(?:\.\d+)?[×x%]|吞吐|时延|延迟|加速比',text),
        (w.get('localScore') or 0)>=.99)]

def score(weights,features):
    return sum(a*b for a,b in zip(weights,features))

def order(rows,query,weights,strict=False):
    if strict:return
    engineering=ENGINEERING.search(query) and (re.search(r'(?:不要|不找|不看|不需要|排除|过滤|去掉).{0,6}(?:综述|survey|review)',query,re.I) or not re.search(r'(?:找|搜|包括|包含|需要|优先|只看|推荐).{0,6}(?:综述|survey|review)',query,re.I))
    for w in rows:
        if engineering and REVIEW.search(w['title']):
            w.pop('reason',None)
            w.update(review91=ADVISORY,pickedBy='background')
        if w.get('reason'):
            f=signals(w)
            w.update(score92=score(weights,f),signals92=[t for t,on in zip(NAMES,f) if on])
    rows.sort(key=lambda w:(not bool(w.get('reason')),-w.get('score92',0)))

def result(weights,positive,negative):
    # Pairwise preference accuracy, ties receive half credit.
    a=[score(weights,row['x']) for row in positive]
    b=[score(weights,row['x']) for row in negative]
    return round(100*sum((x>y)+.5*(x==y) for x in a for y in b)/(len(a)*len(b)),1)

def evolve(weights,events):
    # Latest third of both classes is withheld from generation and selection.
    groups=[[e for e in events if e['sign']==s] for s in (1,-1)]
    if min(map(len,groups))<3:return None
    train=[g[len(g)//3:] for g in groups]
    hold=[g[:len(g)//3] for g in groups]
    variants=[weights]
    def mutate(delta):
        item=[max(-3,min(4,w+d)) for w,d in zip(weights,delta)]
        if item not in variants:variants.append(item)
    for k in range(len(weights)):
        for step in (-2,-1,1,2):
            mutate([step if k==i else 0 for i in range(len(weights))])
    # Reflect on mistakes, including ties, and propose joint changes.
    errors=[(p['x'],n['x']) for p in train[0] for n in train[1] if score(weights,p['x'])<=score(weights,n['x'])]
    delta=[sum(p[i]-n[i] for p,n in errors) for i in range(len(weights))]
    for step in (1,2):
        mutate([step*((v>0)-(v<0)) for v in delta])
    # One validation front per positive evidence item, with all negative controls.
    fronts={}
    for i,p in enumerate(train[0]):
        scores=[result(w,[p],train[1]) for w in variants]
        top=max(scores)
        fronts[i]={k for k,v in enumerate(scores) if v==top}
    def fitness(k):
        w=variants[k]
        return result(w,*train)*1000-sum(abs(a-b) for a,b in zip(weights,w))
    survivors=find_dominator_programs(fronts,{i:fitness(i) for i in range(len(variants))})
    best=variants[max(survivors+[0],key=lambda i:(fitness(i),-i))]
    before,after=[result(v,*train) for v in (weights,best)]
    old,new=[result(v,*hold) for v in (weights,best)]
    ok=after>before and new>old
    return dict(before=before,after=after,old=old,new=new,weights=best,ok=ok,
                held=sum(map(len,hold)),tried=len(variants),survivors=len(survivors))
