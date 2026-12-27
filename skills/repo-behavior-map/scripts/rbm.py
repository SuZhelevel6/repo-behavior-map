#!/usr/bin/env python3
"""repo-behavior-map: scoped inventory, resumable review and publication."""
import sys
sys.dont_write_bytecode=True
import argparse, re, json,sqlite3
from pathlib import Path
from sources import (check_root_and_output, inventory_snapshot, parse_doc_args, valid_relative,
                     need,read_source,scan_docs,snapshot)
from model import (VERSION, KIND,MAIN,setup,apply_patch,rescan,progress,
                   current,graph_index,file_id,validate_relations,public_data,
                   dispositions,require_result,obj,text,module_map)
from workspace import read_json,from_file,locked,commit,encode
from publish import publish
from comparison import for_reader,guard

def parse():
    p=argparse.ArgumentParser(prog='rbm',description='从项目行为追溯到需求和交互，或按指定目录做局部核对。')
    p.add_argument('--version',action='version',version=VERSION)
    sub=p.add_subparsers(dest='action',required=True)
    init=sub.add_parser('init',help='建立源码快照。结果保存在仓库外的全新目录。')
    init.add_argument('root');init.add_argument('--out',required=True)
    init.add_argument('--scope',default='.',help='严格目录边界。相对仓库根目录。')
    init.add_argument('--topic',default='',help='业务主题，仍可跨授权范围内的模块查看')
    init.add_argument('--title');init.add_argument('--variant',default='未指定')
    init.add_argument('--github',default='',help='可选，已确认公开的 owner/repo')
    init.add_argument('--batch-size',type=int,default=30)
    def task(action,brief):
        t=sub.add_parser(action,help=brief);t.add_argument('out',help='已有工作目录');return t
    status=task('status','查看底稿进度、待办与版本')
    queue=task('next','分页查看未完成任务、索引线索或已失效结论')
    queue.add_argument('kind',nargs='?',default='files',choices=['files','hints','units','expectations','reverse','stale','gaps','flows','modules','reach','entries','tests','edges','bridges','branches','unlinked','docs','traces','chapters','coverage'])
    queue.add_argument('--all',action='store_true',help='含已处置项')
    queue.add_argument('--path',default='',help='路径或名称包含的文本')
    queue.add_argument('--batch',default='',help='只列这批文件或信号')
    q=task('query','按编号、文本或功能查询。输入精确编号时返回相邻证据。')
    impact=task('impact','改写前列出会要求重新复核的关联记录，不修改状态。')
    impact.add_argument('keys',nargs='+',help='事实、预期、判断、模型或流程编号')
    q.add_argument('key');q.add_argument('--kind',choices=KIND+('units',))
    q.add_argument('--only',action='store_true',help='不返回关联对象')
    r=task('read','只读范围内清单中的源码，附带行号，拒绝快照漂移')
    r.add_argument('path');r.add_argument('--start',type=int,default=1);r.add_argument('--end',type=int)
    imp=task('import-v02','从同版 v0.2 规则文件迁移，保留原 ID 与出处')
    imp.add_argument('file');imp.add_argument('--old-inventory')
    restore=task('restore','在相同输入的新工作区恢复 review.json，核对证据片段摘要')
    restore.add_argument('file')
    restore.add_argument('--supplements',help='可选，迁移同版旧交付包中的 data 子目录，校验章节、缺口和历史编号')
    apply=task('apply','原子提交一个或多个集合的 JSON 增量。用 - 读标准输入。')
    apply.add_argument('file')
    for t in (apply,imp,restore):
        t.add_argument('--dry-run',action='store_true')
        t.add_argument('--defer',action='store_true',help='只保存进度，最后再 render')
    upd=task('refresh','重新盘点同一范围，标出需复查的记录。可补入新文档。')
    for t in (init,upd):
        t.add_argument('--doc',action='append',default=[],help='登记原文 D=path，可重复。只提供文件不启动核对')
        t.add_argument('--revision',default='本地快照，提交未核实' if t is init else None)
    review=task('note','单独追加人工意见，不改变自动判定')
    notes=task('import-notes','只导入离线报告生成的同一快照审核意见')
    notes.add_argument('file')
    review.add_argument('target');review.add_argument('text');review.add_argument('--author',default='审核记录')
    hist=task('history','查看修改日志。指定序号时可查询历史提交内容。')
    hist.add_argument('--seq',type=int)
    check=task('check','检查实时快照、引用和关联。严格模式要求已知清单处理完。')
    check.add_argument('--strict',action='store_true')
    render=task('render','从本地记录重新导出网页、Markdown 和 JSON')
    deliver=task('deliver','生成离线网页、产品需求、UX、复核与可达性文档、CSV、JSON 及完整 ZIP。')
    deliver.add_argument('--to',required=True,help='独立的空目录，不能在源码树内')
    deliver.add_argument('--pdf',choices=('auto','required','off'),default='auto',help='有本机打印引擎时附 PDF，required 要求成功，off 跳过')
    deliver.add_argument('--partial',action='store_true',help='仅在仍有待查项时显式交付阶段结果')
    deliver.add_argument('--with-docs',action='store_true',help='同时打包明确可交付的原始文本材料。仅用于 --compare，默认不附原始文件。')
    snippet=task('excerpt','从已登记的说明中提取指定行，保留原始行号。')
    snippet.add_argument('path');snippet.add_argument('--lines',required=True)
    snippet.add_argument('--to',required=True)
    tracer=task('trace','按 ID 回放条件模型或试算尚未保存的模型')
    tracer.add_argument('id',nargs='?',help='已登记追踪 ID。省略时列全部。')
    tracer.add_argument('--file',help='只读试算一个未保存的 traces 行，支持 -')
    probe=task('probe','标准 SQLite 条件对照，不运行仓库代码')
    from controls import arguments
    arguments(probe)
    probe.add_argument('--record',help='新建实验记录的编号。省略时只预览。')
    probe.add_argument('--facts',nargs='+',help='对应行为编号')
    probe.add_argument('--title')
    for a in (queue,q,hist):
        a.add_argument('--limit',type=int,default=25)
        a.add_argument('--offset',type=int,default=0)
    for a in (init,status,check,upd,apply,imp,restore,review,render,notes,deliver,probe):
        a.add_argument('--json',action='store_true')
    for command in sub.choices.values():
        command.add_argument('--compare',action='store_true',help='仅明确要求时为本次操作启用原稿核对，不继承到下一次调用')
    return p.parse_args()

def report(s,out,mode,extra=None):
    data=progress(s)
    if mode:
        print(encode({'seq':s['seq'],'project':s['meta'],'progress':data,'details':extra or {}},True));return
    print(f"{s['meta']['title']}   批次版本 {s['seq']}   分析范围 {s['meta']['scope']}   {data['work_state']}")
    print('文件 {files[total]} ｜行为 {facts[total]} ｜流程 {flows} ｜原文 {units[total]} ｜预期 {expectations[total]} ｜核对 {checks}'.format(**data))
    for label,k in [('文档核对','expectations'),('行为反查','reverse')]:
        if data[k]['total']:print(label+'　'+'　'.join(f'{k2} {n}' for k2,n in data[k]['counts'].items()))
    if data['pending']:print('未结　'+'，'.join(data['pending']))
    print('待查事实',data['facts']['counts'].get('待核实',0),'｜记录的全局缺口',data['gaps'])
    print('可达性线索 {candidates} ｜待检查 {open} ｜追踪模型 {models}'.format(**data['reach']))
    if extra:print(encode(extra))
    print('工作目录',str(out))

def page(a,items):
    need(1<=a.limit<=2000 and a.offset>=0,'limit 取 1 至 2000，offset 不能为负')
    print(encode({'total':len(items),'offset':a.offset,'items':items[a.offset:a.offset+a.limit]},True))

def tasks(s,a):
    kind=a.kind;g=graph_index(s)
    if kind=='branches':
        from reading import branch_review
        yield from (r for r in branch_review(s) if a.path.casefold() in encode(r).casefold())
    elif kind in ('files','hints'):
        def accept(p):
            return (not a.batch or s['files'][p]['batch']==a.batch) and a.path.lower() in p.lower()
        if kind=='files':
            for p,f in s['files'].items():
                label=dispositions(s,'files_review',p)
                if accept(p) and (a.all or label not in ('已查','无关')):
                    yield dict(path=p,lines=f['lines'],batch=f['batch'],language=f['language'],label=label)
        else:
            from collections import defaultdict
            ranges=defaultdict(list)
            for k,r in s['facts'].items():
                if current(s,'facts',k):
                    for e in r['evidence']:ranges[e['path']].append((e['start'],e['end'],k))
            for p,line,typ,token in s['signals']:
                if not accept(p):continue
                hits=[k for l,h,k in ranges[p] if l<=line<=h]
                if not hits or a.all:yield dict(path=p,line=line,type=typ,token=token,overlap=hits)
    elif kind in ('entries','tests','edges','docs','reach','traces','chapters','unlinked','bridges','coverage'):
        from paths import correlate
        from edition import bridges,hints
        if kind in ('entries','tests','edges','docs'):rows=s['discovery'][kind]
        elif kind=='reach':
            rows=(r for r in correlate(s)['candidates'] if a.all or r['status'] in ('待检查','复核'))
        elif kind=='traces':rows=correlate(s)['traces']
        elif kind=='bridges':rows=bridges(s)
        elif kind=='coverage':rows=(q for q in hints(s) if a.all or q['group']=='待反查入口与结果')
        elif kind=='chapters':rows=public_data(s)['guide']['chapters']
        else:
            linked={e['via'] for i,f in s['flows'].items() if current(s,'flows',i) for e in f['edges']}
            rows=(r if a.all else {k:r[k]for k in ('id','feature','event','status')} for i,r in s['facts'].items() if i not in linked)
        for item in rows:
            if a.path.casefold() in encode(item).casefold():yield item
    elif kind=='modules':
        yield from (r for r in module_map(s)['groups'] if a.path.lower() in r['id'].lower())
    elif kind=='stale':
        for ref,reasons in s['stale'].items():
            if a.path in ref:yield dict(record=ref,reasons=reasons)
    elif kind in ('gaps','flows'):
        yield from (r for r in s[kind].values() if a.path in encode(r))
    else:
        for i,row in s[{'units':'units','expectations':'expectations','reverse':'facts'}[kind]].items():
            if a.path not in encode(row):continue
            if kind=='units':
                label=dispositions(s,'units_review',i)
                done=label in ('已拆','背景','重复')
                linked=g['by_unit'].get(i,[])
            elif kind=='expectations':
                label=require_result(s,g,i);done=label=='符合';linked=g['by_expected'].get(i,[])
            else:
                if not s['docs']:continue
                label=dispositions(s,'reverse',i)
                done=label in ('已写','不同','未写','部分','界外')
                linked=g['by_fact'].get(i,[])
            if a.all or not done:yield dict(**row,disposition=label,linked=linked)

def query(s,a):
    if a.kind is None or a.kind=='reviews':
        for spec in s['discovery']['risks']:
            if spec['id']==a.key:yield {'kind':'reach','record':spec}
    sections=(a.kind,) if a.kind else MAIN+('units','reverse','units_review','files_review')
    exact=[(k,a.key) for k in sections if a.key in s[k]]
    if exact:
        result=list(exact);g=graph_index(s)
        if not a.only:
            for k,i in exact:
                row=s[k][i]
                if k in ['facts','reverse']:
                    result.extend([('facts',i),('reverse',i)])
                    result.extend(('checks',r) for r in g['by_fact'][i])
                    result.extend(('flows',r) for r in g['by_flow'][i])
                    result.extend(('facts',r) for r in g['neighbors'][i])
                if k=='expectations':
                    result.extend(('checks',r) for r in g['by_expected'][i])
                    result.extend(('units',r) for r in row['units'])
                if k in ('units','units_review'):
                    result.extend([('units',i),('units_review',i)])
                    result.extend(('expectations',r) for r in g['by_unit'][i])
                if k=='flows':result.extend(('facts',r['via']) for r in row['edges'])
                from records import dependencies
                if k in ('traces','reviews','crosswalk','chapters','experiments','gaps'):
                    result.extend(dependencies(k,row))
                    if k=='traces':
                        from paths import solve
                        yield {'kind':'result','record':solve(s,row)}
                if k=='facts':
                    for cat in ('traces','reviews','crosswalk','chapters','experiments','gaps'):
                        result.extend((cat,j)for j,aux in s[cat].items() if ('facts',i) in dependencies(cat,aux))
            for k,i in list(result):
                if k=='checks':
                    result.append(('expectations',s[k][i]['expectation']))
                    result.extend(('facts',f) for f in s[k][i]['facts'])
            for k,i in list(result):
                if k=='expectations':result.extend(('units',r) for r in s[k][i]['units'])
        result=list(dict.fromkeys(result))
    else:
        q=a.key.casefold()
        result=[(k,i) for k in sections for i,v in s[k].items() if q in encode(v).casefold()]
    for k,i in result:
        if i in s[k]:
            yield {'kind':k,'stale':s['stale'].get(k+'/'+i,[]),'record':s[k][i],'notes':[n for n in s['notes'] if n['target']==i]}

def migrate(s,a):
    original=from_file(a.file)
    obj(original,'旧版')
    need(not s['facts'],'请在新工作区迁移，防止重复写入')
    need(original.get('scope')==s['meta']['scope'],'旧报告分析范围不同')
    invfile=Path(a.old_inventory) if a.old_inventory else Path(a.file).with_name('inventory.json')
    previous=from_file(invfile)
    need(previous.get('scope')==s['meta']['scope'],'旧清单和当前范围不一致')
    before={r['path']:r['sha256'] for r in previous['files']}
    now={p:r['sha256'] for p,r in s['files'].items()}
    need(not set(before)-set(now) and all(now[k]==v for k,v in before.items()),'旧版文件丢失或内容不一致，请按当前快照重新取证')
    from sources import valid_relative
    need(all(Path(s['meta']['scope']) in valid_relative(p).parents for p in before),'旧清单越界')
    for f in original['rules']:
        for e in f['evidence']:need(e['path'] in before,'引用不属于旧清单')
    return {'memo':'迁移 v0.2 的事实，未自动核对需求','facts':original['rules'],
            'gaps':[dict(id='LEGACY-'+str(i),text=t) for i,t in enumerate(original.get('gaps',[]),1)]}

def scan_existing(s,out,docs=None,collect=True):
    root=Path(s['local']['root'])
    meta=s['meta']
    new=inventory_snapshot(root,out,meta['scope'],docs if docs is not None else s['local']['documents'],s['inventory']['batch_size'],collect)
    return new

def validate_snapshot(s,out):
    now=scan_existing(s,out,collect=False)
    need(snapshot(s['meta'],now['files'],now['docs'])==s['meta']['snapshot'],'输入文件已变化，请先运行 refresh，不能延用旧结论')
    for k in ('skipped','unknown'):
        need(now['inventory'][k]==s['inventory'][k],'文件清单发生变化，请先运行 refresh')

def run(a):
    def view(state):
        return for_reader(state, a.compare)
    if getattr(a,'with_docs',False):
        need(a.compare,'--with-docs 只能用于明确要求的 --compare 交付')
    if a.action=='init':
        root,out=check_root_and_output(a.root,a.out)
        scope=str(valid_relative(a.scope))
        docs=parse_doc_args(a.doc)
        need(not a.compare or docs,'核对需要 --doc 关联原文')
        scanned=inventory_snapshot(root,out,scope,docs,a.batch_size)
        s=setup(a.title or root.name,root,scope,a.topic,a.variant,a.revision,a.github,docs,scanned)
        with locked(out,True) as (d,con,_):
            commit(con,s,'创建快照',[],{'scope':scope,'snapshot':s['meta']['snapshot']})
            publish(view(s),d)
            report(view(s),d,a.json)
        return 0
    with locked(a.out) as (out,con,s):
        if a.compare and a.action!='refresh':
            need(s['docs'],'没有已登记的核对原稿，请先用 refresh --compare --doc 关联')
        if a.action in ('check','render','deliver','query','next','impact','trace','read','status'):
            s=view(s)
        loc=s['local'];meta=s['meta']
        if a.action=='status':
            report(s,out,a.json);return 0
        if a.action=='next':
            page(a,list(tasks(s,a)));return 0
        if a.action=='query':
            page(a,list(query(s,a)));return 0
        if a.action=='impact':
            from model import graph_index,propagate
            from records import invalidate
            from collections import defaultdict
            changed=defaultdict(set)
            for i in a.keys:
                kind=next((k for k in MAIN if i in s[k]),None)
                need(kind,'未知记录 '+i)
                changed[kind].add(i)
            old=set(s['stale'])
            propagate(s,graph_index(s),changed);invalidate(s,changed)
            print(encode(dict(base=s['seq'],if_changed=a.keys,additional_review={k:r for k,r in s['stale'].items() if k not in old},previously_stale=sorted(old)),True))
            return 0
        if a.action=='history':
            if a.seq is not None:
                row=con.execute('SELECT seq,time,memo,edits,payload FROM events WHERE seq=?',(a.seq,)).fetchone()
                need(row,'无此序号')
                print(encode({'seq':row[0],'time':row[1],'memo':row[2],'records':read_json(row[3]),'patch':read_json(row[4])},True))
            else:page(a,[dict(seq=r[0],time=r[1],memo=r[2]) for r in con.execute('SELECT seq,time,memo FROM events ORDER BY seq DESC')])
            return 0
        if a.action=='read':
            f=file_id(s,a.path)
            lines=read_source(s,f)
            end=min(a.end if a.end is not None else a.start+149,len(lines))
            need(1<=a.start<=end<=len(lines) and end-a.start<600,'单次读取范围必须在文件内部且不超过 600 行')
            print(f)
            for i in range(a.start-1,end):print(str(i+1)+'\t'+lines[i])
            return 0
        if a.action=='refresh':
            docs=parse_doc_args(a.doc,loc['documents'])
            before=s['meta']['snapshot']
            need(not a.compare or docs,'核对需要 --doc 关联原文')
            if a.compare or a.doc:
                now=scan_existing(s,out,docs)
            else:
                # Refresh implementation evidence without reopening private comparison inputs.
                now=scan_existing(s,out,{})
                now.update(docs=s['docs'],units=s['units'])
            updated=(s['inventory']!=now['inventory'] or s['signals']!=now['signals'] or s['discovery']!=now['discovery'])
            diff=rescan(s,now,docs,a.revision)
            validate_relations(s)
            if before!=s['meta']['snapshot'] or a.doc or a.revision or updated:
                commit(con,s,'刷新快照',list(s['stale']),diff)
            publish(view(s),out);report(view(s),out,a.json,{k:len(v) for k,v in diff.items() if k!='units' or a.compare});return 0
        if a.action=='probe':
            from controls import run_probe
            validate_snapshot(view(s),out)
            exp=run_probe(s,a)
            if not a.record:
                print(encode(exp,True));return 0
            need(a.record not in s['experiments'],'实验编号已使用，请为新实验另分配编号')
            packet={'memo':'保存本地条件对照','experiments':[exp]}
            memo,events=apply_patch(s,packet)
            commit(con,s,memo,events,packet);publish(view(s),out)
            report(view(s),out,a.json,exp);return 0
        if a.action=='trace':
            from paths import solve
            validate_snapshot(s,out)
            if a.file:
                need(not a.id,'请仅指定已登记 ID 或 --file')
                row=from_file(a.file)
                apply_patch(s,{'traces':[row],'base':s['seq']})
                selected=[s['traces'][row['id']]]
            elif a.id:
                need(a.id in s['traces'],'未找到追踪编号')
                selected=[s['traces'][a.id]]
            else:selected=list(s['traces'].values())
            print(encode([solve(s,r)for r in selected],True));return 0
        if a.action=='excerpt':
            from delivery import excerpt
            excerpt(s,out,a.path,a.lines,a.to);return 0
        if a.action in ('render','check','deliver'):
            validate_snapshot(s,out)
            validate_relations(s)
            if a.action=='deliver':
                from delivery import deliver
                todo=progress(s)['pending']
                if todo and not a.partial:
                    report(s,out,a.json,{'published':False})
                    return 3
                publish(s,out)
                extra=deliver(s,out,a.to,a.with_docs,a.pdf)
                report(s,out,a.json,extra)
                if not a.json:print('已生成',extra['output'])
                return 0
            if a.action=='render':publish(s,out)
            report(s,out,a.json)
            return 3 if a.action=='check' and a.strict and progress(s)['pending'] else 0
        if a.action=='note':packet={'notes':[{'target':a.target,'text':a.text,'author':a.author}],'memo':'追加批注'}
        elif a.action=='import-notes':
            packet=from_file(a.file)
            obj(packet,'审核意见','memo snapshot notes')
            need('snapshot' in packet and 'notes' in packet,'请导入网页导出的完整意见文件')
        elif a.action=='import-v02':packet=migrate(s,a)
        else:packet=from_file(a.file)
        guard(packet,s,a.compare)
        if a.compare:
            docs,_=scan_docs(loc['documents'],Path(loc['root']),meta['scope'],out)
            need(docs==s['docs'],'原文已变，请先 refresh --compare')
        elif a.action=='restore':
            need(not s['docs'],'请使用不带原稿的新工作区恢复普通报告')
        if a.action=='restore':
            from handoff import restore
            original_version=packet.get('version') if isinstance(packet,dict) else None
            memo,events,packet=restore(s,packet)
            if a.supplements:
                from handoff import supplements
                need(original_version=='0.4.0','旧版增补仅用于 v0.4.0')
                supplement=supplements(s,a.supplements)
                _,more=apply_patch(s,supplement)
                events.extend(more)
                packet['supplements']=supplement
        else:
            if not a.compare and s['docs'] and isinstance(packet,dict) and 'snapshot' in packet:
                need(packet['snapshot']==view(s)['meta']['snapshot'],'提交来源与当前分析快照不一致')
                packet=dict(packet,snapshot=meta['snapshot'])
            memo,events=apply_patch(s,packet,note_snapshot=view(s)['meta']['snapshot'])
        dry=getattr(a,'dry_run',False)
        if not getattr(a,'defer',False):validate_snapshot(view(s),out)
        if not dry and events:commit(con,s,memo,events,packet)
        if not dry and not getattr(a,'defer',False):publish(view(s),out)
        report(view(s),out,a.json,dict(modified=len(events),dry_run=dry))
        return 0

if __name__=='__main__':
    try:sys.exit(run(parse()))
    except (OSError,ValueError,KeyError,TypeError,IndexError,OverflowError,RecursionError,sqlite3.Error) as err:
        print('操作失败，'+str(err),file=sys.stderr);sys.exit(2)
