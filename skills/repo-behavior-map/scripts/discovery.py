"""Scoped, lexical inventories. Never import or evaluate the customer's project."""
import ast
import json
import re
from pathlib import Path
from collections import defaultdict, Counter
from reach_scan import SignalIndex, significant, plane, flavor

CODE={'Kotlin','Java','JavaScript','TypeScript','Python','Go','C#','Rust','Swift','PHP','Dart','Vue','Svelte','Ruby','Scala','C++','C','Groovy'}
TEST_NAME=re.compile(r'(?:^|[./_-])(?:__tests__|tests?|androidTests?|integrationTests?|specs?|testFixtures|testDebug|testRelease|testDemo|testProd|testing|uiTests?|e2e)(?:[./_-]|$)|(?:Test|Tests|Spec|Specs|TestCase|Benchmark)\.\w+$',re.I)
JUNIT=re.compile(r'^\s*@(?:[\w.]*\.)?(Test|ParameterizedTest|RepeatedTest|TestFactory|TestTemplate|TestNG|Theory|Fact)\b')
NAME=r'[a-zA-Z_0-9./:@$\-]+'
BUILD_FILES={'build.gradle.kts','build.gradle','settings.gradle.kts','settings.gradle','package.json','Cargo.toml','pom.xml','pyproject.toml','go.mod','Package.swift'}
def camel(name):
    parts=name.split('-')
    return parts[0]+''.join(k[:1].upper()+k[1:] for k in parts[1:])
def gradle_key(name):return '.'.join(camel(k) for k in name.strip(':').split(':'))
def name_safe(s):
    return 0<len(s)<=175 and not re.search(r'[\\\x00-\x1f\x7f<>]|(?:^|\s)(?:/Users/|/home/|[a-z]+://)',s)
def mode(p):
    if 'screenshot' in p.lower():return '截图用例'
    if 'benchmark' in p.lower():return '性能与基线'
    if 'androidtest' in p.lower():return '设备测试'
    if 'lint/' in p:return '静态规则测试'
    return '测试方法'
def lineof(lines,key):
    for n,v in enumerate(lines,1):
        if ('"'+key+'"') in v or ("'"+key+"'") in v:return n
    return 1

class Catalog:
    def __init__(self,scope):
        self.scope=scope
        self.states=SignalIndex()
        self.tests=[];self.entries=[];self.notes=[]
        self.scripts={};self.packages={};self.uses=[]
        self.gradle_refs=defaultdict(list); self.conventions={}; self.known={}
        self.markdown=[];self.dep_graph=[];self.graph_owners=set()
        self.previews=defaultdict(list)
    def new_test(self,f,n,name,skip=False,kind=None):
        if not name_safe(name):name='test@'+str(n)
        self.tests.append(dict(path=f['path'],module=f['module'],line=n,method=name,kind=kind or mode(f['path']),ignore=skip))
    def entry(self,f,n,name,kind):
        if not name_safe(name):name='入口@'+str(n)
        self.entries.append(dict(path=f['path'],module=f['module'],line=n,symbol=name,kind=kind,variant=flavor(f['path']),plane=plane(f['path'])))
    def py(self,f,source):
        p=f['path']
        try:tree=ast.parse(source,filename='<review>')
        except (SyntaxError,ValueError,RecursionError,MemoryError):
            self.notes.append(dict(path=p,reason='当前 Python 解析器未解析该文件，保留词法线索。'))
            return
        start=len(self.entries)
        for node in ast.walk(tree):
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                dec=[]
                for decoration in node.decorator_list:
                    item=decoration.func if isinstance(decoration,ast.Call) else decoration
                    key=getattr(item,'attr',getattr(item,'id',''))
                    dec.append(key)
                    if key in ('route','get','put','patch','post','delete','websocket','command','task','receiver','on_event'):
                        self.entry(f,decoration.lineno,node.name,'装饰器 '+key)
                if node.name.startswith('test_') or (node.name.startswith('test') and TEST_NAME.search(p)):
                    self.new_test(f,node.lineno,node.name,any(k in ('skip','skipif','skipIf','skipUnless') for k in dec))
                if node.name=='main':self.entry(f,node.lineno,node.name,'命令入口')
            if isinstance(node,(ast.Import,ast.ImportFrom)):
                names=[a.name for a in node.names] if isinstance(node,ast.Import) else [node.module or '']
                for key in names:
                    if key and not getattr(node,'level',0):self.uses.append((f,node.lineno,'import',key.split('.')[0]))
        # A small library often exposes ordinary callables without framework decorators.
        if len(self.entries)==start and plane(p)=='main':
            public = [n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]
            for cls in (n for n in tree.body if isinstance(n,ast.ClassDef) and not n.name.startswith('_')):
                public.extend(n for n in cls.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)))
            for fn in public:
                if not fn.name.startswith(('_','test_')):
                    self.entry(f,fn.lineno,fn.name,'公开函数候选')
    def exported_members(self,f,lines):
        """Fallback selectors are investigation leads only, never reachability evidence."""
        if f['language'] not in ('JavaScript','TypeScript','Vue','Svelte') or plane(f['path'])!='main':
            return
        depth = 0
        in_class = None
        for n, source, kind in lines:
            line = source.strip()
            if kind != 'main':
                continue
            m = re.match(r'export\s+(?:default\s+)?(?:async\s+)?(?:function\*?|const|let)\s+([\w$]+)',line)
            if m and ('function' in line or '=>' in line):
                self.entry(f,n,m[1],'导出函数候选')
            if re.match(r'export\s+(?:default\s+)?(?:abstract\s+)?class\b',line) and '{' in line:
                in_class=depth+1
            elif in_class is not None and depth==in_class:
                method=re.match(r'(?:(?:public|async|override|static)\s+)*([a-zA-Z_$][\w$]*)(?:<[^>]+>)?\s*\(',line)
                if method and method[1]!='constructor':
                    self.entry(f,n,method[1],'公开方法候选')
            depth+=line.count('{')-line.count('}')
            if in_class is not None and depth<in_class:
                in_class=None
    def typed(self,f,lines):
        lang=f['language'];p=f['path'];ann=None;skip=False;skip_class=False
        for n,lane,kind in lines:
            line=lane.strip()
            if not line:continue
            if kind=='preview':self.previews[p].append(n)
            if lang in ('Java','Kotlin','Scala','Groovy','C#','Swift'):
                if re.search(r'@(?:Ignore|Disabled|Skip)\b|\[(?:Ignore|Explicit)\b',line):skip=True
                if re.search(r'\b(?:class|interface)\s+\w+',line) and not JUNIT.match(line):skip_class=skip;skip=False
                if JUNIT.search(line) or re.match(r'^\[(?:Test|TestMethod|Fact|Theory|TestCase)\b',line):ann=n
                match=re.search(r"\b(?:fun|func|def|void|Task)\s+(?:<[^>]+>\s*)?(?:([A-Za-z_]\w*)|\x60([^\x60]+)\x60)\s*\(",line)
                if match:
                    name=match[1] or match[2]
                    if ann or (kind=='test' and lang=='Swift' and re.match(r'test[A-Z_]\w*',name)) or (lang=='Java' and re.match(r'public\s+void\s+test\w+',line)):self.new_test(f,n,name,skip or skip_class)
                    if name in ('onCreate','onStartCommand','onReceive','onNewIntent','onMessageReceived','onActivityResult','onStart','onResume','onStop','doWork','main','onBackPressed','onRequestPermissionsResult','onViewCreated','onClick','onDeepLink'):
                        self.entry(f,n,name,'生命周期或事件')
                    ann=None;skip=False
            if lang in ('JavaScript','TypeScript','Vue','Svelte','Dart'):
                if kind=='test' or TEST_NAME.search(p):
                    m=re.search(r'''(?:^|\s)(?:test|it)(\.(?:only|skip|todo))?\s*\(\s*['"\x60]([^'"\x60]+)['"\x60]''',line)
                    if m:self.new_test(f,n,m[2],m[1] in ('.skip','.todo'))
                m=re.search(r'''(?:\bfrom\s*|\b(?:import|require)\s*\(?\s*)["']([^"']+)["']''',line)
                if m and m[1] and not m[1].startswith('.'):
                    self.uses.append((f,n,'import','/'.join(m[1].split('/')[:2]) if m[1][0]=='@' else m[1].split('/')[0]))
            if lang=='Go':
                m=re.match(r'func\s+((?:Test|Benchmark|Fuzz)\w*)\(',line)
                if m:self.new_test(f,n,m[1])
            if lang=='Rust':
                if re.search(r'#\[(?:\w+::)?test\b',line):ann=n
                m=re.search(r'\bfn (\w+)',line)
                if m and ann:self.new_test(f,n,m[1]);ann=None
            if re.search(r'\b(?:entry|composable)\s*<\w+[^>]{0,90}>|@(?:GetMapping|PostMapping|RequestMapping)\b|\b(?:app|router|server)\.(?:get|put|post|delete|route|patch)\s*\(|<(?:Route|RouterLink)\b|\b(?:addEventListener|handleDeepLink|registerForActivityResult)\s*\(',line):
                sig=re.search(r'(?:entry|composable)\s*<([\w.]+)>|\b((?:app|router|server)\.\w+)',line)
                self.entry(f,n,(sig[1] or sig[2]) if sig else '事件接收点','路由或绑定')
            if p.endswith(('.kt','.kts','.java','.groovy')) and ('ConventionPlugin' in p or 'build-logic' in p or 'buildSrc/' in p):
                name=Path(p).stem
                name=re.sub(r'ConventionPlugin$|Plugin$','',name)
                alias='.'.join(w.lower() for w in re.findall('[A-Z]+(?=[A-Z][a-z]|$)|[A-Z]?[a-z0-9]+',name))
                for m in re.finditer(r'''["'](\w+)["']\s*\(\s*project\(\s*["'](:[\w:-]+)["']''',line):
                    if alias:self.conventions.setdefault(alias,[]).append((m[1],m[2],p,n))
    def build_file(self,f,source):
        p=f['path'];fold=f['module'];name=Path(p).name;rows=source.splitlines()
        self.scripts[fold]=p
        if name.startswith('settings.gradle'):
            for line in rows:
                if not line.lstrip().startswith('include') or 'includeBuild' in line:continue
                for key in re.findall(r'''['"](:[\w:-]+)['"]''',line):
                    self.known[gradle_key(key)]=key.strip(':').replace(':','/')
        elif name.startswith('build.gradle'):
            for n,raw in enumerate(rows,1):
                line=raw.strip().split('//')[0]
                for m in re.finditer(r'''(\w+)\s*\(?\s*(?:projects\.([\w.]+)|project\s*\(?\s*(?:path\s*[:=]\s*)?["'](:[\w:-]+)["'])''',line):
                    self.gradle_refs[fold].append((m[1],m[2] or m[3],p,n))
                m=re.search(r'''targetProjectPath\s*=\s*["'](:[\w:-]+)["']''',line)
                if m:self.gradle_refs[fold].append(('testedApks',m[1],p,n))
                for m in re.finditer(r'''(?:alias\(\s*libs\.plugins\.|id\s*\(?\s*['"])([\w.-]+)''',line):
                    self.gradle_refs[fold].append(('@plugin',m[1].replace('-','.'),p,n))
        elif name=='package.json':
            try:pkg=json.loads(source)
            except (ValueError,RecursionError):return
            if not isinstance(pkg,dict):return
            name=pkg.get('name')
            if isinstance(name,str) and re.fullmatch(NAME,name):self.packages[name]=fold
            for tp in ('dependencies','peerDependencies','devDependencies','optionalDependencies'):
                if isinstance(pkg.get(tp),dict):
                    for dep in pkg[tp]:self.uses.append((f,lineof(rows,dep),tp,dep))
        elif name in ('pyproject.toml','Cargo.toml'):
            m=re.search(r'''(?m)^\s*name\s*=\s*['"]([\w.-]+)['"]''',source)
            if m:self.packages[m[1].replace('-','_')]=fold
            for n,line in enumerate(rows,1):
                m=re.match(r'^\s*([\w-]+)\s*=\s*[{].*\bpath\s*=',line)
                if m:self.uses.append((f,n,'path',m[1].replace('-','_')))
        elif name=='pom.xml':
            libs=re.findall(r'<artifactId>([\w.-]+)</artifactId>',source)
            if libs:
                own=re.sub(r'(?s)<parent>.*?</parent>|<dependencies>.*?</dependencies>|<build>.*?</build>','',source)
                key=re.search(r'<artifactId>([\w.-]+)</artifactId>',own)
                if key:self.packages[key[1]]=fold
                for n,line in enumerate(rows,1):
                    for match in re.finditer(r'<artifactId>([\w.-]+)</artifactId>',line):
                        self.uses.append((f,n,'artifactId',match[1]))
    def feed(self,f,source):
        p=f['path']; name=Path(p).name
        if name in BUILD_FILES:
            self.build_file(f,source)
            return
        if f['language'] in ('Markdown','reStructuredText') or f['language']=='Text' and re.match(r'(?i)(README|spec|prd|requirements|需求|说明)',name):
            self.markdown.append(dict(path=p,module=f['module'],lines=f['lines']))
            if name.lower()=='readme.md' and 'Module dependency graph' in source and 'mermaid' in source:
                self.graph_owners.add(f['module'])
            for n,line in enumerate(source.splitlines(),1):
                m=re.fullmatch(r'\s*(:[\w:-]+)\s+(-->|-\.->)(?:\|([\w.-]+)\|)?\s+(:[\w:-]+)\s*',line)
                if m and name.lower()=='readme.md':
                    owner=m[1][1:].replace(':','/')
                    if owner==f['module']:self.dep_graph.append([owner,m[4][1:].replace(':','/'),m[3] or ('api' if m[2]=='-->' else 'implementation'),p,n])
        if name=='AndroidManifest.xml':
            for n,l in enumerate(source.splitlines(),1):
                for m in re.finditer(r'''android:name\s*=\s*["']([\w.$]+)["']''',l):
                    key=m[1]
                    if key.startswith('android.permission.'):k='声明权限'
                    elif key.startswith(('android.intent.action','com.google.firebase.MESSAGING_EVENT')):k='意图过滤'
                    elif key.startswith('android.intent.category'):continue
                    elif re.search('Activity|Receiver|Provider|Application|Service|Worker',key):k='声明组件'
                    else:continue
                    self.entry(f,n,key,k)
        if f['language'] not in CODE:return
        if f['language']=='Python':self.py(f,source)
        lines=list(significant(p,source))
        before=len(self.entries)
        self.typed(f,lines)
        if len(self.entries)==before:self.exported_members(f,lines)
        self.states.feed(f,lines)
    def finish(self,inv):
        names={q['id'] for q in inv['modules']};edges=[];unresolved=[]
        names_map={gradle_key(k.replace('/',':')):k for k in sorted(names)}
        names_map.update(self.known)
        def add(owner,dest,tp,p,n,provider=None):
            if owner==dest:return
            if dest not in names:
                if tp not in ('import','path','artifactId','dependencies','devDependencies','optionalDependencies','peerDependencies'):
                    unresolved.append(dict(path=p,line=n,kind=tp,reason='本目录声明了依赖，目标在边界外或未识别。未读取外部实现。' if self.scope!='.' else '目标不在可识别的工程分组中'))
                return
            group=('测试' if 'test' in tp.lower() and tp!='testedApks' or tp=='devDependencies'
                   else '基准' if tp in ('testedApks','baselineProfile')
                   else '调试' if 'debug' in tp.lower() else '检查' if 'lint' in tp.lower()
                   else '公开接口' if tp=='api' else '导入线索' if tp=='import' else '实现依赖')
            x=dict(owner=owner,dest=dest,kind=tp,group=group,path=p,line=n)
            if provider:x['provider']=provider
            edges.append(x)
        for owner,uses in sorted(self.gradle_refs.items()):
            for tp,alias,p,n in uses:
                if tp=='@plugin':
                    for key,defs in self.conventions.items():
                        if alias==key or alias.endswith('.'+key):
                            for kind,target,path,no in defs:add(owner,target[1:].replace(':','/'),kind,p,n,dict(path=path,line=no))
                    continue
                dest=alias[1:].replace(':','/') if alias.startswith(':') else names_map.get(alias)
                add(owner,dest,tp,p,n)
        for f,n,k,a in self.uses:
            dest=self.packages.get(a)
            if dest is not None:add(f['module'],dest,k,f['path'],n)
        seen=set();results=[]
        for e in sorted(edges,key=lambda e:(e['owner'],e['dest'],e['path'],e['line'],e['kind'])):
            key=tuple(e.get(k) for k in ('owner','dest','kind','path','line'))
            if key not in seen:results.append(e);seen.add(key)
        compare=[]
        for origin in sorted(self.graph_owners | {x[0] for x in self.dep_graph}):
            declared={(e['dest'],e['kind']) for e in results if e['owner']==origin and e['kind']in ('api','implementation','testedApks')}
            shown={(dest,kind)for owner,dest,kind,p,n in self.dep_graph if owner==origin and kind in ('api','implementation','testedApks') and dest in names}
            compare.append(dict(module=origin,internal=len(declared|shown),code_only=sorted([list(z)for z in declared-shown]),doc_only=sorted([list(z)for z in shown-declared])))
        return dict(tests=self.tests,entries=self.entries,edges=results,readme=compare,unresolved=unresolved,docs=self.markdown,problems=self.notes,
                    previews=dict(self.previews),risks=self.states.finish(),declared_modules=sorted(names.intersection(self.known.values())))
