#!/usr/bin/env python3
"""Check an exported directory offline with the Python standard library.
No project code, external commands or network access. Checks are structural.
"""
import csv,hashlib,json,re,sys
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import Counter
from urllib.parse import unquote
def expect(condition,message):
    if not condition:raise ValueError(message)
def check_reader(d, manifest, inside, page, rules, flows):
    reader=d['guide']['reader']
    live={k for k in flows if 'flows/'+k not in d['stale']}
    diagrams=reader['diagrams']
    expect(len(diagrams)==len(live) and {g['id'] for g in diagrams}==live,'展示流程有遗漏或过期')
    expect(set(manifest['diagrams'])==live,'独立图清单与当前流程不一致')
    shown={k for topic in reader['features'] for group in topic['groups'] for q in group['points'] for k in q['ids']}
    expect(shown=={k for k in rules if 'facts/'+k not in d['stale']},'功能条目与有效行为不一致')
    if not d['documents']:
        expect(not any(d[k] for k in ['expectations','checks','reverse','units','units_review','decisions','classifications']),
               '非核对交付含原稿记录')
        expect('audit.md' not in manifest['files'] and 'tables/03-requirements.csv' not in manifest['tables']
               and not manifest['materials'],'非核对交付含核对资料')
    else:
        expect('audit.md' in manifest['files'] and 'tables/03-requirements.csv' in manifest['tables'],'缺少核对资料')
    # Verify both responsive layouts and each independently usable vector.
    drawings=re.findall(r'<svg [^>]*class="rb-graph (?:wide|compact)"[^>]*>.*?</svg>',page,re.S)
    expect(len(drawings)==2*len(diagrams),'响应式图数量不正确')
    for i,g in enumerate(diagrams):
        raw=flows[g['id']]
        states=[s['text'] for s in g['nodes']]
        expect(states and states[0]==raw['start'],'起点不一致')
        expect(len(g['edges'])==len(raw['edges']),'缺少交互分支')
        for e,r in zip(g['edges'],raw['edges']):
            expect(0<=e['source']<len(states) and 0<=e['target']<len(states),'无效状态序号')
            expect((states[e['source']],e['via'],states[e['target']])==(r['from'],r['via'],r['to']),'错误的分支去向')
            expect(e['label'] and (not r.get('label') or r['label'] in e['label']),'条件标签丢失')
        for route in g['routes']:
            at=0
            for step in route['steps']:
                expect(type(step) is int and 1<=step<=len(g['edges']),'场景序号错误')
                edge=g['edges'][step-1]
                expect(edge['source']==at,'场景不连续')
                at=edge['target']
        standalone=inside(manifest['diagrams'][g['id']]).read_text(encoding='utf-8')
        for drawing in (drawings[2*i],drawings[2*i+1],standalone):
            xml=ET.fromstring(drawing)
            group=lambda c:[item for item in xml.iter() if item.get('class')==c]
            expect([el.get('aria-label') for el in group('rb-node')]==states,'流程状态不一致')
            expect([el.get('aria-label') for el in group('rb-tag')]==[e['label'] for e in g['edges']],'可见条件不一致')
            expect([el.get('data-step') for el in group('rb-link')]==[str(n+1) for n in range(len(g['edges']))],'箭头不完整')


def verify(base):
    base=Path(base).resolve()
    def inside(p):
        where=(base/p).resolve()
        expect(base in where.parents and where.is_file(),'缺文件或越界 '+str(p))
        return where
    def load(p):return json.loads(inside(p).read_text(encoding='utf-8'))
    manifest=load('validation.json')
    for name,h in manifest['files'].items():
        expect(hashlib.sha256(inside(name).read_bytes()).hexdigest()==h,'文件已变化 '+name)
    d=load('review.json')
    page=inside('report.html').read_text(encoding='utf-8')
    embedded=re.search(r'<script type="application/json" id="model">(.*?)</script>',page,re.S)
    expect(embedded and json.loads(embedded.group(1))==d,'页面记录不一致')
    expect(d['meta']['snapshot']==manifest['snapshot'] and d['version']==manifest['version'],'版本不一致')
    def index(k):
        arr=d[k];result={row['id']:row for row in arr}
        expect(len(result)==len(arr),'重复编号 '+k)
        return result
    rules=index('facts');flows=index('flows');checks=index('checks');exp=index('expectations');units=index('units')
    files={x['path']:x for x in load('inventory.json')['files']}
    expect(set(files)==set(index('files_review')),'文件处置记录不完整')
    for p,info in files.items():
        expect(d['meta']['scope']=='.' or Path(d['meta']['scope']) in Path(p).parents,'越界文件')
        expect(not Path(p).is_absolute() and '..' not in Path(p).parts,'绝对路径或上级目录')
    for name,doc in d['documents'].items():
        location=manifest['materials'].get(name)
        if location:expect(hashlib.sha256(inside(location).read_bytes()).hexdigest()==doc['sha256'],'原文已更改')
    reach=d['reachability']
    targets=set(rules)|set(exp)|set(flows)|set(checks)|set(index('gaps'))|set(units)|set(index('traces'))|{x['id']for x in reach['candidates']}|{g['id']for g in d['guide']['gaps']}|{'risks','reach','home'}
    active=set();hits=0
    for key,r in {**rules,**checks}.items():
        if ('facts/'+key in d['stale']) or ('checks/'+key in d['stale']):continue
        for e in r['evidence']:
            expect(e['path'] in files and 1<=e['start']<=e['end']<=files[e['path']]['lines'],'异常证据 '+key)
            hits+=1
    for i,f in flows.items():
        source=f['start'];reachable={source}
        while True:
            new={e['to'] for e in f['edges'] if e['from'] in reachable}
            if not new-reachable:break
            reachable.update(new)
        for e in f['edges']:
            expect(e['from'] in reachable and e['via'] in rules,'图断开 '+i)
            if 'flows/'+i not in d['stale']:active.add(e['via'])
    check_reader(d,manifest,inside,page,rules,flows)
    expect(len(active)==d['guide']['linked'],'关联行为计数不一致')
    expect(active.union(d['guide']['isolated'])=={i for i in rules if 'facts/'+i not in d['stale']},'独立行为丢失')
    for c in d['guide']['chapters']:
        expect(set(c['facts'])<=rules.keys() and set(c['flows'])<=flows.keys(),'章节引用')
        expect(all(set(row['ids'])<=set(c['facts']) for row in c['rows']),'规则与章节编号不一致')
    expect({k for c in d['guide']['chapters']for k in c['facts']}=={k for k in rules if 'facts/'+k not in d['stale']},'章节遗漏')
    for g in d['guide']['gaps']:
        expect(set(g['facts'])<=rules.keys() and set(g['flows'])<=flows.keys(),'复核引用')
    for i,x in exp.items():
        if 'expectations/'+i in d['stale']:continue
        expect(set(x['units'])<=units.keys(),'缺少原文')
        xs=[r['result']for r in checks.values() if r['expectation']==i]
        decision=next((a for a in ('相反','复核','歧义','待验','未见','符合') if a in xs),'待查')
        expect(decision==d['decisions'][i],'判断不一致 '+i)
    for q in checks.values():
        expect(q['expectation'] in exp and set(q['facts'])<=rules.keys(),'核对断开')
    traces=index('traces')
    expect(len(traces)==len(reach['traces']),'追踪数量不一致')
    for hit in reach['traces']:
        tr=traces[hit['id']]
        expect(tr['entry'] in rules and all(e['via'] in rules for e in tr['edges']),'条件追踪引用')
        node=tr['start']
        for step in hit['path']:
            e=tr['edges'][step['edge']-1]
            expect(e['via']==step['via'] and node==e['from'] and e['role'] not in ('test','preview'),'路径见证无效')
            node=e['to']
        if hit['result'] in ('条件待验','模型可达'):expect(node==tr['goal'],'未到达目标')
        other=hit.get('comparison')
        if other:
            node=tr['start']
            for step in other['path']:
                edge=tr['edges'][step['edge']-1]
                expect(node==edge['from'] and edge['via']==step['via'],'测试路径断开')
                node=edge['to']
            if hit['result']=='仅非生产路径':
                expect(other['result']=='模型可达' and node==tr['goal'] and any(v.get('substitute') for v in other['path']),'缺少替代路径见证')
    for f,count in manifest['tables'].items():
        with inside(f).open(encoding='utf-8-sig',newline='')as stream:
            content=csv.reader(stream);header=next(content);size=0
            for row in content:
                expect(len(row)==len(header),'列数不一致 '+f);size+=1
            expect(count==size,'行数不一致 '+f)
    linked=0
    md={name:inside(name).read_text(encoding='utf-8') for name in manifest['files'] if '/' not in name and name.endswith('.md')}
    anchors={name:set(re.findall(r'<a id="([^"]+)"></a>',body)) for name,body in md.items()}
    for name,body in md.items():
        for target in re.findall(r'(?<!\\)\]\(([^)\r\n]+)\)',body):
            if target.startswith(('https://','http://')):continue
            dest,_,anchor=target.partition('#');dest=unquote(dest) or name
            inside(dest)
            if anchor:
                selected=targets if dest=='report.html' else anchors.get(dest,set())
                expect(unquote(anchor) in selected,'失效链接 '+target)
            linked+=1
    return dict(files=len(manifest['files']),links=linked,facts=len(rules),flows=len(flows),
                diagrams=len(manifest['diagrams']),evidence=hits,statements=len(exp),models=len(traces),tables=len(manifest['tables']))
if __name__=='__main__':
    here=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent
    result=verify(here)
    print('检查通过。仅核对导出一致性，不能证明业务正确或运行结果。')
    print(json.dumps(result,ensure_ascii=False))
