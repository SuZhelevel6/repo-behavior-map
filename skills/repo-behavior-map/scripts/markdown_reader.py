"""Product and task Markdown share their source rows and branches with the interactive document."""
from urllib.parse import quote


def product(d):
    from publish import safe, link
    view = d['guide']['reader']
    features = view['features']
    names = {r['id']: r['title'] for r in view['diagrams']}
    text = ['# ' + safe(d['meta']['title']) + ' · 功能需求', '',
            '[交互全图](report.html)　[交互路径](ux.md)　[行为与证据](requirements.md)', '']
    if d['progress']['pending']:
        text.extend(['> 当前为阶段结果，未完成项见 [范围与进度](INDEX.md)。', ''])
    if not features:
        return text + ['尚无可用的行为记录。']
    if len(features) > 1:
        for n,c in enumerate(features, 1):
            text.append(f'- [{n}　{safe(c["title"])}](#c-{n})')
    for n,c in enumerate(features, 1):
        text.extend(['', f'<a id="c-{n}"></a>', f'## {n}　{safe(c["title"])}', ''])
        if c['intro']:
            text.extend([safe(c['intro']), ''])
        text.extend(['| 页面 / 阶段 | 功能 | 规则、操作与反馈 |', '| --- | --- | --- |'])
        evidence = []
        for group in c['groups']:
            lines = []
            for j,point in enumerate(group['points'], 1):
                tag = '〔待核实〕' if point['uncertain'] else ''
                kind = '**' + safe(point['kind'].rstrip('。')) + '。**' if point['kind'] else ''
                lines.append(f'{j}. {tag}{kind}{safe(point["rule"])}')
                refs = '、'.join(link('facts', i) for i in point['ids'])
                evidence.append(f'- {safe(group["page"])} / {safe(group["title"])} · {j}　{refs}')
            text.append('| ' + ' | '.join((safe(group['page']),safe(group['title']),'<br>'.join(lines))) + ' |')
        charts = [f'[{safe(names[i])}](report.html#{quote(i)})' for i in c['flows'] if i in names]
        if charts:
            text.extend(['', '交互图　' + '　'.join(charts)])
        text.extend(['', '<details><summary>查看本章依据</summary>', '', *evidence, '', '</details>'])
    return text


def mermaid(text):
    # Quote-rich guards (including equality, ranges and negation) must survive Markdown and Mermaid.
    return ''.join(c if c.isalnum() or c in ' ._-，。！？、' else f'#{ord(c)};'
                   for c in ' '.join(text.split()))


def diagram(graph):
    yield '```mermaid'
    yield 'flowchart TD'
    for n,node in enumerate(graph['nodes']):
        left,right = {'gate':('{','}'), 'end':('([','])')}.get(node['shape'],('[',']'))
        yield f'  N{n}{left}"{mermaid(node["text"])}"{right}'
    for e in graph['edges']:
        tag = e['warning'] + ' · ' if e['warning'] else ''
        arrow = '-.->' if tag else '-->'
        yield f'  N{e["source"]} {arrow}|"{mermaid(tag+e["label"])}"| N{e["target"]}'
    yield '```'


def journeys(d):
    from publish import safe, link, record_id
    rows = ['# ' + safe(d['meta']['title']) + ' · 交互流程', '',
            '[打开交互全图](report.html)　[功能需求](product.md)　[条件验证](reachability.md)', '']
    graphs = d['guide']['reader']['diagrams']
    for g in graphs:
        rows.append(f'- [{safe(g["title"])}](#r-{g["id"]})')
    for g in graphs:
        rows.extend(['', record_id(g), '## ' + safe(g['title']), '',
                     f'[高亮分支与查看证据](report.html#{quote(g["id"])})', ''])
        rows.extend(diagram(g))
        rows.extend(['', '<details><summary>查看连线依据</summary>', ''])
        for e in g['edges']:
            a, b = [safe(g['nodes'][e[k]]['text']) for k in ('source','target')]
            rows.append('- ' + a + ' → ' + b + '　' + safe(e['label']) + '　' + link('facts', e['via']))
        rows.extend(['', '</details>'])
    if not graphs:
        rows.append('尚无有据可查的连续路径。')
    for f in d['flows']:
        if 'flows/' + f['id'] in d['stale']:
            rows.extend(['',record_id(f), '### ' + safe(f['title']) + '〔已过期，暂停展示〕', ''])
    if d['guide']['isolated']:
        rows.extend(['', '## 未连入流程的行为', '',
                     '、'.join(link('facts', i) for i in d['guide']['isolated'])])
    return rows
