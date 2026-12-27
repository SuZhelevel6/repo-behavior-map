"""Build the complete reading + machine bundle in one local, verified operation."""
import csv,hashlib,io,json,os,re,shutil,tempfile,zipfile
from pathlib import Path
from collections import Counter
from sources import (need,bytes_from,check_root_and_output,digest,no_link_dirs,read_source,split_lines)
from model import public_data,file_id,current
from publish import artifacts
from workspace import encode
from edition import hints
from verify import verify

def excerpt(s,out,name,spec,destination):
    p=file_id(s,name)
    need(Path(p).suffix.lower() in ('.md','.txt','.rst','.mdx','.markdown'),'请选可读的仓内说明')
    lines=read_source(s,p);selected=set()
    for token in spec.split(','):
        m=re.fullmatch(r'([0-9]+)(?:-([0-9]+))?',token)
        need(m,'--lines 示例 2-9,13')
        a=int(m[1]);b=int(m[2] or a)
        need(1<=a<=b<=len(lines),'选取范围越界')
        selected.update(range(a,b+1))
    raw='\n'.join(l if i in selected else '' for i,l in enumerate(lines,1))+'\n'
    need(raw.strip() and '[已隐藏疑似敏感值]' not in raw,'所选段落为空或含敏感行')
    dest=no_link_dirs(destination)
    check_root_and_output(s['local']['root'],dest)
    need(dest.suffix.lower() in ('.txt','.md','.rst') and out not in dest.parents,'请把摘录写到源码和工作目录外的新文本文件')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open('x',encoding='utf-8')as f:f.write(raw)
    print(encode({'source':p,'lines':spec,'sha256':digest(raw.encode())},True))

def tables(s,d):
    guide=d['guide'];engine=d['engineering'];ix=d['index'];reach=d['reachability']
    def cell(v):
        if v is None:return ''
        if isinstance(v,(list,dict)):v=encode(v)
        v=str(v)
        return "'"+v if re.match(r'^[\s\x00-\x1f]*[=+@-]',v) or v[:1] in ['\t','\r','\n'] else v
    def make(title,head,rows):
        f=io.StringIO(newline='');w=csv.writer(f);w.writerow(head.split());count=0
        for row in rows:w.writerow([cell(v) for v in row]);count+=1
        return 'tables/'+title+'.csv',f.getvalue().encode('utf-8-sig'),count
    def csv_rows(key,header,ls,keys):
        return make(key,header,([row.get(k,'')for k in keys.split()]for row in ls))
    yield make('01-behaviors','编号 功能 事件 条件 动作 反馈 证据状态 文档归属 归属说明 流程 判断 复查问题',(
        [k,r['feature'],r['event'],r['when'],r['action'],r['outcome'],r['status'],d['classifications'].get(k),s['reverse'].get(k,{}).get('reason'),ix['by_flow'].get(k),ix['by_fact'].get(k),r['open']]for r in d['facts']for k in [r['id']]))
    yield make('02-journeys','流程 名称 当前状态 行为 条件 操作 去向 状态 图上标注',(
        [u['id'],u['title'],e['from'],e['via'],r['when'],r['action'],e['to'],'复核' if not current(s,'flows',u['id'])else r['status'],e.get('label','')] for u in d['flows']for e in u['edges'] for r in [s['facts'][e['via']]]))
    yield make('03-product','章节 页面 功能 序号 类型 规则 依据 待核实',(
        [chapter['title'],group['page'],group['title'],n,point['kind'],point['rule'],point['ids'],point['uncertain']]
        for chapter in guide['reader']['features'] for group in chapter['groups']
        for n,point in enumerate(group['points'],1)))
    if d['documents']:
        yield make('03-requirements','预期 期望结果 原文 条件 汇总 判断 单项结论 行为 依据 验证',(
            [q['id'],q['text'],q['units'],q.get('when',''),d['decisions'][q['id']],r['id'],r['result'],r['facts'],r['reason'],r['probe']]for r in d['checks']for q in [s['expectations'][r['expectation']]]))
    yield make('04-review','编号 来源 建议优先级 分类 主题 已知情况 需要判断 建议验证 行为 流程 条件追踪 负责人 结果',(
       [r['id'],r['origin'],r['priority'],r['category'],r['title'],r['note'],r['question'],r['test'],r['facts'],r['flows'],r['traces'],'','']for r in guide['gaps']))
    yield csv_rows('05-dependencies','引用方 目标 配置 类型 来源 行 插件来源',engine['edges'],'owner dest kind group path line provider')
    yield csv_rows('06-tests','模块 方法 类型 显式忽略 文件 行',engine['tests'],'module method kind ignore path line')
    yield csv_rows('07-signals','文件 行 类别 线索 归类 相交证据',hints(s),'path line kind token group overlap')
    yield csv_rows('08-history','记录 版本 旧编号 事件 原条件 新编号 说明',d['crosswalk'],'id sample previous event when targets reason')
    def inventory():
        for row in d['files_review']:
            f=s['files'][row['id']]
            yield [row['id'],row['label'],row['reason'],f['module'],f['lines'],f['sha256']]
        for k,l in [('unknown','未识别'),('skipped','跳过')]:
            for item in d[k]:yield [item['path'],l,item['reason'],'','','']
    yield make('09-files','相对路径 处置 说明 分组 行数 文件摘要',inventory())
    yield make('10-evidence','类型 记录 文件 起始行 结束行 锚点 片段摘要 状态',(
        [k,r['id'],e['path'],e['start'],e['end'],e.get('needle'),e['hash'],'当前' if current(s,k,r['id']) else '复核']for k in ('facts','checks')for r in d[k] for e in r['evidence']))
    yield csv_rows('11-entrypoints','名称 类型 文件 行 模块 来源 变体',engine['entries'],'symbol kind path line module plane variant')
    yield make('12-reachability','线索 目标 类别 状态 接收位置 可能生产位置 非生产位置 说明 验证 相关追踪',(
        [r['id'],r['target'],r['kind'],r['status'],r['uses'],r['production'],r['nonproduction'],q.get('reason',r['why']),q.get('probe'),r['traces']] for r in reach['candidates']for q in [s['reviews'].get(r['id'],{})]))
    yield make('13-models','编号 名称 上下文 入口 目标 结论 见证路径 阻断原因 含测试路径对照 建议验证',(
        [a['id'],r['title'],r['context'],r['entry'],r['goal'],a['result'],a['path'],a['blocked'],a.get('comparison'),r['probe']]for a in reach['traces']for r in [s['traces'][a['id']]]))
    yield make('14-experiments','编号 标题 环境 操作 观察 适用范围 复算说明 行为 状态',(
        [r['id'],r['title'],r['environment'],r['steps'],r['observed'],r['limits'],r.get('command'),r['facts'],'当前' if current(s,'experiments',r['id'])else '复核']for r in d['experiments']))

def check_rows(s):
    """Re-read cited slices on verified output, even after incremental or legacy imports."""
    cache={};count=0
    for k in ['facts','checks']:
        for key,row in s[k].items():
            if not current(s,k,key):continue
            for e in row['evidence']:
                p=e['path']
                if p not in cache:
                    if len(cache)>=30:cache.clear()
                    cache[p]=read_source(s,p)
                segment='\n'.join(cache[p][e['start']-1:e['end']])
                need(digest(segment.encode())==e['hash'] and e.get('needle','') in segment,'引用已变化 '+key)
                count+=1
    return count

def write_bundle(s,folder,with_docs):
    data,objects=artifacts(s)
    head={'version':s['version'],'snapshot':s['meta']['snapshot'],'seq':s['seq'],
          'files':{},'tables':{},'materials':{},'citations':check_rows(s)}
    def put(name,body):
        f=folder/name
        f.parent.mkdir(exist_ok=True,parents=True)
        if isinstance(body,str):body=body.encode('utf-8')
        with f.open('xb') as file:file.write(body)
        head['files'][name]=digest(body)
    for name,body in objects.items():put(name,body)
    from vector import diagram_svg
    head['diagrams']={}
    for i,graph in enumerate(data['guide']['reader']['diagrams'],1):
        name=f'diagrams/{i:03d}.svg'
        head['diagrams'][graph['id']]=name
        put(name,diagram_svg(graph,'flow',standalone=True))
    for name,body,count in tables(s,data):
        put(name,body);head['tables'][name]=count
    for label,x in [('guide',data['guide']),('engineering',data['engineering']),('reachability',data['reachability']),('experiments',data['experiments'])]:
        put('data/'+label+'.json',encode(x,True))
    put('verify.py',Path(__file__).with_name('verify.py').read_bytes())
    if any(e.get('command','').startswith('python3 controls.py ') for e in data['experiments']):
        put('controls.py',Path(__file__).with_name('controls.py').read_bytes())
    if with_docs:
        for n,(alias,meta) in enumerate(s['docs'].items(),1):
            p=no_link_dirs(s['local']['documents'][alias])
            b=bytes_from(p.parent,Path(p.name))
            need(digest(b)==meta['sha256'],'需求原文发生变化')
            filename='inputs/'+str(n).zfill(2)+'-'+alias+p.suffix
            put(filename,b);head['materials'][alias]=filename
    reading = ['# 交互全图与功能需求', '',
               '[打开离线报告](report.html) 可切换任务和高亮分支。点连线上的条件可查依据。功能表按页面、功能和操作结果组织。',
               '', '- [按功能阅读](product.md)　[查看流程](ux.md)　[全部行为](requirements.md)',
               '- [复核事项](review.md)　[条件与可达性](reachability.md)　[模块](modules.md)　[范围](coverage.md)']
    if s['docs']:
        reading.append('- [原稿核对](audit.md) 包含原文陈述与反向检查。')
    if head['diagrams']:
        from publish import safe
        reading.extend(['','## 可独立打开的矢量图',''])
        reading.extend('- ['+safe(g['title'])+']('+head['diagrams'][g['id']]+')' for g in data['guide']['reader']['diagrams'])
    reading.extend(['', '## 复查与交接', '',
                    '核查表和结构化底稿见 tables、data 与 [review.json](review.json)。审核意见仅在当前页面暂存，离开前请导出。',
                    '在解压目录执行 python3 -B verify.py 核实文件和引用。核验不代表业务通过验收。',
                    '优先在原工作目录续查。换目录时以相同的版本、范围、主题、变体初始化，再用 restore 恢复。'])
    if s['docs']:
        reading.append('恢复核对时需显式传 --compare 和相同代号、相同版本的原稿。validation.json 的 materials 列出随包的副本。')
    reading.append('路径、锚点和批注可能包含内部信息，分享前请审核。')
    put('阅读说明.md','\n'.join(reading)+'\n')
    (folder/'validation.json').write_text(encode(head,True)+'\n',encoding='utf-8')
    return verify(folder)

def deliver(s,out,destination,with_docs=False,pdf="auto"):
    _,dest=check_root_and_output(s['local']['root'],destination)
    need(out!=dest and out not in dest.parents and dest not in out.parents,'交付目录与续查工作目录须分开')
    dest.parent.mkdir(parents=True,exist_ok=True)
    need(not dest.exists() or dest.is_dir() and not any(dest.iterdir()),'请使用新的空交付目录，避免覆盖旧报告或其他文件')
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        folder=Path(temp)/'review';folder.mkdir(mode=0o700)
        verified=write_bundle(s,folder,with_docs)
        from rbm import validate_snapshot
        validate_snapshot(s,out)
        payloads=sorted(f for f in folder.rglob('*') if f.is_file())
        zipname=folder/'review-bundle.zip'
        with zipfile.ZipFile(zipname,'w')as z:
            for path in payloads:
                entry=zipfile.ZipInfo('review/'+path.relative_to(folder).as_posix(),(2020,1,1,0,0,0))
                entry.create_system=3;entry.external_attr=0o100600<<16
                z.writestr(entry,path.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
        with zipfile.ZipFile(zipname)as z:
            need(z.testzip() is None,'归档验证失败')
            need(len(z.namelist())==len(payloads),'归档清单不完整')
        from printing import convert
        prints=convert(folder,Path(s['local']['root']),pdf)
        validate_snapshot(s,out)
        need(not dest.is_symlink(),'交付目录不能是符号链接')
        os.rename(folder,dest)
    return dict(published=True,output=str(dest),file='report.html',archive='review-bundle.zip',verified=verified,**prints)
