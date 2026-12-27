#!/usr/bin/env python3
"""Validate the local evidence ledger and write standalone HTML and Markdown."""
import argparse
from html import escape
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
from tempfile import NamedTemporaryFile
from urllib.parse import quote

STATES = ('源码确认', '运行确认', '待核实')
STEPS = [('event', '触发'), ('when', '条件'), ('action', '动作'), ('outcome', '反馈')]
METRICS = [('files', '候选文件'), ('lines', '文本行'), ('modules', '工程分组'),
           ('batches', '批次'), ('unknown', '未识别'), ('skipped', '跳过')]
NOTE = '分母仅含当前范围已盘点的文件。文件数、证据引用数均不能代表需求或交互逻辑的覆盖率。'
BOUNDARY = '报告校验引用的文件与行号范围，未独立验证业务结论或运行结果。'


def check(condition, message):
    if not condition:
        raise ValueError(message)


def object_from_pairs(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs), 'JSON 中有重复键')
    return obj


def read_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=object_from_pairs)
    except ValueError as exc:
        raise ValueError(f'{path.name} 格式错误，{exc}') from exc


def fields(obj, keys, at):
    check(isinstance(obj, dict), f'{at} 必须是对象')
    for key in keys.split():
        check(key in obj, f'{at} 缺少字段 {key}')


def text(value, at):
    check(isinstance(value, str) and value.strip(), f'{at} 应为非空字符串')
    check(not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]', value), f'{at} 含非法字符')
    return value


def array(value, at, strings=False):
    check(isinstance(value, list), f'{at} 应为数组')
    if strings:
        for index, item in enumerate(value):
            text(item, f'{at}[{index}]')
    return value


def natural(value, at):
    check(type(value) is int and value >= 0, f'{at} 应为非负整数')
    return value


def relative(path, at):
    text(path, at)
    p = PurePosixPath(path)
    check(not p.is_absolute() and str(p) == path and '..' not in p.parts
          and '\\' not in path and not re.match(r'^[A-Za-z]:', path)
          and not re.search(r'[\r\n\t]', path), f'{at} 需要规范的仓库相对路径')
    return p


def validate(inventory, data):
    fields(inventory, 'scope summary files', 'inventory')
    fields(data, 'title revision scope rules gaps', 'rules.json')
    for key in ('title', 'revision', 'scope'):
        text(data[key], key)
    if 'public_github' in data:
        name = text(data['public_github'], 'public_github')
        check(re.fullmatch(r'[A-Za-z0-9_-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*', name)
              and re.fullmatch('[a-fA-F0-9]{40}', data['revision']), '公开源码链接需要 owner/repo 和完整提交号')
    scope = relative(inventory['scope'], 'inventory.scope')
    check(inventory['scope'] == data['scope'], 'rules.scope 和 inventory.scope 不一致')
    summary = inventory['summary']
    fields(summary, ' '.join(key for key, _ in METRICS), 'inventory.summary')
    for key, _ in METRICS:
        natural(summary[key], f'summary.{key}')
    files = {}
    for i, entry in enumerate(array(inventory['files'], 'files')):
        at = f'files[{i}]'
        fields(entry, 'path lines batch module sha256', at)
        path = entry['path']
        p = relative(path, at + '.path')
        check(p != PurePosixPath('.') and (scope in p.parents or scope == p),
              f'{at} 不在指定范围内')
        check(path not in files, f'{at} 文件重复')
        for key in ('batch', 'module', 'sha256'):
            text(entry[key], f'{at}.{key}')
        files[path] = natural(entry['lines'], at + '.lines')
    check(summary['files'] == len(files), 'summary.files 与文件清单数量不一致')
    array(data['gaps'], 'gaps', True)
    ids = {}
    refs = set()
    for i, rule in enumerate(array(data['rules'], 'rules')):
        at = f'rules[{i}]'
        fields(rule, 'id feature event when action outcome status evidence related open', at)
        for key in ('id', 'feature', 'event', 'when', 'action', 'outcome', 'status'):
            text(rule[key], f'{at}.{key}')
        ident = rule['id']
        check(ident == ident.strip() and not re.search(r'[\r\n\t]', ident), f'{at}.id 格式不规范')
        check(ident not in ids, f'{at}.id 重复，{ident}')
        ids[ident] = i
        check(rule['status'] in STATES, f'{at}.status 应为源码确认、运行确认或待核实')
        array(rule['open'], at + '.open', True)
        array(rule['related'], at + '.related', True)
        evidence = array(rule['evidence'], at + '.evidence')
        check(evidence or rule['status'] == '待核实', f'{at} 的确认结论缺少证据')
        for j, ref in enumerate(evidence):
            place = f'{at}.evidence[{j}]'
            fields(ref, 'path start end', place)
            path = text(ref['path'], place + '.path')
            check(path in files, f'{place} 文件不在清单内，{path}')
            start = natural(ref['start'], place + '.start')
            end = natural(ref['end'], place + '.end')
            check(1 <= start <= end <= files[path],
                  f'{place} 行号超出范围，{path} 共 {files[path]} 行，引用 {start}–{end}')
            refs.add(path)
    for rule in data['rules']:
        for target in rule['related']:
            check(target in ids, f'{rule["id"]} 关联了不存在的规则 {target}')
    return ids, len(refs)


def one_line(value):
    return re.sub(r'[\r\n\t\u2028\u2029]+', ' ', value)


def md(value):
    # Escape raw HTML and Markdown control characters, including embedded links.
    s = escape(one_line(value), quote=False)
    return re.sub(r'([\\`*_{}\[\]()#+!|~$])', r'\\\1', s)


def ref_label(ref):
    suffix = '' if ref['end'] == ref['start'] else f'-{ref["end"]}'
    return f'{ref["path"]}:{ref["start"]}{suffix}'


def source_ref(ref, data, web):
    label = '<code>'+escape(ref_label(ref))+'</code>' if web else md(ref_label(ref))
    if 'public_github' not in data:
        return label
    path = quote(ref['path'], safe='/')
    url = f'https://github.com/{data["public_github"]}/blob/{data["revision"]}/{path}#L{ref["start"]}-L{ref["end"]}'
    if web:
        return f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{label}</a>'
    return f'[{label}]({url})'


def markdown(data, summary, ids, cited):
    rules = data['rules']
    rows = ['# ' + md(data['title']), '', '版本　' + md(data['revision']),
            '', '分析范围　' + md(data['scope']), '',
            '　·　'.join(f'{summary[k]} {label}' for k, label in METRICS), '',
            f'有规则证据引用的文件　{cited} / {summary["files"]}　·　规则 {len(rules)} 条', '',
            '> ' + NOTE + BOUNDARY, '', '## 功能索引', '']
    if not rules:
        rows.append('仅有文件盘点，尚无业务规则。')
    for r in rules:
        rows.append(f'- [{md(r["id"])} · {md(r["feature"])} · {md(r["event"])}](#rule-{ids[r["id"]]+1})　{r["status"]}')
    rows += ['', '## 分析缺口', '']
    rows += ['- ' + md(x) for x in data['gaps']] or ['暂无登记项，不代表没有遗漏。']
    for i, rule in enumerate(rules, 1):
        rows += ['', f'<a id="rule-{i}"></a>', '', f'## {md(rule["id"])} · {md(rule["feature"])}',
                 '', '**' + rule['status'] + '**', '']
        rows += [f'- {label}　{md(rule[k])}' for k, label in STEPS]
        rows += ['', '### 代码证据', '']
        rows += ['- ' + source_ref(e, data, False) for e in rule['evidence']] or ['暂无代码证据。']
        if rule['related']:
            rows += ['', '关联规则　' + '、'.join(f'[{md(x)} · {md(rules[ids[x]]["event"])}](#rule-{ids[x]+1})' for x in rule['related'])]
        rows += ['', '### 待核实项', '']
        rows += ['- ' + md(x) for x in rule['open']] or ['暂无登记项。']
    return '\n'.join(rows) + '\n'


CSS = """
:root{--ink:#153348;--muted:#4b6572;--line:#d7e4e6;--green:#006856;--mint:#ecf8f3;--light:#f2f6f9}
*{box-sizing:border-box}
body{font:16px/1.7 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;
color:var(--ink);background:#fff;margin:0;overflow-wrap:anywhere}
main{max-width:1120px;padding:40px 30px 68px;margin:auto}
header{border-top:4px solid var(--green);padding:24px 0 8px}
h1,h2,h3,p{margin:0}h1{font-size:clamp(26px,3vw,36px);line-height:1.35;margin:7px 0 12px}
h2{font-size:21px;line-height:1.45}h3{font-size:15px;margin:18px 0 6px}
small,.note,footer{font-size:13px;color:var(--muted)}
.cap{font-size:13px;letter-spacing:.06em;font-weight:650;color:var(--green)}
.meta{color:var(--muted);font-size:14px}
.metrics{display:flex;gap:12px 26px;flex-wrap:wrap;margin:16px 0 4px;border-top:1px solid var(--line);padding-top:16px}
.metrics div{display:grid;font-size:13px;color:var(--muted)}
.metrics b{font-size:21px;font-weight:600;color:var(--ink);font-variant-numeric:tabular-nums}
.note{margin:10px 0 16px}details{background:var(--light);padding:12px 18px;margin:6px 0 24px;border-radius:8px}
summary{font-size:15px;font-weight:600;cursor:pointer}ul{padding-left:21px;margin:6px 0}
.filters{display:grid;grid-template-columns:2fr 3fr;gap:18px;padding:14px 0 18px;border-top:1px solid var(--line)}
label{display:grid;gap:5px;min-width:0;font-size:13px;color:var(--muted)}
select{max-width:100%;min-width:0;width:100%;font:inherit;font-size:15px;color:var(--ink);
border:1px solid #b6c9d0;border-radius:7px;background:white;padding:10px;cursor:pointer}
[hidden]{display:none!important}article{padding-top:10px;margin-bottom:20px}
.head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.tag{background:var(--mint);color:var(--green);font-size:13px;border-radius:6px;padding:4px 10px}
.tag.pending{background:#fff2db;color:#81490e}
.flow{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:26px;list-style:none;padding:0;margin:20px 0}
.flow li{padding:15px;border-radius:8px;background:var(--light);position:relative;font-size:15px}
.flow li:last-child{background:var(--mint)}
.flow li:not(:last-child)::after{content:'→';position:absolute;left:100%;width:26px;text-align:center;top:50%;transform:translateY(-50%);color:var(--green);font-size:19px}
.flow b{display:block;color:var(--green);font-size:13px;margin-bottom:5px}
code{font:13px/1.7 ui-monospace,SFMono-Regular,Consolas,monospace}
a{color:var(--green);text-underline-offset:4px}
.evidence{list-style:none;padding:0} .related{display:flex;gap:12px;flex-wrap:wrap;font-size:15px}
.matrix{background:transparent;padding:0;margin-bottom:20px}.matrix a{display:grid;grid-template-columns:minmax(98px,1fr) 2fr 2fr;gap:18px;padding:9px 8px;font-size:14px;align-items:center;color:var(--ink);text-decoration:none;border-bottom:1px solid var(--line)}.matrix a:hover{background:var(--light)}.matrix b{font-weight:500;text-decoration:underline;color:var(--green);text-underline-offset:4px}.matrix summary{padding-bottom:6px}.matrix small{display:block}
@media(max-width:680px){.matrix a{grid-template-columns:1fr;gap:4px}}
footer{padding-top:16px;margin-top:30px;border-top:1px solid var(--line)}
@media(max-width:740px){main{padding:20px 16px 42px}.filters,.flow{grid-template-columns:minmax(0,1fr)}
.flow li:not(:last-child)::after{content:'↓';top:100%;left:calc(50% - 13px);line-height:26px;transform:none}
.metrics{gap:12px 22px}article{text-align:start}}
@media print{main{padding:0}.filters{display:none!important}article[hidden],article{display:block!important;break-inside:avoid}
article{border-top:1px solid var(--line)}.flow{grid-template-columns:repeat(4,minmax(0,1fr))}.flow li:not(:last-child)::after{display:none}}
"""

SCRIPT = """
(() => {
 const nodes = Array.from(document.querySelectorAll('article'));
 if(!nodes.length) return;
 const feat = document.getElementById('feature');
 const rule = document.getElementById('rule');
 const byId = new Map(nodes.map(a => [a.id,a]));
 const groups = new Map();
 for(const a of nodes){
    const f=a.dataset.feature;
    if(!groups.has(f)) groups.set(f,[]);
    groups.get(f).push(a);
 }
 function show(node){
   for(const a of nodes) a.hidden = a!==node;
   const key = node.dataset.feature;
   if(feat.value!==key || !rule.options.length){
      feat.value=key;
      rule.replaceChildren();
      for(const a of groups.get(key)) rule.add(new Option(a.dataset.name,a.id));
   }
   rule.value=node.id;
 }
 function go(node){
    show(node);
    if(location.hash!=='#'+node.id) {
      try {history.replaceState(null,'','#'+node.id)}
      catch {location.hash=node.id}
    }
 }
 function sync(){
   if(location.hash==='#top' && rule.options.length) return;
   const selected = byId.get(location.hash.slice(1));
   show(selected || nodes[0]);
   if(selected) selected.scrollIntoView({block:'start'});
 }
 feat.addEventListener('change',()=>go(groups.get(feat.value)[0]));
 rule.addEventListener('change',()=>go(byId.get(rule.value)));
 window.addEventListener('hashchange',sync);
 sync();
 document.querySelector('.filters').hidden=false;
})();
"""


def html_page(data, summary, ids, cited):
    h = escape
    rules = data['rules']
    groups = dict.fromkeys(r['feature'] for r in rules)
    groups = {name: i for i, name in enumerate(groups)}
    title = h(data['title'])
    chunks = ['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">',
              '<meta name="viewport" content="width=device-width,initial-scale=1">',
              '<meta http-equiv="Content-Security-Policy" content="default-src \x27none\x27; '
              'style-src \x27unsafe-inline\x27; script-src \x27unsafe-inline\x27; base-uri \x27none\x27">',
              f'<title>{title}</title><style>{CSS}</style></head><body><main id="top">',
              '<header><div class="cap">项目行为分析　/　' + h(data['revision']) + '</div>',
              f'<h1>{title}</h1><div class="meta">分析范围　{h(data["scope"])}</div>',
              '<div class="metrics">']
    for k, name in METRICS:
        chunks.append(f'<div><b>{summary[k]:,}</b>{name}</div>')
    chunks += [f'<div><b>{len(groups)}</b>功能</div><div><b>{len(rules)}</b>规则</div>',
               f'<div><b>{cited} / {summary["files"]}</b>证据涉及文件</div></div>',
               f'<p class="note">{NOTE}</p></header>']
    if data['gaps']:
        chunks.append(f'<details open><summary>分析缺口 · {len(data["gaps"])}</summary><ul>')
        chunks.extend(f'<li>{h(g)}</li>' for g in data['gaps'])
        chunks.append('</ul></details>')
    else:
        chunks.append('<p class="note">暂未登记分析缺口，不代表没有遗漏。</p>')
    if rules:
        chunks.append('<details class="matrix"><summary>全部分支对照 · 选中规则查看证据</summary>')
        for i, r in enumerate(rules, 1):
            chunks.append(f'<a href="#rule-{i}"><span><b>{h(r["id"])}</b><small>{h(r["feature"])}</small></span>'
                          f'<span>{h(r["event"])}<small>{h(r["when"])}</small></span>'
                          f'<span>{h(r["outcome"])}<small>{h(r["status"])}</small></span></a>')
        chunks.append('</details>')
        chunks.append('<div class="filters" hidden><label>业务功能<select id="feature">')
        chunks.extend(f'<option value="{idx}">{h(name)}</option>' for name, idx in groups.items())
        chunks.append('</select></label><label>规则与触发事件<select id="rule"></select></label></div>')
    else:
        chunks.append('<p>仅有文件盘点，尚无业务规则。</p>')
    for i, r in enumerate(rules, 1):
        state = r['status']
        tag = 'tag pending' if state == '待核实' else 'tag'
        ident = h(r['id'])
        chunks += [f'<article id="rule-{i}" data-feature="{groups[r["feature"]]}" '
                   f'data-name="{ident} · {h(one_line(r["event"]))}">',
                   f'<div class="head"><h2>{ident} · {h(r["feature"])}</h2>'
                   f'<span class="{tag}">{state}</span></div><ol class="flow">']
        chunks.extend(f'<li><b>{label}</b>{h(r[k])}</li>' for k, label in STEPS)
        chunks.append('</ol><h3>代码证据</h3><ul class="evidence">')
        chunks.extend(f'<li>{source_ref(ref, data, True)}</li>' for ref in r['evidence'])
        chunks.append('</ul>')
        if not r['evidence']:
            chunks.append('<small>暂无代码证据。</small>')
        if r['related']:
            chunks.append('<h3>关联规则</h3><div class="related">')
            chunks.extend(f'<a href="#rule-{ids[x]+1}">{h(x)} · {h(rules[ids[x]]["event"])}</a>'
                          for x in r['related'])
            chunks.append('</div>')
        chunks.append('<h3>待核实项</h3>')
        if r['open']:
            chunks.append('<ul>')
            chunks.extend(f'<li>{h(item)}</li>' for item in r['open'])
            chunks.append('</ul>')
        else:
            chunks.append('<small>暂无登记项。</small>')
        chunks.append('</article>')
    chunks.append(f'<footer>{BOUNDARY}　<a href="#top">回到开头</a></footer></main>'
                  f'<script>{SCRIPT}</script></body></html>')
    return '\n'.join(chunks) + '\n'


def main():
    parser = argparse.ArgumentParser(description='校验 inventory.json 和 rules.json，生成本地项目分析报告')
    parser.add_argument('outdir', type=Path, metavar='OUTDIR')
    out = parser.parse_args().outdir
    try:
        check(not out.is_symlink(), '报告目录不能是符号链接')
        for name in ('inventory.json', 'rules.json'):
            check(not (out / name).is_symlink(), f'不能读取符号链接 {name}')
        inventory = read_json(out / 'inventory.json')
        data = read_json(out / 'rules.json')
        ids, cited = validate(inventory, data)
        args = (data, inventory['summary'], ids, cited)
        pages = {'report.md': markdown(*args), 'report.html': html_page(*args)}
        for name in pages:
            check(not (out / name).is_symlink(), f'不能写入符号链接 {name}')
        for name, content in pages.items():
            # Replace rather than truncate an existing file, even for hard links.
            tmp = NamedTemporaryFile(dir=out, mode='w', encoding='utf-8', delete=False)
            try:
                with tmp:
                    tmp.write(content)
                os.replace(tmp.name, out / name)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
        print(f'生成 {out / "report.html"} 和 {out / "report.md"}，共 {len(ids)} 条规则。')
    except (ValueError, OSError) as exc:
        print(f'报告生成失败，{exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
