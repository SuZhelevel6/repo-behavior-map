"""Read-only inputs. A scope is an exact relative directory, not a glob."""
import os, hashlib, re, stat
from contextlib import contextmanager
from pathlib import Path
from collections import Counter

from scan_core import scan, ignore, LIMIT, DIR_FLAGS, FLAGS

HINTS = {
    "入口": r"\b(?:setOn\w*Listener|onClick|onLongClick|onCheckedChange|onValueChange|onSubmit|onPress|onTap|addEventListener|onOptionsItemSelected|onBackPressed|IBAction|onReceive|doWork|handleIntent|onNewIntent|onStartCommand|onActivityResult|registerForActivityResult|onMessageReceived|actionPerformed|onRequestPermissionsResult|onStart|onResume|onCreate|onStop|onDestroy|onPause|onViewCreated|onDismiss|onCancel)\b|@\w+\.(?:route|get|put|post|delete|patch)\s*\(|@(?:RequestMapping|GetMapping|PostMapping|Scheduled|KafkaListener|app\.command)\b",
    "导航": r"\b(?:startActivity\w*|navigate\w*|popBackStack|finish|createFragment|replaceFragment|setGraph|setCurrentItem|redirect|render_template|loadUrl|loadDataWithBaseURL|pushNamed|shouldOverrideUrlLoading)\b|<(?:activity(?:-alias)?|receiver|service|intent-filter|deepLink|navigation|action|fragment|provider)\b",
    "展示": r"\b(?:isEnabled|isVisible|enabled|disabled|visibility|setEnabled|setVisibility|stateView|isRefreshing|submitList|showSnackbar|setError|showToast|flash|showDialog|showMessage|setContentView|setText|showModal|dismiss)\b|\b(?:Toast\w*|PopTip|TipDialog|MessageDialog|AlertDialog|WaitDialog)\s*[\.(]|\b(?:role|onclick|onsubmit)\s*=",
    "状态": r"\b(?:updateData|putBoolean|putString|putInt|emit|tryEmit|postValue|setValue|mutableStateOf|MutableStateFlow|StateFlow|collectAsState\w*|collectLatest|observe|collect|subscribe|saveState|setState|onEach|removeAt|dispatch|reduce|useState|useEffect|commit|putExtra|SavedStateHandle|stateIn|combine)\b|\.value\s*=[^=]",
    "异步与异常": r"\b(?:postDelayed|launch|delay|async|await|withTimeout\w*|cancel\w*|onError|onFail\w*|onSuccess|retry\w*|catch|except|finally|timeout|onLoad|onTimeout|onResponse|fail|success|abort|onCompleted|onDisconnected|setTimeout)\b",
    "对外动作": r"\b(?:execute|enqueue|notify|send\w*|request\w*|publish\w*|connect|disconnect|fetch|download|upload|writeText|insert|delete|save\w*|syncWith)\s*\(",
}
HINTS.update({
    "生命周期": r"\b(?:Lifecycle(?:Start|Resume|Event)Effect|DisposableEffect|LaunchedEffect|repeatOnLifecycle|collectAsStateWithLifecycle|onDispose|onSaveInstanceState|onRestoreInstanceState|onDestroyView|onCleared|ON_(?:CREATE|START|RESUME|PAUSE|STOP|DESTROY))\b",
    "回调绑定": r"\b(?:on[A-Z]\w*|[a-z]\w*Callback)\s*=(?!=)|::(?:on|clear|reset|undo|remove|update|toggle|set|delete|confirm|cancel|retry|save|send|refresh|submit|navigate|open)[A-Z]\w*",
    "状态操作": r"\b(?:clear|reset|undo|remove|update|toggle|delete|confirm|cancel|retry|submit|set|mark|observe|add|restore|discard|dismiss)[A-Z]\w*(?=\s*[(\{])|\b(?:[a-zA-Z]\w*?(?:Id|Ids|State|Enabled|Visible|Selected|Loading|Count|Index|Result|Error|Flag)|(?:is|has|should|can|show|last)[A-Z]\w*)\s*=(?!=)",
    "条件": r"\b(?:if|when|unless|while)\s*\(|\b(?:return@\w+|guard\s+let|switch\s*\()",
})
HINTS = [(k, re.compile(v)) for k, v in HINTS.items()]

def significant_lines(source,lang):
    # Hints only. Exclude comment blocks and imports, but never remove data from the inventory.
    closing=None
    block=lang in {'Kotlin','Java','Groovy','C','C++','JavaScript','TypeScript','C#','Swift','Rust','Go','Dart','Objective-C','Vue','PHP'}
    for num,raw in enumerate(split_lines(source),1):
        line=raw.lstrip()[:4096]
        while line:
            if closing:
                head,found,line=line.partition(closing)
                if not found:break
                closing=None;line=line.lstrip();continue
            if line.startswith('<!--'):
                closing='-->';line=line[4:];continue
            if block and line.startswith('/*'):
                closing='*/';line=line[2:];continue
            if line.startswith(('//','*','#','import ','package ','from ','using ')):break
            if lang=='XML' and not ('<' in line or '=' in line):break
            if block:
                line=re.sub(r'"(?:[^"\\]|\\.)*"|//.*',' ',line)
            if line.strip():yield num,line
            break
SIGNATURE = re.compile(
    r"""(?ix)\b(?:password|passwd|storePassword|keyPassword|client[_-]?secret|secret[_-]?key|api[_-]?key|"""
    r"""access[_-]?token|private[_-]?key|keyAlias|storeFile|auth(?:orization)?)["']?\s*[:=](?!=)\s*"""
    r"""(?!\s*(?:request\.(?:form|args)\s*\[\s*['"][\w-]+['"]\s*\]\s*$|request\.(?:form|args)\.get\(\s*['"][\w-]+['"]\s*\)\s*$))\S"""
    r"""|-----BEGIN\s.{0,30}PRIVATE\sKEY-----|sk-(?:proj-)?[A-Za-z0-9_-]{24,}|gh[pousr]_[a-zA-Z0-9]{24,}"""
    r"""|(?:pbkdf2:[a-z0-9:_-]+|scrypt:[0-9:]+)\$[^\s,]{8,}|\$2[aby]\$\d{2}\$[./a-z0-9]{35,}|\$argon2(?:id|d|i)\$"""
    r"""|[?&](?:token|access_token|key|signature)=[^&\s]{12,}""")
SAFE_NAME = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]{0,45}$")
NONCODE = {'Markdown','Text','reStructuredText','CSS','TOML','YAML','JSON','Protobuf','CMake','Make','INI','MSBuild','Go module','Gradle Kotlin DSL'}

def need(test, msg):
    if not test:
        raise ValueError(msg)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def split_lines(data):
    return [s.rstrip('\r') for s in data.split('\n')][:-1 if data.endswith('\n') or not data else None]

def valid_relative(path):
    need(isinstance(path,str) and path and not re.search(r'[\x00-\x1f\\\x7f\ud800-\udfff]',path), "路径为空或含特殊字符")
    p=Path(path)
    need(not p.is_absolute() and '..' not in p.parts and str(p)==path, f"路径须为规范化的仓库相对路径，收到 {path}")
    return p

def no_link_dirs(path):
    p=Path(path).expanduser().absolute()
    # On macOS /var and /tmp point into /private. Accept the system aliases only.
    for part in [*reversed(p.parents), p]:
        if part.is_symlink() and not (os.uname().sysname=='Darwin' and str(part) in ('/var','/tmp','/etc')):
            raise ValueError(f"路径含符号链接，请改用实际路径 {part}")
    return p.resolve()

def check_root_and_output(root, out):
    need(os.name=='posix' and hasattr(os,'O_NOFOLLOW') and hasattr(os,'O_DIRECTORY')
         and os.listdir in os.supports_fd, "需要 macOS 或 Linux 文件访问支持")
    root=no_link_dirs(root)
    out=no_link_dirs(out)
    need(root.is_dir(), '找不到源码目录')
    need(out!=root and root not in out.parents and out not in root.parents,
         '输出目录须与源码目录分离，不可互相包含')
    return root,out

@contextmanager
def directory(root, scope):
    fd=os.open(root,DIR_FLAGS)
    try:
        for i,name in enumerate(scope.parts):
            need(not ignore(name,True,str(Path(*scope.parts[:i+1]))),'目录位于默认排除范围内')
            nxt=os.open(name,DIR_FLAGS,dir_fd=fd)
            os.close(fd); fd=nxt
        yield fd
    finally:
        os.close(fd)

def bytes_from(root, rel):
    with directory(root,rel.parent) as fd:
        child=os.open(rel.name,FLAGS,dir_fd=fd)
        with os.fdopen(child,'rb') as src:
            info=os.fstat(child)
            need(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and info.st_size<=LIMIT, f'不是常规单链接文件或超出 4 MiB：{rel}')
            b=src.read(LIMIT+1)
            need(info.st_size==len(b) and info.st_mtime_ns==os.fstat(child).st_mtime_ns, f'读取时发生变化：{rel}')
            return b

def scan_sources(root,scope,maximum=30,collect=True):
    signals=[]
    if collect:
        from discovery import Catalog
        catalog=Catalog(scope)
    def hints(f,text):
        clean='\n'.join('' if SIGNATURE.search(l) else l for l in split_lines(text))
        catalog.feed(f,clean)
        if f['language'] in NONCODE:return
        for num,line in significant_lines(clean,f['language']):
            for typ,exp in HINTS:
                m=exp.search(line)
                if m:
                    signals.append([f['path'],num,typ,m.group(0).strip()[:80]])
    need(type(maximum)==int and 1<=maximum<=1000,'每批文件数应在 1 至 1000 之间')
    with directory(root,valid_relative(scope)) as fd:
        inventory=scan(fd,Path(scope),maximum,hints if collect else None)
    inventory['summary']['hints']=dict(Counter(x[2] for x in signals))
    return inventory,signals,catalog.finish(inventory) if collect else {}

def read_source(state,rel,verify=True):
    path=valid_relative(rel)
    need(Path(state['meta']['scope']) in path.parents, '路径不在本次允许范围')
    info=state['files'].get(rel)
    need(info is not None,'文件未进入本次清单，请先查状态和范围')
    root=no_link_dirs(state['local']['root'])
    content=bytes_from(root,path)
    if verify:need(digest(content)==info['sha256'],f"源码已变化，请运行 refresh 后重查 {rel}")
    return ['[已隐藏疑似敏感值]' if SIGNATURE.search(l) else l for l in split_lines(content.decode('utf-8-sig'))]

def legacy_digest(state,e):
    """Verify a v0.4 slice in memory only. New reports always use the stricter masking."""
    p=valid_relative(e['path'])
    need(Path(state['meta']['scope']) in p.parents and str(p) in state['files'],'原引用超出范围')
    old=re.compile(r"(?i)\b(?:password|passwd|storePassword|keyPassword|client[_-]?secret|api[_-]?key|access[_-]?token|private[_-]?key|keyAlias|storeFile|auth(?:orization)?)\s*[:=]\s*\S|-----BEGIN .{0,30}PRIVATE KEY-----|(?:sk-(?:proj-)?[A-Za-z0-9_-]{24,}|gh[pousr]_[a-zA-Z0-9]{24,})")
    data=bytes_from(no_link_dirs(state['local']['root']),p)
    need(digest(data)==state['files'][str(p)]['sha256'],'旧版证据来源已变化')
    lines=split_lines(data.decode('utf-8-sig'))[e['start']-1:e['end']]
    return digest('\n'.join('[已隐藏疑似敏感值]' if old.search(l) else l for l in lines).encode())

def parse_doc_args(entries, prior=None):
    sources=dict(prior or {})
    seen=set()
    for item in entries:
        alias,eq,filename=item.partition('=')
        need(eq and SAFE_NAME.fullmatch(alias) and alias not in seen and filename.strip(),
             '--doc 请使用不重复的英文代号=实际文档路径')
        sources[alias]=str(no_link_dirs(filename))
        seen.add(alias)
    return sources

def scan_docs(sources,root,scope,out):
    docs={};units={}
    for alias,path in sources.items():
        f=no_link_dirs(path)
        need(out not in f.parents, '需求原文不应来自本次输出目录')
        need(f.suffix.lower() in ('.txt','.md','.markdown','.mdx','.rst'), '需求输入支持 UTF-8 纯文本或 Markdown，请先提取其他格式并保留来源')
        need(not ignore(f.name,False,f.name), '不读取疑似敏感的原文')
        if root in f.parents:
            rel=f.relative_to(root)
            need(Path(scope) in rel.parents, f'原文位于范围外的其他模块：{alias}')
            data=bytes_from(root,rel)
        else:
            data=bytes_from(f.parent,Path(f.name))
        need(b'\0' not in data, '需求原文为二进制文件')
        lines=split_lines(data.decode('utf-8-sig'))
        need(any(s.strip() for s in lines),f'需求文件为空：{alias}')
        docs[alias]={'name':f.name,'sha256':digest(data),'lines':len(lines)}
        for line,s in enumerate(lines,1):
            if not s.strip():continue
            need(not SIGNATURE.search(s),f'{alias} 第 {line} 行可能含敏感信息，请先脱敏后再导入')
            key=f'{alias}:{line}'
            units[key]={'id':key,'doc':alias,'line':line,'text':s.strip()}
    return docs,units

def snapshot(meta, files, docs):
    vals=[(meta['scope'],meta.get('variant',''),meta.get('topic',''))]
    vals+=sorted((k,v['sha256']) for k,v in files.items())
    vals+=sorted(('doc',k,v['sha256']) for k,v in docs.items())
    return digest(repr(vals).encode('utf8'))

def inventory_snapshot(root,out,scope,docs,batch,collect=True):
    inv,signals,discovery=scan_sources(root,scope,batch,collect)
    spec,units=scan_docs(docs,root,scope,out)
    return dict(files={i['path']:i for i in inv.pop('files')},inventory=inv,signals=signals,docs=spec,units=units,discovery=discovery)
