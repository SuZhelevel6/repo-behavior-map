"""Portable exports, generated only from saved records. No web requests."""
from pathlib import Path
import re
from urllib.parse import quote
from html import escape
from model import public_data, current, dispositions
from workspace import atomic,encode
ASSETS=Path(__file__).resolve().parents[1]/'assets'

def safe(t):
    s=escape(str(t).replace('\n',' ').replace('\r',' '),quote=False)
    return re.sub(r'([\\`*_{}\[\]()#+!|~$])',r'\\\1',s)

def source(meta,e,active=True):
    label=f"{e['path']}:{e['start']}-{e['end']}"
    if active and meta.get('github'):
        href='https://github.com/{github}/blob/{revision}/'.format(**meta)+quote(e['path'],safe='/')+f"#L{e['start']}-L{e['end']}"
        return '['+safe(label)+']('+href+')'
    return safe(label)+('（待复核）' if not active else '')

def heading(d,name):
    meta=d['meta']
    return ['# '+safe(meta['title'])+' ｜ '+name,'',
            '范围　'+safe(meta['scope'])+'　　主题　'+safe(meta['topic'] or '全部')+'　　变体　'+safe(meta['variant']),'',
            '快照　'+safe(meta['snapshot'][:12])+'　　版本　'+safe(meta['revision'])+'　　批次序号　'+str(d['seq']),'',
            '> '+d['progress']['work_state']+'。仅反映本次登记和核对过的内容。源码、测试断言、实测行为以及原始产品意图需要分别举证。','']

def first(s,d):
    p=d['progress']
    rows=heading(d,'阅读入口')
    rows+=['[打开交互报告](report.html)　 [产品需求文档](product.md)　 [逐条行为](requirements.md)　 [UX 路径](ux.md)　 [流程可达性](reachability.md)　 [遗漏与复核](review.md)　 [模块关系](modules.md)　 [核对与反查](audit.md)　 [工程与证据](coverage.md)　 [结构化记录](review.json)','','## 进度','']
    for label,k in [('源文件','files'),('现状行为','facts'),('文档片段','units'),('预期场景','expectations'),('行为反查','reverse')]:
        if k in ('units','expectations','reverse') and not s['docs']:continue
        section=p[k]
        rows.append('- '+label+'　'+str(section['total'])+'　'+'、'.join(t+' '+str(n) for t,n in section['counts'].items()))
    rows+=['','## 剩余工作','']+['- '+v for v in p['pending']]
    if not p['pending']:rows.append('当前已知记录已处置。仍需注意下列未决问题。')
    for r in d['gaps']:rows.append('- '+safe(r['id'])+'　'+('〔复核〕' if not current(s,'gaps',r['id']) else '')+safe(r['text']))
    rows+=['','## 工程分组','', '| 模块或路径 | 候选文件 | 文本行 | 批次 |','| --- | ---: | ---: | --- |']
    for x in s['inventory']['modules']:
        ids=x['batches']
        label=ids[0]+' 至 '+ids[-1] if len(ids)>1 else (ids[0] if ids else '无')
        rows.append(f"| {safe(x['id'])} | {x['files']} | {x['lines']} | {label} |")
    rows+=['','工程分组取最近的项目清单或目录名。文件数不等于业务覆盖率。','',
           '完整清单见 [inventory.json](inventory.json)。启发式候选行见 [signals.jsonl](signals.jsonl)。源码内容和本机绝对路径不随清单导出。']
    for title,k in [('大文件','large_files'),('未识别类型','unknown'),('跳过或无法读取','skipped')]:
        x=s['inventory'][k]
        if x:
            rows+=['','### '+title+'（'+str(len(x))+' 项，仅预览前 12 项）','']
            rows+=['- '+(safe(v) if isinstance(v,str) else safe(v['path'])+'　'+safe(v['reason'])) for v in x[:12]]
    return rows

def link(k,idx):
    dest={'facts':'requirements','checks':'audit','expectations':'audit','flows':'ux'}[k]
    return '['+safe(idx)+']('+dest+'.md#r-'+quote(idx,safe='.-_')+')'

def record_id(r):return '<a id="r-'+r['id']+'"></a>'

def requirements(s,d):
    rows=heading(d,'从实现还原的现状需求')
    topics={}
    for r in d['facts']:topics.setdefault(r['feature'],[]).append(r)
    if not topics:rows+=['尚未登记行为。文件清单已准备好，下一步从业务入口和结果开始双向分析。']
    for feature,items in topics.items():
        rows+=['## '+safe(feature),'']
        for r in items:
            i=r['id']; active=current(s,'facts',i)
            state=r['status'] if active else '复核'
            rows+=[record_id(r),'### '+safe(i)+'　'+safe(r['event'])+'　〔'+state+'〕','',
                   '- 条件　'+safe(r['when']),'- 动作　'+safe(r['action']),'- 结果　'+safe(r['outcome'])]
            if not active:rows.append('- 旧结论已暂停　'+safe('、'.join(d['stale']['facts/'+i])))
            if r.get('runtime'):rows.append('- 运行依据　'+safe(r['runtime']))
            for lab,kind,neighbors in [('关联行为','facts',r['related']),('核对记录','checks',d['index']['by_fact'].get(i,[])),('UX 路径','flows',d['index']['by_flow'].get(i,[]))]:
                if neighbors:rows.append('- '+lab+'　'+'、'.join(link(kind,j) for j in neighbors))
            if s['docs']:rows.append('- 反查　'+d['classifications'][i]+'　'+safe(s['reverse'].get(i,{}).get('reason','尚未逐项处理')))
            if r['open']:rows.append('- 待查　'+safe('、'.join(r['open'])))
            rows+=['- 证据　'+('　'.join(source(d['meta'],e,active) for e in r['evidence']) or '暂无'),'']
    return rows

def modules(s,d):
    rows=heading(d,'按模块追踪行为和流程')
    mm=d['module_map']
    rows+=['模块按最近的工程清单或目录分组。两个模块共同出现在一项行为或一条路径的代码证据中，不能据此推断编译依赖或调用方向。已过期的记录暂不列入。待核实的行为仍保留状态。','',
           '| 模块 | 文件 | 已查 | 无关 | 待处理 | 行为 | UX 路径 |','| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for r in mm['groups']:
        rows.append('| '+' | '.join([safe(r['id'])]+[str(r[k]) for k in ['files','reviewed','unrelated','pending']]+[str(len(r[k])) for k in ['facts','flows']])+' |')
    for section,kind,title in [('by_fact','facts','同一行为涉及多个模块'),('by_flow','flows','同一路径涉及多个模块')]:
        joint=[(k,v) for k,v in mm[section].items() if len(v)>1]
        rows+=['','## '+title+'　'+str(len(joint)),'']
        for k,paths in joint:
            item=s[kind][k]
            label=item['event']+'　〔'+item['status']+'〕' if kind=='facts' else item['title']
            rows+=['- '+link(kind,k)+'　'+safe(label)+'　｜　'+safe('、'.join(paths))]
        if not joint:rows+=['本次范围内尚未观察到这类记录。']
    rows+=['','## 模块索引','']
    for group in mm['groups']:
        if not group['facts']:continue
        rows+=['### '+safe(group['id']),'']
        by_feature={}
        for i in group['facts']:by_feature.setdefault(s['facts'][i]['feature'],[]).append(i)
        for feature,records in by_feature.items():
            rows.append('- '+safe(feature)+'　'+'、'.join(link('facts',i) for i in records))
        if group['flows']:rows.append('- UX 路径　'+'、'.join(link('flows',i) for i in group['flows']))
        rows+=['']
    return rows

def diagram(flow,s=None):
    labels=dict.fromkeys([flow['start']]+[st for e in flow['edges'] for st in (e['from'],e['to'])])
    ids={s:'N'+str(i) for i,s in enumerate(labels)}
    yield '```mermaid'
    yield 'flowchart TD'
    for state,n in ids.items():
        title=re.sub(r'[^0-9a-zA-Z\u4e00-\u9fa5 ._\\-]',' ',state).strip() or n
        yield f'  {n}["{title}"]'
    for e in flow['edges']:
        txt=s['facts'][e['via']]['event'][:25] if s else ''
        msg=re.sub(r'[^0-9a-zA-Z\u4e00-\u9fa5 ._-]',' ',txt)
        yield f"  {ids[e['from']]} -->|\"{e['via']} {msg}\"| {ids[e['to']]}"
    yield '```'

def action_and_result(r):
    a=r['action']
    return a+('' if a.endswith(('。','！','？','.','!','?')) else '。')+r['outcome']

def journeys(s,d):
    rows=heading(d,'UX 逻辑')
    rows+=['点击流程编号逐步查看，也可按图和转换表核对。模型条件另见[可达性分析](reachability.md)。分支可能并行，不能从连线位置推断实际调度次序。','']
    if d['guide']['cross']:
        rows+=['## 跨功能路径','']+['- '+link('flows',k)+'　'+safe(s['flows'][k]['title']) for k in d['guide']['cross']]+['']
    if d['flows']:rows+=['## 流程目录','']+['- '+link('flows',f['id'])+'　'+safe(f['title'])for f in d['flows']]+['']
    covered=set()
    for f in d['flows']:
        i=f['id']
        rows+=[record_id(f),'## '+safe(i)+'　'+safe(f['title']),'']
        rows+=['[逐步查看](report.html#'+i+')　'+str(len(f['edges']))+' 条转换','']
        if not current(s,'flows',i):rows+=['> 这条路径已失效，下面保留上次记录供复核。','']
        if f.get('description'):rows+=[safe(f['description']),'']
        if len(f['edges'])<=65:rows+=list(diagram(f,s))+['']
        else:rows+=['此流程较大，全图可在交互页查看。这里保留所有转换。','']
        rows+=['| 当前状态 | 事件与条件 | 动作与反馈 | 下一状态 | 依据 |','|---|---|---|---|---|']
        for e in f['edges']:
            k=e['via'];covered.add(k)
            r=s['facts'][k]
            tag='复核' if not current(s,'facts',k) else r['status']
            rows+=['| '+' | '.join([safe(e['from']),safe(r['event']+'，'+r['when']),safe(action_and_result(r)),safe(e['to']),link('facts',k)+' '+tag])+' |']
        rows+=['']
    if len(covered)!=len(s['facts']):rows+=['## 尚未编入显式路径的行为','','这些行为仍可从独立步骤阅读。没有依据时不猜测它们的连接顺序。','']
    for i,r in s['facts'].items():
        if i not in covered:
            prefix='' if current(s,'facts',i) else '〔复核〕'
            rows.append('- '+prefix+link('facts',i)+'　'+safe(' → '.join(r[k] for k in ('event','when','action','outcome'))))
    if not s['facts']:rows+=['还没有分析记录。']
    return rows

def audit(s,d):
    rows=heading(d,'需求核对与文档漏项')
    if not s['docs']:rows+=['本次没有输入需求文档。仅描述实现，不作符合性判定。','']
    else:
        rows+=['## 原文片段的处理情况','']
        for i,x in s['units'].items():
            decision=dispositions(s,'units_review',i)
            rows+=['- '+safe(i)+'　'+decision+'　'+safe(x['text'])+'　'+'、'.join(link('expectations',r) for r in d['index']['by_unit'].get(i,[]))]
        rows+=['','## 按预期逐项核对','']
        for i,r in s['expectations'].items():
            rows += [record_id(r),'### '+safe(i)+'　'+safe(r['text'])+'　〔'+d['decisions'][i]+'〕','','原文　'+safe('、'.join(r['units']))]
            if r.get('when'):rows+=['','条件　'+safe(r['when'])]
            rows+=['']
            for cid in d['index']['by_expected'].get(i,[]):
                c=s['checks'][cid];active=current(s,'checks',cid)
                rows+=[record_id(c),'**'+safe(cid)+'　'+(c['result'] if active else '复核')+'**','','- 判断依据　'+safe(c['reason']),'- 反例或验证方法　'+safe(c['probe'])]
                if c['facts']:rows.append('- 对应行为　'+'、'.join(link('facts',k) for k in c['facts']))
                if c['evidence']:rows.append('- 证据　'+'　'.join(source(d['meta'],e,active) for e in c['evidence']))
                rows+=['']
        rows+=['## 全量反查','','| 行为 | 所属功能 | 触发 | 归类 | 解释 |','|---|---|---|---|---|']
        for i,r in s['facts'].items():
            rows.append('| '+' | '.join([link('facts',i),safe(r['feature']),safe(r['event']),d['classifications'][i],safe(s['reverse'].get(i,{}).get('reason','尚未处理'))])+' |')
    for title,items in [('待复核',[k+'　'+'、'.join(v) for k,v in s['stale'].items()]),('全局缺口',[v['id']+'　'+v['text'] for v in d['gaps']]),('保留的审核意见',[v['target']+'　'+v['author']+'　'+v['text']+'　记录于 '+v['snapshot'][:12] for v in d['notes']])]:
        if items:
            rows+=['','## '+title,'']+['- '+safe(x) for x in items]
    return rows

def artifacts(s):
    import documents
    data=public_data(s)
    payload=encode(data).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026').replace('\u2028','\\u2028').replace('\u2029','\\u2029')
    def get(name):return (ASSETS/name).read_text(encoding='utf-8')
    js="'use strict';\n(()=>{\n"+'\n'.join(get(name) for name in ('report.js','chapter.js','reader.js'))+'})();\n'
    html=get('report.html').replace('%%STYLE%%',get('report.css')).replace('%%APP%%',js).replace('%%PAYLOAD%%',payload)
    objects={
      'inventory.json':encode(dict(s['inventory'],files=list(s['files'].values())),True)+'\n',
      'signals.jsonl':''.join(encode(dict(zip(('path','line','kind','token'),r)))+'\n' for r in s['signals']),
      'review.json':encode(data,True)+'\n',
      'INDEX.md':'\n'.join(first(s,data))+'\n',
      'requirements.md':'\n'.join(requirements(s,data))+'\n',
      'product.md':'\n'.join(documents.product(s,data))+'\n',
      'review.md':'\n'.join(documents.issues(s,data))+'\n',
      'coverage.md':'\n'.join(documents.boundaries(s,data))+'\n',
      'reachability.md':'\n'.join(documents.reach(s,data))+'\n',
      'modules.md':'\n'.join(modules(s,data))+'\n',
      'ux.md':'\n'.join(journeys(s,data))+'\n',
      'audit.md':'\n'.join(audit(s,data))+'\n',
      'report.html':html,
    }
    return data,objects

def publish(s,out):
    data,objects=artifacts(s)
    for name in objects:
        if (out/name).is_symlink() or (out/name).is_dir():raise ValueError('导出目标不安全：'+name)
    for name,content in objects.items():atomic(out/name,content)
    return data
