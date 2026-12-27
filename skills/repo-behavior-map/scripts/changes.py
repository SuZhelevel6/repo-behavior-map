#!/usr/bin/env python3
"""Compare two same-scope inventories and flag evidence that needs review."""
import argparse
import json
from pathlib import Path
import sys
from render import read_json, validate, check

def get(folder, name):
    path = folder / name
    check(not folder.is_symlink() and not path.is_symlink(), '不允许符号链接')
    return read_json(path)

def run(old, new):
    before = get(old,'inventory.json')
    rules = get(old,'rules.json')
    after = get(new,'inventory.json')
    validate(before, rules)
    check(before['scope'] == after['scope'], '范围不同，请分开审阅，不将范围缩小解释为删除')
    validate(after, dict(title='预检', scope=after['scope'], revision='待核实',rules=[], gaps=[]))
    def fingerprints(data):
        return {f['path']:f['sha256'] for f in data['files']}
    left, right = fingerprints(before), fingerprints(after)
    added = sorted(right.keys()-left.keys())
    missing = sorted(left.keys()-right.keys())
    changed = sorted(p for p in left.keys() & right.keys() if left[p] != right[p])
    touched = set(changed+missing)
    direct, neighbors = {}, set()
    for r in rules['rules']:
        evidence = {e['path'] for e in r['evidence']} & touched
        if evidence:
            direct[r['id']] = sorted(evidence)
            neighbors.update(r['related'])
    for r in rules['rules']:
        if set(r['related']).intersection(direct):
            neighbors.add(r['id'])
    result = dict(scope=before['scope'], previous=rules['revision'], added=added,
        changed=changed, missing_from_inventory=missing, review_direct=direct,
        review_one_hop=sorted(neighbors-direct.keys()),
        other_changed_files=sorted(touched-{p for paths in direct.values() for p in paths}),
        note='只按清单中的文件内容及显式一跳关系提示复查。新入口、未记录依赖、配置与此前漏项仍需另查。未入新清单不一定代表已删除。')
    with (new/'changes.json').open('x',encoding='utf-8') as out:
        json.dump(result,out,ensure_ascii=False,indent=2)
        out.write(chr(10))
    print('已生成 changes.json。新增 %d，内容变化 %d，不再入选 %d，直接复查 %d 条，关联复查 %d 条。' %
          (len(added),len(changed),len(missing),len(direct),len(result['review_one_hop'])))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old',type=Path)
    parser.add_argument('new',type=Path)
    args=parser.parse_args()
    try:
        run(args.old,args.new)
    except (OSError,TypeError,KeyError,ValueError) as err:
        sys.exit('比对失败，'+str(err))
