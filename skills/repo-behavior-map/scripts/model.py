"""Canonical records and validation. No model API and no execution of target code."""
import re
from collections import Counter,defaultdict
from pathlib import Path
from sources import need, digest, SIGNATURE, read_source, snapshot

import records
VERSION='0.6.0'
KIND=('facts','expectations','checks','reverse','units_review','files_review','flows','gaps')+records.EXTRA
MAIN=('facts','expectations','checks','flows','gaps')+records.EXTRA
FACT_STATES=('源码确认','运行确认','待核实')
RESULTS=('符合','相反','未见','待验','歧义')
REVERSE=('已写','不同','部分','未写','界外','待定')
UNIT=('已拆','背景','重复','待澄清')
FILE=('已查','无关','待查')
IDENT=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z')
KEYS={
 'facts':'id feature event when action outcome status evidence related open runtime',
 'expectations':'id units text when feature',
 'checks':'id expectation facts result reason probe evidence',
 'reverse':'id label reason',
 'units_review':'id label reason',
 'files_review':'id label reason',
 'flows':'id title start edges description primary routes',
 **records.KEYS,
}

def text(v,at,limit=12000):
    need(isinstance(v,str) and v.strip() and len(v)<=limit and not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]',v), f'{at} 应为有效非空字符串，最多 {limit} 字符')
    need(not SIGNATURE.search(v),f'{at} 可能包含敏感值，请先脱敏')
    return v.strip()

def obj(v,at,allowed=None):
    need(isinstance(v,dict),f'{at} 应为对象')
    if allowed:
        diff=set(v).difference(allowed.split())
        need(not diff,f'{at} 含未知字段 {sorted(diff)}，可用 {allowed}')
    return v

def arr(v,at):
    need(isinstance(v,list),f'{at} 应为数组')
    return v

def ident(v,at):
    need(isinstance(v,str) and IDENT.fullmatch(v),f'{at} 使用不超过 80 位的英文或数字编号，可含 . _ -')
    return v

def ids(row,key,at,anytext=False):
    a=arr(row.get(key,[]),at+'.'+key)
    for z in a:
        if anytext:text(z,at+'.'+key)
        else:ident(z,at+'.'+key)
    need(len(set(a))==len(a),f'{at}.{key} 存在重复值')
    return a

def among(value,options,at):
    need(value in options, at+' 需为 '+' / '.join(options))
    return value

def key_for(section,idx):
    return section+'/'+idx

def current(s,section,idx):
    return idx in s[section] and key_for(section,idx) not in s['stale']

def file_id(s,path):
    text(path,'源文件路径')
    if path in s['files']:return path
    if '/' not in path and '\\' not in path:
        matches=[k for k in s['files'] if k.rsplit('/',1)[-1]==path]
        if len(matches)==1:return matches[0]
        if len(matches)>1:raise ValueError(f'文件名 {path} 不唯一，请使用完整相对路径')
    raise ValueError(f'文件不在可读清单中：{path}')

def evidence(s,e,at,cache):
    if isinstance(e,str):
        m=re.fullmatch(r'(.+):(\d+)(?:-(\d+))?',e)
        need(m is not None,f'{at} 引用应为 文件:行 或 文件:行-行')
        e={'path':m[1],'start':int(m[2]),'end':int(m[3] or m[2])}
    obj(e,at,'path start end needle')
    p=file_id(s,e.get('path'))
    lo=e.get('start');hi=e.get('end',lo)
    num=s['files'][p]['lines']
    need(type(lo)==int and type(hi)==int and 1<=lo<=hi<=num,f'{at} 行号越界 {p} 共 {num} 行')
    if p not in cache:
        cache[p]=read_source(s,p)
    piece='\n'.join(cache[p][lo-1:hi])
    need(piece.strip(),f'{at} 不能只引用空行')
    line={'path':p,'start':lo,'end':hi,'hash':digest(piece.encode())}
    if 'needle' in e:
        needle=text(e['needle'],at+'.needle',160)
        need(needle in piece, f'{at} 引用区间内没有指定锚点 {p}:{lo}-{hi}')
        line['needle']=needle
    return line

def clean_row(s,section,raw,cache):
    row=dict(obj(raw,section,KEYS[section]))
    idx=text(row.get('id'),section+'.id',1024)
    if section in MAIN or section=='reverse':
        ident(idx,section)
        need(idx not in ('constructor','prototype','__proto__','project'),section+' 使用了保留编号')
    if section=='files_review':idx=file_id(s,idx)
    row['id']=idx
    where=section+'/'+idx
    required={'facts':'feature event when action outcome','expectations':'text',
              'checks':'reason','reverse':'reason','units_review':'reason','files_review':'reason',
              'flows':'title start',**records.REQUIRED}
    for k in required[section].split():row[k]=text(row.get(k),where+'.'+k)
    if section in ('facts','checks'):
        row['evidence']=[evidence(s,e,where,cache) for e in arr(row.get('evidence',[]),where+'.evidence')]
        need(len(set((e['path'],e['start'],e['end']) for e in row['evidence']))==len(row['evidence']),where+' 重复引用')
    if section=='facts':
        row['status']=among(row.get('status','源码确认'),FACT_STATES,where)
        row['related']=ids(row,'related',where)
        need(idx not in row['related'],where+' 不能自关联')
        row['open']=ids(row,'open',where,True)
        need(row['evidence'] or row['status']=='待核实',where+' 缺少直接证据')
        if row['status']=='待核实':need(row['open'],where+' 请说明待验证问题')
        if 'runtime' in row or row['status']=='运行确认':
            row['runtime']=text(row.get('runtime'),where+'.runtime')
    elif section=='expectations':
        row['units']=ids(row,'units',where,True)
        need(row['units'],where+' 需指定至少一个原文片段')
        for k in ('feature','when'):
            if k in row:row[k]=text(row[k],where+'.'+k)
    elif section=='checks':
        row['expectation']=ident(row.get('expectation'),where+'.expectation')
        row['facts']=ids(row,'facts',where)
        row['result']=among(row.get('result'),RESULTS,where)
        if row['result'] in ('符合','相反'):
            need(row['facts'],where+' 需要至少一条现状行为，不要用纯文件名代替')
        row['probe']=text(row.get('probe'),where+'.probe')
    elif section in ('reverse','units_review','files_review'):
        row['label']=among(row.get('label'),{'reverse':REVERSE,'units_review':UNIT,'files_review':FILE}[section],where)
    elif section=='flows':
        if 'description' in row:row['description']=text(row['description'],where+'.description')
        edges=arr(row.get('edges'),where+'.edges')
        need(edges,where+' 的 edges 不能为空')
        present=set(); adj=defaultdict(set)
        for edge in edges:
            obj(edge,where+'.edge','from via to label tone')
            if 'label' in edge:
                edge['label']=text(edge['label'],where+'.edge.label',80)
            if 'tone' in edge:
                among(edge['tone'],('main','alt','wait','stop','success'),where+'.edge.tone')
            for k in ('from','to'):edge[k]=text(edge.get(k),where+'.'+k,110)
            ident(edge.get('via'),where+'.via')
            triple=(edge['from'],edge['via'],edge['to'])
            need(triple not in present,where+' 重复边')
            present.add(triple);adj[edge['from']].add(edge['to'])
        reached=set();todo=[row['start']]
        while todo:
            node=todo.pop()
            if node in reached:continue
            reached.add(node);todo.extend(adj.get(node,()))
        need(set(adj).issubset(reached),where+' 有无法从起点到达的路径 '+str(sorted(set(adj)-reached)))
        if 'primary' in row:need(type(row['primary']) is bool,where+' 的 primary 必须为布尔值')
        titles=set()
        for route in arr(row.get('routes',[]),where+'.routes'):
            obj(route,where+'.routes','title steps')
            name=text(route.get('title'),where+'.route.title',80)
            need(name not in titles,where+' 路线标题重复 '+name)
            route['title']=name
            titles.add(name)
            steps=arr(route.get('steps'),where+'.route.steps')
            need(steps,where+' 路线步骤不能为空')
            at=row['start']
            for pos in steps:
                need(type(pos) is int and 1<=pos<=len(edges),where+' 路线使用从 1 开始的边序号')
                step=edges[pos-1]
                need(step['from']==at,where+' 路线不连续 '+name+'，检查第 '+str(pos)+' 条边')
                at=step['to']
    if section in records.KEYS:records.normalize(section,row,where)
    return row

def setup(title,root,scope,topic,variant,revision,github,docs,scanned):
    meta={'title':text(title,'项目名',150),'scope':scope,'topic':topic,'variant':variant,'revision':revision,'github':github}
    validate_meta(meta)
    s=dict(version=VERSION,seq=0,meta=meta,local={'root':str(root),'documents':docs},
           stale={},notes=[],retired={},changes={},**scanned)
    for k in KIND:s[k]={}
    meta['snapshot']=snapshot(meta,s['files'],s['docs'])
    return s

def validate_meta(meta):
    for k in ['topic','variant','revision']:
        if meta[k]:text(meta[k],k,280)
    if meta['github']:
        need(re.fullmatch(r'[A-Za-z0-9_-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*',meta['github'])
             and re.fullmatch(r'[0-9a-fA-F]{40}',meta['revision']),'公开链接需要 owner/repo 和准确的 40 位提交号')

def mark(s,kind,idx,reason):
    if idx not in s[kind]:return
    lst=s['stale'].setdefault(key_for(kind,idx),[])
    if reason not in lst:lst.append(reason)

def graph_index(s):
    g={k:defaultdict(list) for k in ('by_fact','by_expected','by_unit','by_flow','by_file','neighbors')}
    for req in s['expectations'].values():
        for u in req['units']:g['by_unit'][u].append(req['id'])
    for r in s['checks'].values():
        g['by_expected'][r['expectation']].append(r['id'])
        for b in r['facts']:g['by_fact'][b].append(r['id'])
    for k in ('facts','checks'):
        for r in s[k].values():
            for e in r['evidence']:g['by_file'][e['path']].append((k,r['id']))
    for r in s['facts'].values():
        for k in r['related']:
            g['neighbors'][k].append(r['id']);g['neighbors'][r['id']].append(k)
    for flow in s['flows'].values():
        for k in dict.fromkeys(e['via'] for e in flow['edges']):g['by_flow'][k].append(flow['id'])
    return g

def propagate(s,g,modified):
    """A single pass through the dependency layers, without invalidating unrelated rules."""
    for k in sorted(modified['facts']):
        mark(s,'reverse',k,'现状行为已变化')
        for i in g['by_flow'][k]:mark(s,'flows',i,'关联行为已变化 '+k)
        for i in g['by_fact'][k]:
            mark(s,'checks',i,'实现行为已变化 '+k);modified['checks'].add(i)
    for k in sorted(modified['expectations']):
        for i in g['by_expected'][k]:
            mark(s,'checks',i,'预期已变化 '+k);modified['checks'].add(i)
    for k in sorted(modified['checks']):
        if k in s['checks']:
            for i in s['checks'][k]['facts']:mark(s,'reverse',i,'关联判断已变化 '+k)

def rescan(s,scanned,docs,revision=None):
    old=s['files'];new=scanned['files']
    oldunits=s['units'];newunits=scanned['units']
    g=graph_index(s);mod=defaultdict(set)
    changed={p for p in old.keys() & new.keys() if old[p]['sha256']!=new[p]['sha256']}
    added=new.keys()-old.keys()
    gone=old.keys()-new.keys()
    units={k for k in oldunits.keys() | newunits.keys() if oldunits.get(k)!=newunits.get(k)}
    codes=changed|added|gone
    if codes and revision is None:
        s['meta']['revision']='本地工作区，版本未确认'
        s['meta']['github']=''
    elif revision is not None:
        s['meta']['revision']=revision
        validate_meta(s['meta'])
    impacted=set()
    direct_facts=set()
    for p in sorted(changed|gone):
        if p in gone:s['files_review'].pop(p,None);s['stale'].pop('files_review/'+p,None)
        else:mark(s,'files_review',p,'文件发生变动')
        for k,i in g['by_file'][p]:
            mod[k].add(i);mark(s,k,i,'证据文件变化 '+p)
    direct_facts.update(mod['facts'])
    for i in list(mod['facts']):
        impacted.update(g['neighbors'][i])
    for i in sorted(impacted-mod['facts']):
        mark(s,'facts',i,'相邻行为发生变化');mod['facts'].add(i)
    for u in sorted(units):
        if u not in newunits:s['units_review'].pop(u,None);s['stale'].pop('units_review/'+u,None)
        else:mark(s,'units_review',u,'原文已变化')
        for i in g['by_unit'][u]:
            mark(s,'expectations',i,'原文已更新或移动 '+u);mod['expectations'].add(i)
    structural=bool(added or gone or any(p.endswith(('AndroidManifest.xml','gradle','gradle.kts','pom.xml','package.json')) for p in changed))
    if codes:
        # Rescan unknowns conservatively. Explicit positive matches retain their bounded
        # source claim when only unrelated evidence files change, not a blanket pass.
        for i,check in s['checks'].items():
            if i not in mod['checks'] and (structural or check['result']=='未见'):
                mark(s,'checks',i,'源码清单或查找范围发生变化');mod['checks'].add(i)
        if structural:
            for i in s['flows']:mark(s,'flows',i,'入口或工程结构变化')
    if units:
        reindex=set(oldunits)!=set(newunits)
        for i,x in s['reverse'].items():
            if reindex or x['label'] in ('未写','部分','待定','界外'):
                mark(s,'reverse',i,'需求文本变化，重查缺项')
        for i in s['checks']:
            if i not in mod['checks'] and (newunits.keys()-oldunits.keys() or oldunits.keys()-newunits.keys()):
                mark(s,'checks',i,'文档结构变化，重查约束');mod['checks'].add(i)
    propagate(s,g,mod)
    records.change_input(s,scanned,codes,units)
    s.update(scanned)
    s['local']['documents']=docs
    s['meta']['snapshot']=snapshot(s['meta'],new,s['docs'])
    delta={'added':sorted(added),'changed':sorted(changed),'removed':sorted(gone),'units':sorted(units),
           'direct_facts':sorted(direct_facts),
           'neighbors':sorted(impacted-direct_facts)}
    if codes or units:s['changes']=delta
    return delta

def validate_relations(s):
    g=graph_index(s)
    keys={}
    for kind in MAIN:
        for i in s[kind]:
            need(i not in keys,'不同对象不可复用同一编号：'+i)
            keys[i]=kind
    for t in s['facts'].values():
        for j in t['related']:need(j in s['facts'],t['id']+' 未找到关联行为 '+j)
    for e in s['expectations'].values():
        if current(s,'expectations',e['id']):
            for i in e['units']:need(i in s['units'],e['id']+' 未找到原文 '+i)
    for check in s['checks'].values():
        i=check['id']; rid=check['expectation']
        need(rid in s['expectations'],i+' 缺少预期 '+rid)
        for j in check['facts']:need(j in s['facts'],i+' 缺少行为 '+j)
        if current(s,'checks',i):
            need(current(s,'expectations',rid),i+' 预期尚未复核')
            for j in check['facts']:need(current(s,'facts',j),i+' 所引用的行为待复核 '+j)
            if check['result'] in ('符合','相反'):
                need(all(s['facts'][j]['status']!='待核实' for j in check['facts']),i+' 引用待核实行为，不能给出确定结论')
    for k,r in s['reverse'].items():
        need(k in s['facts'],'反查目标不存在 '+k)
        need(s['docs'],'无文档时不应生成需求归类')
        if not current(s,'reverse',k):continue
        need(current(s,'facts',k),'需先复核行为 '+k)
        active=[s['checks'][i] for i in g['by_fact'][k] if current(s,'checks',i)]
        if r['label'] in ('已写','不同','部分'):
            need(active,k+' 缺少有效核对关系')
        if r['label']=='不同':need(any(a['result']=='相反' for a in active),k+' 未关联任何“相反”判断')
        if r['label']=='已写':
            need(not any(a['result']=='相反' for a in active),k+' 仍有相反判断，须逐项复核')
    for uid,note in s['units_review'].items():
        need(uid in s['units'],'无原文记录 '+uid)
        if not current(s,'units_review',uid):continue
        linked=g['by_unit'][uid]
        if note['label']=='已拆':need(linked,uid+' 原文没有拆出预期')
        if note['label'] in ('背景','重复'):need(not linked,uid+' 仍被预期引用')
    for f in s['flows'].values():
        for edge in f['edges']:
            k=edge['via']
            need(k in s['facts'],f['id']+' 找不到路径所需的行为 '+k)
            if current(s,'flows',f['id']):need(current(s,'facts',k),f['id']+' 流程含待复核的行为 '+k)
    records.validate(s)
    return g

def changed_rows(s, incoming, removed):
    g=graph_index(s)
    changed=defaultdict(set)
    for category,rows in incoming.items():
        for i,row in rows.items():
            if s[category].get(i)==row:continue
            if i in s[category] or category in ('checks','expectations'):
                changed[category].add(i)
            if category=='checks':
                for j in row['facts']:mark(s,'reverse',j,'有新的判断，核对剩余细节')
            if category=='expectations':
                for u in row['units']:mark(s,'units_review',u,'预期拆分变化')
    for kind,i in removed:
        changed[kind].add(i)
        if kind=='expectations':
            for unit in s[kind][i]['units']:mark(s,'units_review',unit,'预期已移除')
    propagate(s,g,changed)
    records.invalidate(s,changed)

def apply_patch(s,packet,*,note_snapshot=None):
    obj(packet,'批次',' '.join(KIND)+' notes retire base memo snapshot')
    if 'snapshot' in packet:need(packet['snapshot']==s['meta']['snapshot'],'提交来源与本次工作区不一致，请对照当前记录重新确认')
    if 'base' in packet:need(packet['base']==s['seq'] and type(packet['base'])==int,'工作区已变化，请重读最新结果再合并')
    memo=text(packet.get('memo','更新分析记录'),'memo',500)
    cache={};incoming=defaultdict(dict);removed={};events=[];record_count=0
    for category in KIND:
        for raw in arr(packet.get(category,[]),category):
            if category in ('files_review','units_review','reverse') and isinstance(raw,dict) and 'ids' in raw:
                obj(raw,category,'ids label reason')
                idxs=arr(raw['ids'],category+'.ids')
                need(idxs,'ids 不能为空')
                records=[dict(id=i,label=raw.get('label'),reason=raw.get('reason')) for i in idxs]
            else:records=[raw]
            for record in records:
                r=clean_row(s,category,record,cache)
                idx=r['id']
                need(idx not in incoming[category],category+' 同一批次中重复编号 '+idx)
                need(key_for(category,idx) not in s['retired'],'编号已归档，请给新行为分配新编号：'+idx)
                if idx in s[category] and (r!=s[category][idx] or not current(s,category,idx)):
                    need('base' in packet,'替换已有记录需附最新 base 序号：'+idx)
                incoming[category][idx]=r;record_count+=1
    for entry in arr(packet.get('retire',[]),'retire'):
        need('base' in packet,'归档操作需要最新 base 序号')
        obj(entry,'retire','kind id reason')
        kind=among(entry.get('kind'),KIND,'归档类型')
        idx=text(entry.get('id'),'归档对象')
        need(idx in s[kind] and idx not in incoming[kind] and (kind,idx) not in removed,'归档对象不存在或被同时修改 '+idx)
        removed[kind,idx]=text(entry.get('reason'),'归档原因')
    changed_rows(s,incoming,removed)
    for (k,i),reason in removed.items():
        key=key_for(k,i);del s[k][i];s['stale'].pop(key,None)
        if k in MAIN:s['retired'][key]=reason
        events.append('归档 '+key)
    for k,rows in incoming.items():
        for i,row in rows.items():
            key=key_for(k,i)
            if not current(s,k,i) or row!=s[k][i]:events.append(key)
            s[k][i]=row
            s['stale'].pop(key,None)
    validate_relations(s)
    note_snapshot=note_snapshot or s['meta']['snapshot']
    for note in arr(packet.get('notes',[]),'notes'):
        obj(note,'notes','target text author')
        target=text(note.get('target'),'notes.target')
        need(target=='project' or any(target in s[k] for k in MAIN),'批注应引用现有编号或 project')
        content=text(note.get('text'),'notes.text')
        author=text(note.get('author','审核记录'),'notes.author',80)
        if any(n['target']==target and n['text']==content and n['author']==author and n['snapshot']==note_snapshot for n in s['notes']):
            record_count+=1
            continue
        s['notes'].append({'target':target,'text':content,'author':author,'snapshot':note_snapshot,'seq':s['seq']+1})
        events.append('批注 '+target)
    need(record_count or events,'空批次未写入')
    return memo,events

def require_result(s,g,rid):
    if not current(s,'expectations',rid):return '复核'
    rows=g['by_expected'].get(rid,())
    if not rows:return '待查'
    printed=[s['checks'][i]['result'] for i in rows if current(s,'checks',i)]
    if '相反' in printed:return '相反'
    if len(printed)!=len(rows):return '复核'
    for x in ['歧义','待验','未见']:
        if x in printed:return x
    return '符合'

def dispositions(s,section,key):
    if key not in s[section]:return '待归类'
    if not current(s,section,key):return '复核'
    return s[section][key]['label']

def progress(s,g=None):
    if g is None:g=graph_index(s)
    def record(a):
        c=Counter(a)
        return {'total':sum(c.values()),'counts':dict(c)}
    file=record(dispositions(s,'files_review',k) for k in s['files'])
    unit=record(dispositions(s,'units_review',k) for k in s['units'])
    rev=record(dispositions(s,'reverse',k) for k in s['facts'] if s['docs'])
    req=record(require_result(s,g,k) for k in s['expectations'])
    fstatus=record(z['status'] if current(s,'facts',k) else '复核' for k,z in s['facts'].items())
    stats={'files':file,'units':unit,'reverse':rev,'expectations':req,'facts':fstatus,
           'flows':len(s['flows']),'checks':len(s['checks']),'stale':len(s['stale']),'gaps':len(s['gaps'])}
    blocks=[]
    if not s['facts']:blocks.append('尚无已登记的行为')
    if not s['flows']:blocks.append('尚无 UX 路径')
    if s['docs'] and not s['expectations']:blocks.append('尚无预期场景')
    for a,label,states in [(file,'个文件未处置',('待归类','待查')),(unit,'个原文片段未归类',('待归类',)),
                           (rev,'个行为未反查',('待归类',)),(req,'个预期没有判断',('待查',))]:
        count=sum(a['counts'].get(k,0) for k in states)
        if count:blocks.append(str(count)+label)
    if s['stale']:blocks.append(str(len(s['stale']))+' 条过期记录')
    alerts=[x for x in s['discovery']['risks'] if x['priority']!='参考']
    todo=sum(not current(s,'reviews',x['id']) for x in alerts)
    stats['reach']={'candidates':len(alerts),'open':todo,'models':len(s['traces'])}
    if todo:blocks.append(str(todo)+' 个可达性线索待查')
    stats['pending']=blocks
    stats['work_state']='阶段结果' if blocks else '已知清单已处理'
    return stats

def module_map(s):
    """Record evidence co-occurrence. Do not infer imports, calls or execution order."""
    groups={m['id']:dict(id=m['id'],files=m['files'],reviewed=0,pending=0,
                          unrelated=0,facts=[],flows=[]) for m in s['inventory']['modules']}
    for path,file in s['files'].items():
        label=dispositions(s,'files_review',path)
        key={'已查':'reviewed','无关':'unrelated'}.get(label,'pending')
        groups[file['module']][key]+=1
    facts={};flows={}
    for i,r in s['facts'].items():
        if not current(s,'facts',i):continue
        mods=sorted({s['files'][e['path']]['module'] for e in r['evidence']})
        facts[i]=mods
        for key in mods:groups[key]['facts'].append(i)
    for i,f in s['flows'].items():
        if not current(s,'flows',i):continue
        mods=sorted({m for e in f['edges'] for m in facts.get(e['via'],[])})
        flows[i]=mods
        for key in mods:groups[key]['flows'].append(i)
    return dict(groups=list(groups.values()),by_fact=facts,by_flow=flows)

def public_data(s):
    g=graph_index(s)
    d=dict(version=s['version'],seq=s['seq'],meta=s['meta'],documents=s['docs'],progress=progress(s,g),
           units=list(s['units'].values()),stale=s['stale'],notes=s['notes'],changes=s['changes'],
           retired=s['retired'],source_summary=s['inventory']['summary'],module_map=module_map(s))
    for k in KIND:
        if k!='files_review':
            d[k]=list(s[k].values())
    for category,field in [('facts','status'),('checks','result'),('reverse','label'),('units_review','label')]:
        d[category]=[r if current(s,category,r['id']) else dict(r,prior_value=r[field],**{field:'复核'}) for r in d[category]]
    d['files_review']=[{'id':p,'label':dispositions(s,'files_review',p),'reason':s['files_review'].get(p,{}).get('reason','')} for p in s['files']]
    d['unknown']=s['inventory']['unknown']
    d['skipped']=s['inventory']['skipped']
    d['decisions']={k:require_result(s,g,k) for k in s['expectations']}
    d['classifications']={i:dispositions(s,'reverse',i) for i in s['facts']} if s['docs'] else {}
    d['index']={k:{x:list(dict.fromkeys(v)) for x,v in index.items()} for k,index in g.items() if k in ('by_fact','by_expected','by_unit','by_flow')}
    from paths import correlate
    d['reachability']=correlate(s)
    d['engineering']={k:v for k,v in s['discovery'].items() if k not in ('risks','previews')}
    from edition import guide
    d['guide']=guide(s,d)
    return d
