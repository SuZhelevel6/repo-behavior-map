"""Derived reading edition. Raw detail files remain available with their original IDs."""
from pathlib import Path
from edition import brief,unique,active
from paths import display
from urllib.parse import quote

def viewer(k,label=None):
    from publish import safe
    return '['+safe(label or k)+'](report.html#'+quote(k,safe='.-_:')+')'
def source_row(s,q):
    from publish import source
    return source(s['meta'],dict(path=q['path'],start=q['line'],end=q['line']))
def many(seq):return '、'.join(viewer(i) for i in seq)
def product(s,d):
    from publish import heading,safe,link,source
    guide=d['guide'];chs=guide['chapters']
    rows=heading(d,'产品需求文档')
    rows+=['[交互导览](report.html)　[全部行为与依据](requirements.md)　[UX 路径](ux.md)　[复核清单](review.md)　[流程可达性](reachability.md)','',
           f"共 {len(chs)} 章、{guide['primary_rules']} 组规则，{len(d['facts'])} 条行为中 {guide['linked']} 条在当前流程内。以下描述已登记的实现。原始产品意图需要单独举证。",'']
    if not chs:rows+=['暂时没有可用的新行为。先检查文件入口、过期记录和证据。','']
    if d['stale']:rows+=['> 有过期记录。正式复核前，以下按当前有效行为重排。请同时查看[待办](INDEX.md)。','']
    for i,c in enumerate(chs,1):
        rows+=['- ['+str(i)+'　'+safe(c['title'])+'](#c-'+str(i)+')　'+str(len(c['facts']))+' 条行为']
    for i,c in enumerate(chs,1):
        rows+=['','<a id="c-'+str(i)+'"></a>','## '+str(i)+'　'+safe(c['title']),'',safe(c['intro']),'']
        if c['focus']:rows+=[safe(c['focus']),'']
        rows+=['| 操作与场景 | 行为、条件和例外 | 编号 | 代码起点 |','| --- | --- | --- | --- |']
        covered=set()
        for rule in c['rows']:
            covered.update(rule['ids'])
            ids=rule['ids']
            e=next((e for k in ids for e in s['facts'][k]['evidence']),None)
            pending=any(s['facts'][i]['status']=='待核实' for i in ids)
            rows+=['| '+' | '.join([safe(rule['title']),('〔含待验〕'if pending else '')+safe(rule['rule']),many(ids),source(s['meta'],e) if e else '待核实'])+' |']
        rest=[k for k in c['facts'] if k not in covered]
        if rest:
            rows+=['','### 补充行为','']
            for key in rest:
                f=s['facts'][key]
                rows+=['- '+link('facts',key)+'　〔'+f['status']+'〕'+safe(f['event']+' · '+f['when']+' → '+f['outcome'])]
        rows+=['','**走查建议**　'+safe(c['walk'])]
        if c['flows']:rows+=['','[关联流程](ux.md)　'+many(c['flows'])]
        if c['gaps']:rows+=['','[需复核](review.md)　'+many(c['gaps'])]
    if guide['isolated']:rows+=['','## 尚未连到多步路径的行为','',many(guide['isolated'])]
    return rows

def issues(s,d):
    from publish import heading,safe,link,source
    rows=heading(d,'遗漏与复核清单')
    active_g=d['guide']['gaps']
    registered=sum(g['origin']=='登记' for g in active_g)
    rows+=[f"已登记 {registered} 项，另有 {len(active_g)-registered} 条自动汇集的关联提示。",'']
    rows+=['[交互检查](report.html#risks)　[原文对照](audit.md)　[可达性](reachability.md)　[全部依据](requirements.md)','',
           '按用户或维护者需要核对的场景列出。自动整理的候选、人工或模型已检查的结论和实际执行的对照分开标注。优先顺序供审阅参考。','']
    if d['documents']:
        for label,key in [('原文陈述','expectations'),('实现反查','reverse')]:
            rows+=['- '+label+'　'+'、'.join(k+' '+str(n)for k,n in d['progress'][key]['counts'].items())]
        rows+=['','未写只针对导入的原文，不能据此判定缺陷。不同判断可以引用同一行为。','']
    else:rows+=['没有导入验收原文，不评定需求符合性。','']
    if not active_g:rows+=['目前未登记额外问题，请结合未识别文件、运行条件和查找范围判断。']
    for no,g in enumerate(active_g,1):
        rows+=['','## '+str(no)+'　'+safe(g['title']),'','**'+safe(g['priority']+' · '+g['category'])+'**　'+viewer(g['id'])+'　'+safe(g['origin']),'',safe(g['note']),'',
               '**需要判断**　'+safe(g['question']),'','**验证方法**　'+safe(g['test'])]
        if g['facts']:rows+=['','依据　'+many(g['facts'])]
        if g['flows']:rows+=['','关联路径　'+many(g['flows'])]
        if g['traces']:rows+=['','条件追踪　'+many(g['traces'])]
        if g['signal']:rows+=['','原始线索　'+viewer(g['signal'])]
    rows+=['','## 证据边界','']
    for f in d['facts']:
        if f['open']:
            rows+=['- '+link('facts',f['id'])+'　'+safe('、'.join(f['open']))]
    if d['experiments']:
        rows+=['','## 实验与适用范围','']
        for x in d['experiments']:
            rows+=['### '+safe(x['title'])+('' if active(d,'experiments',x) else '〔复核〕'),'']
            for k,lab in [('environment','环境'),('steps','操作'),('observed','观察'),('limits','局限'),('command','随附复算说明')]:
                if k in x:rows+=[lab+'　'+safe(x[k]),'']
            rows+=['对应行为　'+many(x['facts']),'']
    return rows

def reach(s,d):
    from publish import heading,safe,link
    a=d['reachability']
    rows=heading(d,'流程可达性')
    rows+=['[可交互追踪](report.html#reach)　[复核清单](review.md)　[UX 路径](ux.md)','',
           '从真实入口追踪状态，再从页面、事件接收端和测试反查来源。未找到生产者只是一条线索。模型的结论仅适用于登记的入口、变体、条件和边，不能替代设备或服务验收。','',
           '## 条件追踪','']
    if not a['traces']:rows+=['尚未提交可计算的条件模型。下方仅列静态扫描线索，不能据此断言走不到。','']
    for hit in a['traces']:
        i=hit['id'];t=s['traces'][i]
        rows+=['<a id="r-'+i+'"></a>','### '+viewer(i)+'　'+safe(t['title'])+'　〔'+hit['result']+'〕','',
               '入口　'+viewer(t['entry'])+'　'+safe(t['start'])+' → '+safe(t['goal']),'',
               '适用条件　'+safe(t['context'])+'　'+safe(display(t['initial'])),'',safe(hit['reason']),'']
        if hit['path']:
            rows+=['见证路径　'+' → '.join(viewer(z['via'])+('（'+safe(z['note'])+'）' if z['note'] else '') for z in hit['path']),'']
        if hit.get('comparison'):
            alt=hit['comparison']
            rows+=['非生产对照　允许测试或预览注入后，'+alt['result']+'。','']
            if alt['path']:rows+=[' → '.join(viewer(z['via'])+('（替代步骤）' if z.get('substitute') else '') for z in alt['path']),'']
        if hit['blocked']:
            for block in hit['blocked']:
                edge=t['edges'][block['edge']-1]
                rows+=['- '+viewer(edge['via'])+'　'+safe(edge['from']+' → '+edge['to'])+'　〔'+block['kind']+'〕'+safe(block['reason'])]
            if hit['omitted']:rows+=['- 另有 '+str(hit['omitted'])+' 处阻断未展开。']
        rows+=['','建议验证　'+safe(t['probe']),'','| 来源 | 当前 | 行为 | 前提 | 写入 | 去向 | 说明 |','| --- | --- | --- | --- | --- | --- | --- |']
        for e in t['edges']:
            rows+=['| '+' | '.join([e['role'],safe(e['from']),link('facts',e['via']),safe(display(e['guard']) or '任意'),safe(display(e['set']) or '不变'),safe(e['to']),safe(e.get('note',''))])+' |']
        rows+=['']
    rows+=['## 实现反查','']
    if not a['candidates']:rows+=['未匹配已支持的词法模式。仍需按技术栈手工追踪生产入口、状态更新及交接。']
    for r in a['candidates']:
        rows+=['### '+viewer(r['id'])+'　'+safe(r['target'])+'　〔'+r['status']+'〕','',r['kind']+'　'+safe(r['why']),'']
        for k,lab in [('uses','消费或条件'),('production','可能的生产来源'),('nonproduction','测试、预览或装置')]:
            if r[k]:rows+=['- '+lab+'　'+'、'.join(source_row(s,e) for e in r[k])]
        if r['traces']:rows+=['- 关联模型　'+many(r['traces'])]
        review=s['reviews'].get(r['id'])
        if review:
            rows+=['- '+('先前意见（已过期）'if r['status']=='复核' else '复核判断')+'　'+safe(review['reason'])+'　'+many(review['facts']),'- 验证　'+safe(review['probe'])]
        rows+=['']
    return rows

def boundaries(s,d):
    from publish import heading,safe
    x=d['engineering'];g=d['guide'];c=d['source_summary']
    rows=heading(d,'证据与范围')
    rows+=[f"盘点 {c['files']} 个候选文件、{c['lines']} 行、{c['modules']} 个工程分组。逐项处置情况见 [INDEX](INDEX.md)。本清单按扫描边界计数，跳过一整个目录只记一项。",'',
           f"共 {len(d['facts'])} 个行为、{len(d['flows'])} 条流程。当前图中有 {g['branches']} 条转换，关联 {g['linked']} 个行为。所有行为和额外核对共引用 {g['evidence']} 处坐标。",'',
           f"识别到 {len(x['tests'])} 个测试或基准定义、{len(x['entries'])} 个可能的入口或声明、{len(x['edges'])} 条工程依赖配置或引用线索。定义存在与实际执行结果分开记录。",'',
           '## 词法线索','', '位置相交不证明含义一致。只把未重合的线索用作复查方向。','']
    for k,n in g['signals'].items():rows+=['- '+k+'　'+str(n)]
    rows+=['','## 工程依赖','', '静态解析可见的工程引用。约定插件按命名对应推断，导入边按本地包名匹配。未运行构建，动态声明及传递依赖需要另查。','']
    rows+=['仅统计两端都在扫描范围内的模块。目录之外的依赖没有纳入比较。0 项不代表没有外部引用。','']
    if x['edges']:
        rows+=['| 使用方 | 目标 | 配置 | 声明 | 约定插件 |','| --- | --- | --- | --- | --- |']
        for e in x['edges']:rows+=['| '+' | '.join([safe(e['owner']),safe(e['dest']),safe(e['kind']),source_row(s,e),source_row(s,e['provider']) if 'provider'in e else ''])+' |']
    else:rows+=['未提取到已知形式的跨工程引用，见 [模块与行为的共同证据](modules.md)。']
    if x['readme']:
        rows+=['','## 可比较的 README 依赖图','', '按声明对照 api、implementation 和 testedApks 的直接出边。','']
        for r in x['readme']:
            if r.get('internal')==0:rows+=['- '+safe(r['module'])+'　没有范围内可比较的直接依赖。']
            else:rows+=['- '+safe(r['module'])+'　仅声明 '+str(len(r['code_only']))+'　仅文档 '+str(len(r['doc_only']))]
    if x['problems'] or x['unresolved']:
        rows+=['','## 未解析内容','']+['- '+safe(v['path']+'　'+v['reason']) for v in x['problems']+x['unresolved']]
    if d['crosswalk']:
        rows+=['','## 历史映射','']
        for r in d['crosswalk']:
            rows+=['- '+safe(r['sample']+' / '+r['previous']+'　'+r['event'])+' → '+(many(r['targets'])or safe(r['reason']))+('' if active(d,'crosswalk',r) else '〔复核〕')]
    return rows
