"""Extended review records. Derived conclusions are recomputed, not imported as assertions."""
from collections import defaultdict
from paths import clean_trace, trace_ids, solve, is_source
from sources import need

EXTRA=('traces','reviews','chapters','crosswalk','experiments')
KEYS={
 'chapters':'id title intro focus rows facts flows gaps walk',
 'gaps':'id text title priority category question test facts flows traces',
 'crosswalk':'id sample previous event when targets reason',
 'experiments':'id title environment steps observed limits facts command',
 'traces':'id title context entry start goal initial edges probe signal',
 'reviews':'id verdict reason probe facts trace'
}
REQUIRED={
 'chapters':'title',
 'gaps':'text',
 'crosswalk':'sample previous event',
 'experiments':'title environment steps observed limits',
 'traces':'title',
 'reviews':'reason probe'
}
def normalize(category,r,where):
    from model import text,ids,arr,obj,among,ident
    if category=='traces':return clean_trace(r,where)
    if category=='chapters':
        for key in ('intro','focus','walk'):
            if key in r:r[key]=text(r[key],where+'.'+key)
        rows=arr(r.get('rows',[]),where+'.rows')
        for item in rows:
            obj(item,where+'.rows','page title kind rule ids')
            for key in ('page','kind'):
                if key in item:item[key]=text(item[key],where+'.rows.'+key,100)
            for k in ('title','rule'):item[k]=text(item.get(k),where+'.rows.'+k)
            ids(item,'ids',where)
            need(item.get('ids'),where+' 每条规则需关联行为')
        r['rows']=rows
        r['facts']=list(dict.fromkeys(ids(r,'facts',where)+[k for x in rows for k in x['ids']]))
        need(r['facts'],where+' 本章需要关联行为')
        for k in ('flows','gaps'):r[k]=ids(r,k,where)
    elif category=='gaps':
        for k in ('title','category','question','test'):
            if k in r:r[k]=text(r[k],where+'.'+k)
        if 'priority'in r:among(r['priority'],('优先复核','补测','补写规则','一般'),where+'.priority')
        for k in ('facts','flows','traces'):
            if k in r:r[k]=ids(r,k,where)
    elif category=='crosswalk':
        r['targets']=ids(r,'targets',where)
        for k in ('when','reason'):
            if k in r:r[k]=text(r[k],where+'.'+k)
        need(r['targets'] or 'reason' in r,where+' 无对应关系时必须说明原因')
    elif category=='experiments':
        r['facts']=ids(r,'facts',where)
        need(r['facts'],where+' 必须有对照的行为')
        if 'command' in r:r['command']=text(r['command'],where+'.command',800)
    elif category=='reviews':
        among(r.get('verdict'),('已连通','限定阻断','待验证','仅非生产路径','已定位','未实现','误报','界外'),where+'.verdict')
        r['facts']=ids(r,'facts',where)
        if 'trace'in r:ident(r['trace'],where+'.trace')
        need(r['facts'] or r['verdict'] in ('误报','界外'),where+' 需要关联取证事实')
    return r

def dependencies(kind,row):
    for category in ('facts','flows','traces','gaps'):
        for i in row.get(category,[]):yield category,i
    if kind=='traces':
        for i in trace_ids(row):yield 'facts',i
    if kind=='crosswalk':
        for i in row['targets']:yield 'facts',i
    if kind=='reviews' and row.get('trace'):yield 'traces',row['trace']

def invalidate(s,changed):
    from model import mark
    old=set(s['stale'])
    touched=set(old)|{k+'/'+i for k,items in changed.items() for i in items}
    for kind in ('traces','reviews','crosswalk','experiments','gaps','chapters'):
        for i,row in s[kind].items():
            impact=sorted({k+'/'+j for k,j in dependencies(kind,row)} & touched)
            if impact:
                mark(s,kind,i,'关联记录有变化 '+'、'.join(impact[:6]))
                touched.add(kind+'/'+i)

def change_input(s,scanned,codes,units):
    from model import mark
    if not codes and not units:return
    if codes:
        now={x['id']:x for x in scanned['discovery']['risks']}
        before={x['id']:x for x in s['discovery']['risks']}
        for i in s['reviews']:
            if now.get(i)!=before.get(i):mark(s,'reviews',i,'静态来源已变化或候选消失，请重新核对或归档。')
        for kind in ('traces','experiments'):
            for i in s[kind]:mark(s,kind,i,'源码有变化，复核条件、替代入口或对照环境。')
        for i in s['reviews']:
            if s['reviews'][i]['verdict'] not in ('界外','误报'):mark(s,'reviews',i,'检查是否出现新入口。')
    if units:
        for i in s['gaps']:mark(s,'gaps',i,'原文有变动，复核缺口的验收要求。')
    invalidate(s,{})

def validate(s):
    from model import current
    risks={r['id']:r for r in s['discovery']['risks']}
    for category in (*EXTRA,'gaps'):
        for i,r in s[category].items():
            active=current(s,category,i)
            for k,j in dependencies(category,r):
                need(j in s[k],f'{i} 找不到引用 {k}/{j}')
                if active:need(current(s,k,j),f'{i} 引用的 {k}/{j} 仍待复核')
            if not active:continue
            if category=='traces' and 'signal'in r:
                need(r['signal'] in risks,i+' 引用的线索不存在或已消失')
            if category=='reviews':
                need(i in risks,'未知候选 '+i)
                verdict=r['verdict']
                if verdict in ('限定阻断','已连通','仅非生产路径'):
                    need('trace'in r and s['traces'][r['trace']].get('signal')==i,i+' 须绑定同一信号的条件追踪')
                    trace=s['traces'][r['trace']]
                    target={'已连通':'模型可达'}.get(verdict,verdict)
                    verdicts=solve(s,trace)
                    need(target in (verdicts['result'],verdicts.get('production_result')),i+' 计算结果不支持该判定')
                    need(set(trace_ids(trace)) & set(r['facts']),i+' 追踪与复核应有共同的事实')
                if verdict in ('已连通','限定阻断','已定位','未实现'):
                    need(any(is_source(s,s['facts'][k]) and s['facts'][k]['status']!='待核实' for k in r['facts']),i+' 需要可确认的生产代码依据')
                if verdict not in ('界外','误报'):
                    coords=risks[i]['uses']
                    need(any(e['path']==c['path'] and e['start']<=c['line']<=e['end'] for j in r['facts'] for e in s['facts'][j]['evidence'] for c in coords),i+' 需要至少一条事实引用该候选行')
