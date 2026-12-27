"""One derived view shared by the reader, Markdown, CSV and the verification bundle."""
from collections import defaultdict,Counter
from pathlib import Path
import re
from reach_scan import plane
from paths import trace_ids
def unique(it):return list(dict.fromkeys(it))
def topic(r):return r['feature'].split('/',1)[0].strip() or r['feature']
def active(d,kind,r):return kind+'/'+r['id'] not in d['stale']
def brief(x,n=80):
    t=' '.join(x.split())
    return t if len(t)<=n else t[:n-1].rstrip()+'…'
def join_text(a,b):return a.rstrip('。.!?！？')+'。'+b.rstrip('。.!?！？')+'。'
def classify(q,s,by_path):
    p,line,k,token=q
    where=plane(p)
    matching=unique(i for a,b,i in by_path.get(p,()) if a<=line<=b)
    if matching:label='与引用行重合'
    elif line in s['discovery']['previews'].get(p,()):label='预览'
    elif where=='test':label='测试或基准'
    elif where=='fixture':label='示例或装置'
    elif where=='tool':label='工程工具'
    elif k in ('入口','回调绑定','导航','生命周期','对外动作'):label='待反查入口与结果'
    else:label='其他未重合线索'
    return dict(path=p,line=line,kind=k,token=token,group=label,overlap=matching)
def hints(s):
    from model import current
    by_path=defaultdict(list)
    for i,r in s['facts'].items():
        if current(s,'facts',i):
            for e in r['evidence']:by_path[e['path']].append((e['start'],e['end'],i))
    for q in s['signals']:yield classify(q,s,by_path)
def bridges(s):
    from model import current
    origins=defaultdict(list);endings=defaultdict(list)
    for i,f in s['flows'].items():
        if not current(s,'flows',i):continue
        starts={e['from'] for e in f['edges']}
        origins[f['start']].append(i)
        for end in sorted({e['to'] for e in f['edges']}-starts):endings[end].append(i)
    for k,ls in endings.items():
        if k in origins and len(set(ls+origins[k]))>1:
            yield dict(state=k,ends=ls,starts=origins[k],reason='同名端点。核对实例、参数、变体、守卫与更新顺序后再连接。')

def rule_rows(items):
    return [dict(title=r['event'],rule=r['when'].rstrip('。')+'时，'+join_text(r['action'],r['outcome']),ids=[r['id']]) for r in items]
def guide(s,d):
    facts={r['id']:r for r in d['facts']}
    flow_map={r['id']:r for r in d['flows'] if active(d,'flows',r)}
    current_facts={k:r for k,r in facts.items() if active(d,'facts',r)}
    rlist=d['reachability']['candidates']
    trace_rows={r['id']:r for r in d['reachability']['traces']}
    trace_input={r['id']:r for r in d['traces']}
    issues=[];has=set()
    def issue(key,title,note,ids,kind,priority='补测',question='',test='',paths=None,traces=None,origin='登记',signal=None):
        if key in has:return
        has.add(key)
        related=unique([f for i in ids for f in d['index']['by_flow'].get(i,[]) if f in flow_map])
        issues.append(dict(id=key,title=title,note=note,facts=ids,category=kind,priority=priority,
                           question=question or '哪些前提、入口和例外需要确认？',test=test or '逐一核对列出的入口、回调与最终可观察结果。',
                           flows=paths or related,traces=traces or [],origin=origin,signal=signal))
    for r in d['gaps']:
        if not active(d,'gaps',r):continue
        note=r['text']
        ids=r.get('facts',[])
        title=r.get('title',brief(note.split('。')[0],54))
        issue(r['id'],title,note,ids,r.get('category','待复核'),r.get('priority','一般'),r.get('question',''),r.get('test',''),r.get('flows'),r.get('traces'))
    reviewed={r['id']:r for r in d['reviews'] if active(d,'reviews',r)}
    mapped={k for g in issues for k in g['facts']}
    recorded={t for g in issues for t in g['traces']}
    for t in trace_rows.values():
        if t['id'] in recorded or t['result'] in ('模型可达','复核'):continue
        tr=trace_input[t['id']]
        issue('path:'+tr['id'],tr['title'],t['reason'],trace_ids(tr),'条件追踪','优先复核' if t['result']=='限定阻断' else '补测',
              '在限定入口之外，是否还有写入、绕行或动态条件？',tr['probe'],traces=[tr['id']],origin='路径计算')
    for r in rlist:
        if r['status'] in ('参考','误报','界外','已连通','已定位','复核'):continue
        proof=reviewed.get(r['id'],{})
        ids=proof.get('facts',[])
        if set(ids)&mapped or any(t in trace_rows and trace_rows[t]['result']!='模型可达' for t in r['traces']):continue
        issue('signal:'+r['id'],r['target']+' · '+r['kind'],proof.get('reason',r['why']),ids,'代码线索',
              '优先复核' if r['priority']=='优先检查' else '补测','生产入口、条件、生成端与接收端是否真的连通？',
              proof.get('probe','回查赋值端、外部数据、变体、别名和测试替换。补录查证结论。'),traces=r['traces'],origin='静态反查',signal=r['id'])
    for i,r in current_facts.items():
        if i not in mapped and r['status']=='待核实':
            issue('fact:'+i,r['event'],r['outcome'],[i],'待核实行为',question=r['when'],test='。'.join(r['open']),origin='行为待查')
    for i,label in d['decisions'].items():
        if label not in ('相反','歧义','待验','未见','待查'):continue
        checks=[s['checks'][j]for j in d['index']['by_expected'].get(i,[]) if 'checks/'+j not in d['stale'] and s['checks'][j]['result']==label]
        issue('doc:'+i,i+' · '+s['expectations'][i]['text'],'。'.join(c['reason'].rstrip('。')for c in checks) or '还没有有效判断。',unique(k for c in checks for k in c['facts']),'文档核对',
            '优先复核' if label=='相反' else '补写规则' if label=='歧义' else '补测','适用范围、原文版本和反例是否仍成立？','。'.join(c['probe'].rstrip('。') for c in checks),origin='原文'+label)
    order={'优先复核':0,'补测':1,'补写规则':2,'一般':3}
    issues.sort(key=lambda g:(order.get(g['priority'],3),g['origin']!='登记'))
    chapters=[];placed=set()
    def make_chapter(c,assigned=False):
        ids=c['facts'];items=[facts[k]for k in ids]
        if not ids:return
        related_flows=unique([f for k in ids for f in d['index']['by_flow'].get(k,[]) if f in flow_map])
        paths=c.get('flows',[]) or related_flows
        priority=paths[0] if paths else None
        rows=c.get('rows') or rule_rows(items)
        walk=c.get('walk') or (flow_map[priority]['title']+'。从“'+flow_map[priority]['start']+'”出发，比较正常与例外结果。' if priority else '当前仅有单项行为。检查通往该行为的真实入口。')
        related=unique(c.get('gaps',[])+[r['id'] for r in issues if set(ids).intersection(r['facts'])])
        item=dict(id=c['id'],title=c['title'],intro=c.get('intro','') if assigned else join_text(items[0]['when'],items[0]['action']),
                  focus=c.get('focus') or '　·　'.join(brief(f,54) for f in unique(x['feature'].split('/')[-1].strip() for x in items)[:6]),
                  rows=rows,custom_rows=bool(c.get("rows")),walk=walk,flows=paths,facts=ids,gaps=related,edited=assigned,
                  other_flows=[k for k in related_flows if k not in paths])
        chapters.append(item);placed.update(ids)
    for c in d['chapters']:
        if active(d,'chapters',c):make_chapter(c,True)
    groups=defaultdict(list)
    # A verified task link can place extra rules without joining similarly named features.
    by_task=defaultdict(set)
    for n,c in enumerate(chapters):
        for key in c['flows']:by_task[key].add(n)
    for k,r in current_facts.items():
        if k in placed:continue
        owners={n for fid in d['index']['by_flow'].get(k,[]) if fid in flow_map for n in by_task[fid]}
        if len(owners)==1:
            n=next(iter(owners))
            chapter=chapters[n]
            chapters[n]=dict(chapter,facts=[*chapter['facts'],k])
        else:
            groups[topic(r)].append(k)
    for n,(key,items) in enumerate(groups.items(),1):
        make_chapter(dict(id='group:'+str(n),title=key,facts=items))
    cross=[];details=[];linked=set()
    for key,f in flow_map.items():
        ids=unique(t['via'] for t in f['edges']);linked.update(ids)
        topics=unique(topic(facts[i]) for i in ids)
        if len(topics)>1:cross.append(key)
        details.append(dict(id=key,topics=topics,steps=len(ids),transitions=len(f['edges']),branches=sum(1 for v in Counter(t['from'] for t in f['edges']).values() if v>1)))
    smart=sorted(details,key=lambda x:(x['id'] not in cross,-len(x['topics']),-x['branches'],-x['steps']))
    sample_flows=unique([q['id'] for q in smart])
    modules=d['engineering']
    from reading import compose
    return dict(reader=compose(s,d,chapters,flow_map,sample_flows),chapters=chapters,gaps=issues,cross=cross,paths=details,starters=sample_flows[:6],
                isolated=[k for k in current_facts if k not in linked],linked=len(linked),
                signals=dict(Counter(r['group'] for r in hints(s))),
                branches=sum(len(f['edges']) for f in flow_map.values()),
                reviewed_files=len({e['path']for r in current_facts.values()for e in r['evidence']}),
                evidence=sum(len(r['evidence']) for r in d['facts']+d['checks']),
                runtimes=sum(1 for r in current_facts.values() if r['status']=='运行确认'),
                bridge_candidates=list(bridges(s)),source_roles=dict(Counter(plane(p) for p in s['files'])),
                tests_by_module=dict(Counter(r['module'] for r in modules['tests'])),
                primary_rules=sum(len(c['rows']) for c in chapters))
