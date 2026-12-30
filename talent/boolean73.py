"""Parse Boolean queries as data. Generate positive recall branches and verify locally."""
import re,unicodedata
from .contracts import Problem

def normalized(s):
    return re.sub(r'[\s\-–—]+',' ',unicodedata.normalize('NFKC',s).casefold()).strip()

def contains(text,term):
    t=normalized(term)
    return bool(t and re.search((r'(?<![a-z0-9])' if t[0].isascii() else '')+
        re.escape(t)+(r'(?![a-z0-9])' if t[-1].isascii() else ''),normalized(text)))

class Expression:
    def __init__(self,text):
        text=text.translate(str.maketrans('“”（）','""()'))
        parts=re.findall(r'"[^"]*"|[()]|[^()\s"]+|"',text)
        if len(parts)>80 or len(text)>600:raise Problem('布尔式过长，请拆分为几次检索。')
        self.tokens=[]
        for t in parts:
            if t=='"' or t=='""':raise Problem('请补全双引号及其中的关键词。')
            if t.upper() in ('AND','OR','NOT','(',')'):self.tokens.append(t.upper())
            else:
                word=t.strip('"').strip()
                if re.search(r'(?i)sk-[a-z0-9]+|\d{10,}',word):raise Problem('请移除联系方式或密钥。')
                if not word or not any(x.isalnum() for x in word) or re.search(r'[:*?@<>\\]',word):
                    raise Problem('请用关键词、双引号、括号及 AND、OR、NOT 组成布尔式。')
                self.tokens.append(('word',word))
        self.at=0
        self.tree=self.either()
        if self.peek() is not None:raise Problem('布尔式括号不匹配。')
        groups=self.expand(self.tree)
        self.queries=[]
        for branch in groups:
            if not branch:raise Problem('每个 OR 分支至少需要一个正向关键词。')
            value=' '.join(dict.fromkeys(branch))
            if len(value)>180:raise Problem('单个布尔分支过长。')
            if value not in self.queries:self.queries.append(value)
        if len(self.queries)>6:raise Problem('布尔式展开超过 6 组查询，请分批检索。')

    def peek(self):
        return self.tokens[self.at] if self.at<len(self.tokens) else None

    def take(self,op):
        if self.peek()!=op:return False
        self.at+=1
        return True

    def atom(self):
        if self.take('NOT'):return ('not',self.atom())
        if self.take('('):
            sub=self.either()
            if not self.take(')'):raise Problem('布尔式缺少右括号。')
            return sub
        x=self.peek()
        if not isinstance(x,tuple):raise Problem('布尔式缺少关键词或括号不匹配。')
        self.at+=1
        return x

    def both(self):
        node=self.atom()
        while self.peek() not in (None,'OR',')'):
            self.take('AND')
            node=('and',node,self.atom())
        return node

    def either(self):
        node=self.both()
        while self.take('OR'):node=('or',node,self.both())
        return node

    def expand(self,node,neg=False):
        op=node[0]
        if op=='not':return self.expand(node[1],not neg)
        if op=='word':return [[]] if neg else [[node[1]]]
        a,b=(self.expand(n,neg) for n in node[1:])
        result=a+b if (op=='or')!=neg else [x+y for x in a for y in b]
        if len(result)>48:raise Problem('布尔式组合过多，请缩短表达式。')
        return result

    def matches(self,text):
        def visit(n):
            if n[0]=='word':return contains(text,n[1])
            if n[0]=='not':return not visit(n[1])
            if n[0]=='and':return visit(n[1]) and visit(n[2])
            return visit(n[1]) or visit(n[2])
        return visit(self.tree)
