"""Evidence-backed path replay with finite, typed equality guards.
Every result is relative to the given entry, variant, and submitted edges.
"""
import re,json
from collections import defaultdict,deque
from sources import need
from reach_scan import plane

def values(v,at):
    from model import text,obj
    obj(v,at)
    need(len(v)<=32,at+' 单步条件超过 32 个，请拆分场景')
    for k,x in v.items():
        text(k,at,72)
        need(type(x) in (bool,int,str),at+' 只允许字符串、布尔值或整数。未知时省略该键。')
        if isinstance(x,str):text(x,at,120)
    return v

def clean_trace(row,where):
    from model import text,ident,obj,arr
    ident(row.get('entry'),where+'.entry')
    for k in ('start','goal'):row[k]=text(row.get(k),where+'.'+k,120)
    need(row['start']!=row['goal'],where+' 入口与目标须区分')
    for k in ('context','probe'):row[k]=text(row.get(k),where+'.'+k)
    if 'signal'in row:ident(row['signal'],'signal')
    row['initial']=values(row.get('initial',{}),where+'.initial')
    edges=arr(row.get('edges'),where+'.edges')
    need(edges and len(edges)<=3000,where+' 需要 1 至 3000 条证据边')
    seen=set();keys=set(row['initial'])
    for n,edge in enumerate(edges,1):
        loc=where+'.edges['+str(n)+']'
        obj(edge,loc,'from to via guard set role note')
        for k in ['from','to']:edge[k]=text(edge.get(k),loc+'.'+k,120)
        ident(edge.get('via'),loc+'.via')
        for k in ('guard','set'):
            edge[k]=values(edge.get(k,{}),loc+'.'+k);keys.update(edge[k])
        role=edge.setdefault('role','main')
        need(role in ('main','test','preview','unknown','external','stop'),loc+' role 应为 main / test / preview / unknown / external / stop')
        if role!='main' or 'note' in edge:edge['note']=text(edge.get('note'),loc+'.note')
        key=json.dumps(edge,sort_keys=True)
        need(key not in seen,loc+' 重复的追踪边');seen.add(key)
    need(len(keys)<=64,'状态变量过多，请按任务拆分')
    return row

def is_source(s,f):
    preview=s.get('discovery',{}).get('previews',{})
    for e in f.get('evidence',[]):
        if plane(e['path'])!='main':continue
        pr=preview.get(e['path'],[])
        if not pr or e['start'] not in pr or any(n not in pr for n in range(e['start'],min(e['start']+10,e['end']+1))):return True
    return False

def trace_ids(trace):return list(dict.fromkeys([trace['entry']]+[e['via'] for e in trace['edges']]))
def atom(v):
    return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def display(env):
    return '、'.join(k+'='+str(v) for k,v in sorted(env.items()))

def solve(s,trace,limit=4000):
    primary=_search(s,trace,limit,False)
    if primary['result'] in ('复核','模型可达','链路缺口','搜索截断','起点待证'):return primary
    if any(e['role'] in ('test','preview') or not is_source(s,s['facts'][e['via']]) for e in trace['edges']):
        alternate=_search(s,trace,limit,True)
        primary['comparison']={'result':alternate['result'],'path':alternate['path'],'reason':alternate['reason']}
        if alternate['result']=='模型可达' and primary['result']=='限定阻断':
            primary['production_result']='限定阻断'
            primary['result']='仅非生产路径'
            primary['reason']='正式路径在所列前提下受阻。只有加入测试或预览等非生产步骤，才能构成完整的见证。'
        elif primary['result']=='仅非生产路径' and alternate['result']!='模型可达':
            primary['result']='链路缺口'
            primary['reason']='生产路径未接通。即便允许非生产步骤，也没有得到已知条件下的完整见证。'
    return primary

def _search(s,trace,limit,allow_nonproduction):
    """Enumerate reachable (node, valuation, certainty) states and return one witness.
    Unknown inputs stay conditional, and a changed variable needs an explicit set.
    """
    from model import current
    def result(state,why,path=None):
        return dict(id=trace['id'],result=state,reason=why,visited=len(seen),path=path or [],
                    blocked=blocked,omitted=max(0,len(bkeys)-len(blocked)))
    seen=set();blocked=[];bkeys=set()
    def reject(i,reason,kind):
        if (i,kind,reason) in bkeys:return
        bkeys.add((i,kind,reason))
        if len(blocked)<60:blocked.append(dict(edge=i,reason=reason,kind=kind))
    if not current(s,'traces',trace['id']) or any(not current(s,'facts',k) for k in trace_ids(trace)):
        return result('复核','代码或行为已变化。先重查证据和入口。')
    root=s['facts'][trace['entry']]
    if not is_source(s,root):
        return result('起点待证','起点缺少生产位置，单独的测试、样例与预览不能证明用户可达。')
    adj=defaultdict(list);reverse=defaultdict(set)
    for i,e in enumerate(trace['edges'],1):
        adj[e['from']].append((i,e));reverse[e['to']].add(e['from'])
    # Do not blame unrelated branches that cannot lead to the requested target.
    relevant=set();todo=[trace['goal']]
    while todo:
        k=todo.pop()
        if k not in relevant:
            relevant.add(k);todo.extend(reverse[k]-relevant)
    if trace['start'] not in relevant:
        return result('链路缺口','没有从该起点连向目标的结构路径。请寻找缺失交接或登记独立入口。')
    q=deque([(trace['start'],trace['initial'],root['status']=='待核实',[])])
    uncertain=None
    validity={k:is_source(s,s['facts'][k]) for k in trace_ids(trace)}
    steps=0
    while q:
        name,env,maybe,path=q.popleft()
        key=(name,atom(env),maybe)
        if key in seen:continue
        if len(seen)>=limit:return result('搜索截断','状态组合达到上限，不能判定无法到达。请缩小前提。',uncertain)
        seen.add(key)
        if name==trace['goal']:
            if not maybe:return result('模型可达','在记录的生产入口和明确条件下找到证据路径。还需区分源码与实测。',path)
            if uncertain is None:uncertain=path
            continue
        for i,e in adj.get(name,[]):
            if e['to'] not in relevant:continue
            steps+=1
            if steps>20000 or len(q)>limit*3:return result('搜索截断','分支过多，未穷举，不作阻断结论。',uncertain)
            role=e['role'];fact=s['facts'][e['via']]
            nonprod=(role in ('test','preview') or (not validity[e['via']] and fact['status']!='待核实' and role=='main'))
            if nonprod and not allow_nonproduction:
                reject(i,'排除非生产路径。'+e.get('note','仅有测试、预览、装置或构建证据。'),'非生产')
                continue
            if role=='stop':
                if validity[e['via']] and fact['status']!='待核实':
                    reject(i,e['note'],'明确停止');continue
                role='unknown'
            conflicts=[f'{k} 需要 {atom(v)}，当前为 {atom(env[k])}' for k,v in e['guard'].items() if k in env and atom(env[k])!=atom(v)]
            if conflicts:
                reject(i,'。'.join(conflicts),'条件冲突');continue
            missing={k:v for k,v in e['guard'].items() if k not in env}
            cause=[]
            if missing:cause.append('尚需满足 '+display(missing))
            if role in ('unknown','external'):cause.append(e.get('note','外部输入待查'))
            if fact['status']=='待核实':cause.append('行为待核实')
            after={**env,**missing,**e['set']}
            stamp=dict(edge=i,via=e['via'],note='。'.join(x.rstrip('。')for x in cause))
            if nonprod:stamp['substitute']=True
            q.append((e['to'],after,maybe or bool(cause),path+[stamp]))
    if uncertain is not None:return result('条件待验','候选路径依赖缺失参数、未知来源、外部回调或未核实行为。',uncertain)
    if root['status']=='待核实':return result('起点待证','入口自身仍不确定，不能认定路径受阻。')
    if any(k=='条件冲突' or k=='明确停止' for _,k,_ in bkeys):
        return result('限定阻断','本模型与入口下的候选路径均受条件、停止点或非生产来源限制。不能推广到未枚举入口。')
    return result('仅非生产路径','当前模型只剩测试或预览等非生产交接。请继续查找实际生产者。')

def correlate(s):
    # Overlap is a link to read, never an automatic reachability verdict.
    from model import current
    positions=defaultdict(list)
    for k,r in s['facts'].items():
        if current(s,'facts',k):
            for e in r['evidence']:positions[e['path']].append((e['start'],e['end'],k))
    risk=s.get('discovery',{}).get('risks',[])
    traces={k:solve(s,r) for k,r in s.get('traces',{}).items()}
    bindings=defaultdict(list)
    for t in s.get('traces',{}).values():
        if 'signal'in t:bindings[t['signal']].append(t['id'])
    entries=[]
    for item in risk:
        overlaps=defaultdict(list)
        for key in ('uses','production','nonproduction'):
            for e in item[key]:
                for lo,hi,k in positions.get(e['path'],[]):
                    if lo<=e['line']<=hi and k not in overlaps[key]:overlaps[key].append(k)
        scan=item['id'];review=s.get('reviews',{}).get(scan)
        state=('参考' if item['priority']=='参考' else '待检查') if review is None else (review['verdict'] if current(s,'reviews',scan) else '复核')
        entries.append(dict(**item,overlap=dict(overlaps),traces=bindings[scan],status=state))
    return dict(candidates=entries,traces=list(traces.values()))
