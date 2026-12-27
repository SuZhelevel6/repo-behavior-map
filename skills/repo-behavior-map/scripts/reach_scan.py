"""Candidate generation, not a call graph. No generated 'unreachable' verdicts."""
import re,hashlib
from pathlib import Path
from collections import defaultdict

def plane(path):
    p=path.replace('\\','/');base=p.rsplit('/',1)[-1]
    if re.search(r'(?:^|/)(?:androidTest\w*|commonTest|test(?:Debug|Release|Prod|Demo|Fixtures)?|tests?|testing|integrationTests?|__tests__|specs?|e2e|benchmarks?|(?:[\w-]+)-(?:test|testing))(/|$)',p,re.I) or re.search(r'(?:_test|\.test|\.spec|Test|Tests|Spec|TestCase|Benchmark)\.\w+$|^test_.*\.py$',base):
        return 'test'
    if re.search(r'(?:^|/)(?:fixtures?|__mocks__|mocks?|samples?|previews?)(?:/|$)',p,re.I):
        # An ordinary Java/Kotlin package can itself contain "samples".
        if not re.search(r'/src/[^/]+/(?:java|kotlin)/',p):return 'fixture'
    if re.match(r'(?:Preview|Test|Mock|Fake)[A-Z].*|.*Preview(?:ParameterProvider|s)?\.\w+$',base):return 'fixture'
    if re.search(r'(^|/)(?:buildSrc|build-logic|\.github|tools|ci|lint)(/|$)',p):return 'tool'
    return 'main'

def flavor(path):
    match=re.search(r'(?:^|/)src/(debug|release|staging|prod|production|demo|mock|benchmark|dev|[a-z]+(?:Release|Debug))/',path)
    return match[1] if match else 'shared'

def significant(path,source):
    """Strip comments, avoid code examples in multiline strings, mark preview bodies."""
    plane_name=plane(path);block='';pending=False;depth=0;active=False
    python=path.endswith(('.py','.pyi'))
    for n,raw in enumerate(source.splitlines(),1):
        s=raw.strip()[:4096];result=''
        if not s:continue
        while s:
            if block:
                _,sep,s=s.partition(block)
                if not sep:break
                block=''
                continue
            m=re.search(r'''(\x27{3}|\x22{3}|/\*|//|["'\x60]|#)''',s)
            if not m:result+=s;break
            result+=s[:m.start()];v=m[0];s=s[m.end():]
            
            if v=='//' and not python or v=='#' and python:break
            if v=='/*' or len(v)==3:
                block='*/' if v=='/*' else v
                result+=' '
            elif v in ('"', "'", chr(96)):
                j=0
                while j<len(s):
                    if s[j]==v:break
                    j+=2 if s[j]=='\\' else 1
                result+=v+s[:j]+v;s=s[j+1:]
            else:result+=v
        line=result.strip()
        if not line:continue
        if re.match(r'@(?:[.\w]*Preview\w*|Preview)\b',line):pending=True
        if pending and re.search(r'\bfun\b',line):active=True;pending=False;depth=0
        kind='preview' if active else plane_name
        yield n,line,kind
        if active:
            body=re.sub(r"""["'][^"']*["']""",'',line)
            depth+=body.count('{')-body.count('}')
            if depth<0 or depth==0 and ('}' in body or '=' in body and '(' in body and ')' in body and not body.endswith(',')):active=False

STATE=re.compile(r'\b([A-Z]\w{0,75}(?:State|Status|Stage|Mode|Phase|Result|View|Event|Screen)|UiState|State|Status|Stage|Mode|Phase|Result|View|Event|Screen)\s*(?:\.|::)\s*([A-Z]\w{0,75})\b')
STR_STATE=re.compile(r"""\b(state|status|phase|mode|stage|kind|type|view|screen|_?uiState|[a-z]\w*(?:State|Status|Phase|Mode|Stage))\b\s*(={1,3}|!=?=?|:|\bis\b)\s*['"]([a-zA-Z][\w-]{0,48})['"]""")
READ_KEY=re.compile(r'(?:savedStateHandle|stateHandle|savedState)\s*(?:\.\s*(?:getStateFlow|getLiveData|get|flow)\s*(?:<[^>]*>)?\s*\(\s*(?:key\s*=\s*)?|\[\s*)("[a-zA-Z]\w{0,63}"|[A-Z][A-Z_0-9]{2,72})',re.I)
WRITE_KEY=re.compile(r'''(?:savedStateHandle|stateHandle|savedState|intent|bundle|args)\s*(?:\[\s*([A-Za-z_]\w*|"\w+")\s*\]\s*=\s*|[.](?:set|putExtra|putString|putInt)\s*\(\s*([A-Za-z_]\w*|"\w+")\s*,\s*)(.*)''',re.I)
PLACEHOLDER=re.compile(r'\b(?:TODO|NotImplementedError|NotImplementedException|unimplemented|todo)\s*!?\s*\(|\braise\s+NotImplementedError\b|throw\s+new\s+Error\s*\(\s*["\x27]not implemented',re.I)
STATIC_OFF=re.compile(r'\b(?:if|while)\s*\(?\s*(?:false|False|0)\s*(?:\)|:|\{)|\b(?:enabled|isEnabled|disabled)\s*=\s*(?:\{\s*)?(?:false|true|False|True)\b')
REMOVED=r'''("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|\x60[^\x60]*\x60)'''
def at(p,line,role):
    return dict(path=p,line=line,source=role,variant=flavor(p))
def keyval(t):
    t=t.strip('"')
    return t if re.fullmatch(r'[A-Za-z]\w{0,72}',t) else ''
def ok_key(t):
    return t and not re.search('password|token|secret|api.?key|credential|auth|signature',t,re.I)
def label(path):
    return path.split('/src/')[0] if '/src/' in path else str(Path(path).parent)
class SignalIndex:
    def __init__(self):
        self.uses=defaultdict(list);self.origins=defaultdict(list)
        self.markers=[];self.reads=[];self.writes=defaultdict(list);self.aliases=defaultdict(dict)
        self.flags=defaultdict(list);self.guards=defaultdict(list)
    def feed(self,f,lines):
        p=f['path'];lang=f['language'];binding={};pkg=label(p);imports={}
        for pos,(n,line,kind) in enumerate(lines):
            if line.startswith('package '):
                pkg=line.split()[1].rstrip(';')
                continue
            if line.startswith('import '):
                m=re.match(r'import\s+([\w.]+)(?:\s+as\s+(\w+))?',line)
                if m and '.' in m[1]:
                    base,_,cls=m[1].rpartition('.')
                    imports[m[2] or cls]=base
                continue
            if line.startswith(('from ','using ')):continue
            location=at(p,n,kind)
            if lang in ('Kotlin','Java'):
                key=re.search(r'\b(?:const\s+val|static\s+final\s+String)\s+(\w+)\s*=\s*"(\w+)"',line)
                if key and ok_key(key[1]) and ok_key(key[2]):self.aliases[key[1]][key[2]]=True
                if kind=='main':
                    wm=WRITE_KEY.search(line)
                    if wm:
                        tag=keyval(wm[1] or wm[2])
                        if ok_key(tag) and not re.match(r'(?:null\b|""|None\b)',wm[3]):self.writes[tag].append(location)
                    else:
                        m=READ_KEY.search(' '.join(l for _,l,_ in lines[pos:pos+3])) if 'savedstate' in line.lower() or 'statehandle' in line.lower() else None
                        if m and m.start()<len(line) and ok_key(keyval(m[1])):self.reads.append((keyval(m[1]),location))
            if lang in ('JavaScript','TypeScript','Vue','Svelte','Python','Dart','Ruby','Swift'):
                pair=re.search(r"""\[\s*(\w+)\s*,\s*(set\w+)\s*\]\s*=\s*(?:React[.])?useState(?:<[^>]+>)?\s*\(\s*['"](\w+)['"]""",line)
                if pair:
                    binding[pair[2]]=pair[1]
                    self.origins[(label(p),pair[1]+'.'+pair[3])].append(location)
                for setter in re.finditer(r"""\b(set[A-Z]\w*)\s*\(\s*['"](\w+)['"]""",line):
                    if setter[1] in binding:self.origins[(label(p),binding[setter[1]]+'.'+setter[2])].append(location)
                for m in STR_STATE.finditer(line):
                    if m[1] in ('kind','type') and m[2]==':':continue
                    ref=(label(p),m[1]+'.'+m[3])
                    if m[2] in ('=',':'):self.origins[ref].append(location)
                    else:self.uses[ref].append(location)
                for var in binding.values():
                    for m in re.finditer(r"""\b"""+re.escape(var)+r"""\s*={2,3}\s*['"](\w+)['"]""",line):
                        if var not in ('state','status','mode','phase','uiState','stage','kind','type','view','screen'):
                            self.uses[(label(p),var+'.'+m[1])].append(location)
            clean=re.sub(REMOVED,'""',line)
            for option in re.finditer(r'\b((?:should|can|allow|show|enable|display|has|use|is)[A-Z]\w{1,70})\s*=\s*(?!=)(\w+)',clean):
                name,value=option.groups()
                if name!=value and not re.search(r'\b(val|var|let|const)\s*$',clean[:option.start()]):
                    self.flags[label(p),name].append((value,location))
            if kind=='main':
                for cond in re.finditer(r'\b((?:should|can|allow|show|enable|display|has|use|is)[A-Z]\w{1,70})\s*(&&|\band\b|\))',clean):
                    name=cond[1]
                    if not clean[:cond.start()].rstrip().endswith('!') and (cond[2]!=')' or re.search(r'\bif\s*\(\s*$',clean[:cond.start()])):
                        self.guards[label(p),name].append(location)
            if kind=='main':
                if PLACEHOLDER.search(clean) or (re.search(r'\bthrow\s+new\s+Error',clean) and PLACEHOLDER.search(line)):
                    self.markers.append(('未实现分支','TODO / NotImplemented',location,'执行到这里会遇到未实现代码。先追踪产生该状态的条件，区分异常、占位和不会执行的示例。'))
                for flag in STATIC_OFF.finditer(clean):
                    fragment=re.sub(r'\s+','',flag[0]).lower()
                    if not (fragment.startswith(('if','while')) or fragment.startswith('disabled') and 'true' in fragment or not fragment.startswith('disabled') and 'false' in fragment):continue
                    self.markers.append(('常量条件',flag[0].strip()[:62],location,'固定条件关闭了某一入口。检查是否有替代操作、构建覆盖、外层回调或控件展示用途。'))
            for m in STATE.finditer(clean):
                left=clean[:m.start()].rstrip();right=clean[m.end():].lstrip()
                owner=imports.get(m[1],pkg)
                ref=(owner,m[1]+'.'+m[2])
                if m[1] in ('Result','State','Mode') and m[2] in ('TYPE','Companion'):continue
                if re.search(r'\b(?:class|object|interface|typealias|package|import)\s*$',left):continue
                if m.start() and clean[m.start()-1]=='.' and m[1]=='State':continue
                if '::' in m[0]:
                    self.origins[ref].append(location);continue
                if lang=='Kotlin' and left.endswith(':'):continue
                use=(right.startswith(('->','=>')) or bool(re.search(r'(?:[!=]={1,2}|\bis|\bcase|\bin|\binstanceof)\s*$',left)) or
                     right.startswith(',') and (not left or left.endswith('is')) and kind=='main')
                if use:
                    self.uses[ref].append(location)
                    tail=' '.join([right]+[re.sub(REMOVED,'""',l) for _,l,_ in lines[pos+1:pos+3]])
                    if kind=='main' and re.match(r'^,?\s*(?:->|=>)\s*(?:Unit|null|undefined|pass)\b',tail) and re.search(r'Error|Fail|Invalid|Denied',m[2],re.I):
                        self.markers.append(('失败无反馈',ref[1],location,'失败状态被分派到空操作。检查页面其它部分是否已反馈以及能否重试。'))
                elif (re.search(r'(?:=|->|=>|\breturn|\byield|[(,:\[]|\bgoto)\s*$',left)
                      or '::' in m[0] or right.startswith('(') or not left or kind in ('preview','test','fixture')):
                    self.origins[ref].append(location)
    def finish(self):
        results={}
        def emit(symbol,group,loc,reason,other=(),prod=(),tier='优先检查'):
            stem=(loc['path'],symbol,group)
            digest=hashlib.sha256('|'.join(stem).encode('utf-8')).hexdigest()[:14]
            key='S-'+digest
            r=results.setdefault(key,dict(id=key,target=symbol,kind=group,priority=tier,why=reason,uses=[],production=[],nonproduction=[]))
            for k,items in [('uses',[loc]),('production',prod),('nonproduction',other)]:
                for v in items:
                    if v not in r[k]:r[k].append(v)
        for group,symbol,loc,reason in self.markers:emit(symbol,group,loc,reason,tier='普通检查' if group=='常量条件' else '优先检查')
        for key,items in self.guards.items():
            vals=self.flags.get(key,[])
            prod=[(v,l)for v,l in vals if l['source']=='main']
            if prod and all(v in ('false','False')for v,l in prod):
                for loc in items:
                    emit(key[1],'调用方固定关闭',loc,'本组可见的同名传参都为假，消费端要求为真。排查默认值、其他调用方和同名但不同实例的参数。',[v for k,v in vals if v['source']!='main'],[v for k,v in prod])
        for key,uses in self.uses.items():
            origins=self.origins.get(key,[])
            for site in uses:
                if site['source']!='main':continue
                if not origins and key[0].startswith(('androidx.','android.','java.','kotlin.','kotlinx.')):
                    emit(key[1],'外部来源',site,'此类型来自依赖库，需检查框架契约或实际回调。不能只在本仓库反查。',tier='参考')
                    continue
                test=[x for x in origins+uses if x['source']!='main']
                prod=[x for x in origins if x['source']=='main']
                same=[x for x in prod if 'shared' in (site['variant'],x['variant']) or x['variant']==site['variant']]
                if not same:
                    if prod:reason,group='来源与消费位置于不同源码集。检查实际编译的变体组合。','变体错位'
                    elif test:reason,group='只在测试、预览或样例中找到该状态的引用。确认真实状态生产者是否会构造它。','仅见测试或预览'
                    else:reason,group='在本次分组未定位到相应构造或赋值。检查别名、跨模块生产者、动态注入与外部输入。','未定位生产者'
                    emit(key[1],group,site,reason,test,prod)
                else:
                    emit(key[1],'有生产线索',site,'字面匹配到生产赋值或构造。仍需确认它从真实入口可达，并且交给同一观察者。',test,prod,'参考')
        for key,site in self.reads:
            names={key,*self.aliases[key]}
            for k,v in list(self.aliases.items()):
                if names.intersection(v):names.add(k)
            writers=[loc for n in sorted(names) for loc in self.writes[n]]
            if not writers:
                emit(key,'未定位参数写入',site,'找到状态或参数读取，未见同键非空赋值。检查导航参数、Intent/外部载荷与框架生成的默认注入，清空键值不算写入目标。')
        return sorted(results.values(),key=lambda r:({'优先检查':0,'普通检查':1,'参考':2}[r['priority']],r['uses'][0]['path'],r['uses'][0]['line'],r['id']))

