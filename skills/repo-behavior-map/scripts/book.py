"""A static, printable product document. Interaction enhances the same saved chart and rows."""
from html import escape as h
import re
from vector import diagram_svg


def requirements(section, number, diagrams):
    parts = [f'<section class="rb-topic" id="rb-topic-{number}">',
             f'<h2><span>{number:02d}</span>{h(section["title"])}</h2>']
    if section['intro']:
        parts.append(f'<p>{h(section["intro"])}</p>')
    parts.append('<table><thead><tr><th>页面 / 阶段</th><th>功能</th><th>规则、操作与反馈</th></tr></thead><tbody>')
    for group in section['groups']:
        parts.append(f'<tr><th scope="row">{h(group["page"])}</th><td>{h(group["title"])}</td><td><ol>')
        for item in group['points']:
            parts.append('<li>')
            if item['uncertain']:
                parts.append('<span class="rb-pending">待核实</span> ')
            if item['kind']:
                parts.append('<b>' + h(item['kind'].rstrip('。')) + '。</b>')
            parts.append(h(item['rule']) + '</li>')
        parts.append('</ol></td></tr>')
    parts.append('</tbody></table>')
    linked = [key for key in section['flows'] if key in diagrams]
    if linked:
        parts.append('<div class="rb-related">交互图　')
        for key in linked:
            parts.append(f'<a href="#{h(key)}">{h(diagrams[key])}</a>')
        parts.append('</div>')
    parts.append('<details class="rb-proof"><summary>查看本章依据</summary>')
    for group in section['groups']:
        parts.append('<div><b>' + h(group['page'] + ' / ' + group['title']) + '</b>')
        for n, item in enumerate(group['points'], 1):
            parts.append(f'<div>第 {n} 条　')
            for key in item['ids']:
                parts.append(f'<button type="button" data-fact="{h(key)}">{h(key)}</button>')
            parts.append('</div>')
        parts.append('</div>')
    parts.append('</details></section>')
    return ''.join(parts)


def options(values):
    return ''.join(f'<option value="{i}">{h(label)}</option>' for i, label in values)


def controls(graphs):
    tasks = options((i, g['title']) for i, g in enumerate(graphs))
    title = (f'<select id="rb-task" aria-label="切换用户任务">{tasks}</select>'
             if len(graphs) > 1 else f'<h1>{h(graphs[0]["title"])}</h1>')
    return f'''<div class="rb-tools">{title}
<div class="rb-actions">
<span class="rb-help">点节点看去向，点连线文字查依据</span>
<select id="rb-path" aria-label="高亮流程分支"><option value="">全部分支</option></select>
<button id="rb-clear" type="button" disabled>清除</button>
<div class="rb-zoom">
<button id="rb-less" aria-label="缩小流程图" type="button">−</button>
<button id="rb-reset" aria-label="恢复原始宽度" type="button">100%</button>
<button id="rb-more" aria-label="放大流程图" type="button">＋</button></div>
<button id="rb-fit" type="button" aria-pressed="false">一屏全图</button></div></div>'''


def comparison(d):
    # Only built from explicitly requested audit data. Do not infer a pass from absent checks.
    checks = {c['id']: c for c in d['checks']}
    parts = ['<section class="rb-topic" id="rb-compare"><h2>原稿核对</h2>',
             '<table><thead><tr><th>预期</th><th>结论</th><th>实现依据与验证</th></tr></thead><tbody>']
    for r in d['expectations']:
        key = r['id']
        title = ' · '.join(filter(None, [r.get('when'), r['text']]))
        parts.append(f'<tr><th scope="row">{h(title)}</th><td>{h(d["decisions"][key])}</td><td>')
        linked = d['index']['by_expected'].get(key, [])
        for check in linked:
            c = checks[check]
            parts.append(f'<p><b>{h(c["result"])}</b>　{h(c["reason"])}　{h(c["probe"])}</p>')
        if not linked:
            parts.append('待核实')
        parts.append(f'<button data-expected="{h(key)}" type="button">查看原文与依据</button></td></tr>')
    if not d['expectations']:
        parts.append('<tr><td colspan="3">尚未拆分原文，暂无判断。</td></tr>')
    parts.append('</tbody></table><button data-page="reverse" type="button">从实现反查原文</button></section>')
    return ''.join(parts)


def page_sizes(markup):
    """One complete, zoomable vector per print sheet, regardless of graph depth."""
    styles = []
    for i, (width, height) in enumerate(re.findall(
            r'class="rb-graph wide" width="([0-9]+)" height="([0-9]+)"', markup)):
        w, hgt = int(width), int(height)
        scale = min(1.35, 1500 / w, 5200 / hgt)
        sw, sh = round(w * scale), round(hgt * scale)
        page_width = max(sw, 610)
        # Bound long project titles without cropping any nodes.
        styles.append(f'@page rbMap{i}{{size:{page_width+68}px {sh+165}px;margin:28px}}'
                      f'.rb-figure[data-task="{i}"]{{page:rbMap{i}}}'
                      f'#rb-book .rb-figure[data-task="{i}"] .wide{{width:{sw}px;max-height:none}}')
    return '@media print{' + ''.join(styles) + '}'


def render(d):
    view = d['guide']['reader']
    graphs, chapters, meta = view['diagrams'], view['features'], d['meta']
    titles = {g['id']: g['title'] for g in graphs}
    nav = '<a href="#rb-start">交互全图</a><a href="#rb-product">功能需求</a>'
    if d['documents']:
        nav += '<a href="#rb-compare">原稿核对</a>'
    scope = '整仓' if meta['scope'] == '.' else meta['scope']
    scope = ' · '.join(filter(None, [scope, meta['topic']]))
    pieces = [f'<main id="rb-book"><nav><div><strong>{h(meta["title"])}</strong>{nav}'
              f'<small title="{h(scope)}">{h(scope)}</small></div></nav><div class="rb-paper">']
    if d['progress']['pending']:
        pieces.append('<p class="rb-warning">阶段结果，仍有未完成项。<button data-page="issues" type="button">查看范围</button></p>')
    if graphs:
        pieces += ['<section id="rb-start" class="rb-maps">', controls(graphs)]
        for i, g in enumerate(graphs):
            parts = [f'<div class="rb-figure" data-task="{i}"' + (' hidden' if i else '') + '>',
                     f'<h2 class="rb-print">{h(meta["title"])}　/　{h(g["title"])}</h2>',
                     '<div class="rb-canvas" tabindex="0" role="region" aria-label="可缩放的交互全图">',
                     '<div class="rb-surface">', diagram_svg(g, f'd{i}'), diagram_svg(g, f'm{i}', compact=True),
                     '</div></div></div>']
            pieces.extend(parts)
        pieces.append('</section>')
    else:
        pieces.append('<section id="rb-start"><h1>交互全图</h1><p>尚无可用的连续交互。未证实的步骤不作连线。</p></section>')
    pieces.append('<div id="rb-product" class="rb-product"><div class="rb-directory"><h1>功能需求</h1>')
    if len(chapters) > 1:
        items = options((i, f'{i:02d}　{c["title"]}') for i,c in enumerate(chapters,1))
        pieces.append('<select aria-label="定位功能" id="rb-contents"><option value="">选择功能</option>' + items + '</select>')
    pieces.append('</div>')
    if not chapters:
        pieces.append('<p>尚无可用的行为记录。</p>')
    for i, chapter in enumerate(chapters, 1):
        pieces.append(requirements(chapter, i, titles))
    pieces.append('</div>')
    if d['documents']:
        pieces.append(comparison(d))
    note = ('包含运行记录，具体范围见对应依据。' if d['guide']['runtimes']
            else '根据静态证据整理，未经运行验收。')
    pieces.append(f'<div class="rb-end"><span>{h(scope)}　·　{note}</span>'
                  '<button data-page="home" type="button">技术资料与复核记录</button></div></div></main>')
    return ''.join(pieces)
