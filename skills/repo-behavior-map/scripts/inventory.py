#!/usr/bin/env python3
"""Read-only, offline source inventory. Python 3.9+, POSIX (dir_fd + O_NOFOLLOW)."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

# Deliberately avoid reading arbitrary files, external links and credential stores.
LIMIT = 4 * 1024 * 1024
EXCLUDED = set("""
.git .hg .svn .idea .vscode .gradle .kotlin .cxx .cache .venv venv __pycache__
.pytest_cache .mypy_cache .tox .next .nuxt .turbo .dart_tool .build .codegraph
.gitnexus node_modules vendor Pods target dist out coverage DerivedData
""".split())
MARKERS = set("""
settings.gradle settings.gradle.kts build.gradle build.gradle.kts pom.xml
package.json deno.json pyproject.toml setup.py setup.cfg go.mod go.work
Cargo.toml Package.swift pubspec.yaml composer.json Gemfile CMakeLists.txt
""".split())
NAMED = {
    'Gemfile': 'Ruby', 'CMakeLists.txt': 'CMake', 'Makefile': 'Make',
    'Dockerfile': 'Docker', 'go.mod': 'Go module', 'go.work': 'Go workspace',
    'setup.cfg': 'INI', 'build.gradle.kts': 'Gradle Kotlin DSL',
    'settings.gradle.kts': 'Gradle Kotlin DSL'
}
LANG = {
    ext: name for name, group in {
        'Kotlin': 'kt kts', 'Java': 'java', 'AIDL': 'aidl', 'Groovy': 'groovy gradle',
        'Scala': 'scala', 'XML': 'xml', 'JavaScript': 'js mjs cjs jsx',
        'TypeScript': 'ts mts cts tsx', 'Vue': 'vue', 'Svelte': 'svelte',
        'HTML': 'html htm', 'CSS': 'css scss sass less', 'Python': 'py pyi',
        'Go': 'go', 'Rust': 'rs', 'Swift': 'swift', 'Objective-C': 'm mm',
        'C': 'c h', 'C++': 'cc cpp cxx hh hpp', 'C#': 'cs', 'F#': 'fs',
        'Dart': 'dart', 'PHP': 'php', 'Ruby': 'rb', 'Lua': 'lua',
        'SQL': 'sql', 'Protobuf': 'proto', 'GraphQL': 'graphql gql',
        'Shell': 'sh zsh bash', 'CMake': 'cmake', 'Markdown': 'md mdx',
        'YAML': 'yml yaml', 'TOML': 'toml', 'JSON': 'json jsonc', 'reStructuredText': 'rst',
        'MSBuild': 'csproj fsproj vbproj'
    }.items() for ext in group.split()
}
BINARY = set('png jpg jpeg gif svg webp avif ico mp3 mp4 m4a webm wav mov apk aab aar jar dex class so a dylib dll exe pyc zip gz tar 7z rar woff woff2 ttf otf pdf db sqlite'.split())
PRIVATE = re.compile(r'(^|[._-])(env|secrets?|credentials?|private|passw(or)?d|tokens?|api[._-]?keys?|service[._-]?accounts?|keystores?|signing|google-services|googleservice-info|id_rsa|id_ed25519)([._-]|$)|\.(pem|key|p12|pfx|jks|cer|crt|der|properties|mobileprovision)$', re.I)
LOCKS = {'package-lock.json', 'yarn.lock', 'pnpm-lock.yaml', 'Cargo.lock', 'go.sum', 'bun.lock', 'composer.lock'}
FLAGS = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
DIR_FLAGS = FLAGS | getattr(os, 'O_DIRECTORY', 0)


def ignore(name, directory, rel):
    if PRIVATE.search(name) or name.lower() in {'.ssh', '.aws', '.gnupg', '.npmrc', '.netrc', '.pypirc'}:
        return '疑似敏感配置'
    if directory and (name in EXCLUDED or (name == 'build' and 'src' not in Path(rel).parts)):
        return '版本管理、工具缓存、依赖或构建目录'
    if not directory and (name in LOCKS or name.endswith(('.min.js', '.min.css', '.map', '.lock'))):
        return '锁文件或生成物'
    return ''


def scan(root_fd, scope, batch_size):
    files, unknown, skipped, large = [], [], [], []
    markers = defaultdict(list)

    def reject(rel, reason, category=skipped):
        category.append(dict(path=rel, reason=reason))

    def walk(fd, folder, inherited):
        names = sorted(os.listdir(fd))
        regular, children = [], []
        for name in names:
            rel = str(folder / name)
            try:
                info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            except OSError:
                reject(rel, '无法读取元数据')
                continue
            isdir = stat.S_ISDIR(info.st_mode)
            reason = ignore(name, isdir, rel)
            if stat.S_ISLNK(info.st_mode):
                reject(rel, '符号链接')
            elif reason:
                reject(rel, reason)
            elif isdir:
                children.append(name)
            elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                reject(rel, '特殊文件或硬链接')
            else:
                regular.append((name, info))
        found = [str(folder / n) for n, _ in regular if n in MARKERS or n.endswith(('.csproj', '.fsproj', '.vbproj'))]
        owner = inherited
        if found:
            owner = str(folder)
            markers[owner].extend(found)
        sub = folder.relative_to(scope).parts
        module = owner or str(scope / sub[0] if sub else scope)
        for name, info in regular:
            rel = str(folder / name)
            ext = Path(name).suffix.lower()[1:]
            language = NAMED.get(name) or LANG.get(ext)
            if info.st_size > LIMIT:
                large.append(rel)
                reject(rel, '超过 4 MiB，未读取')
            elif ext in BINARY:
                reject(rel, '资源、媒体或二进制')
            elif not language:
                reject(rel, '未识别文件类型', unknown)
            else:
                try:
                    child = os.open(name, FLAGS, dir_fd=fd)
                    with os.fdopen(child, 'rb') as src:
                        now = os.fstat(child)
                        if not os.path.samestat(now, info) or now.st_nlink != 1:
                            reject(rel, '扫描期间文件变动')
                            continue
                        data = src.read(LIMIT + 1)
                        if len(data) != info.st_size or os.fstat(child).st_mtime_ns != info.st_mtime_ns:
                            reject(rel, '扫描期间文件变动')
                            continue
                except OSError:
                    reject(rel, '无法读取文件')
                    continue
                if b'\x00' in data:
                    reject(rel, '可能为二进制或非 UTF-8')
                    continue
                try:
                    data.decode('utf-8')
                except UnicodeDecodeError:
                    reject(rel, '非 UTF-8 文本', unknown)
                    continue
                lines = data.count(b'\n') + int(bool(data) and not data.endswith(b'\n'))
                if lines >= 1000 or len(data) >= 1024 * 1024:
                    large.append(rel)
                files.append(dict(path=rel, language=language, lines=lines, bytes=len(data),
                                  module=module, sha256=hashlib.sha256(data).hexdigest()))
        for name in children:
            try:
                child = os.open(name, DIR_FLAGS, dir_fd=fd)
                try:
                    walk(child, folder / name, owner)
                finally:
                    os.close(child)
            except OSError:
                reject(str(folder / name), '无法进入目录')

    walk(root_fd, scope, None)
    grouped = defaultdict(list)
    files.sort(key=lambda f: f['path'])
    for f in files:
        grouped[f['module']].append(f)
    modules, batches = [], []
    for module in sorted(set(grouped) | set(markers)):
        group, ids = grouped[module], []
        for i in range(0, len(group), batch_size):
            subset = group[i:i+batch_size]
            bid = f'B{len(batches)+1:04d}'
            ids.append(bid)
            for f in subset:
                f['batch'] = bid
            batches.append(dict(id=bid, module=module, files=[f['path'] for f in subset],
                                lines=sum(f['lines'] for f in subset)))
        modules.append(dict(id=module, markers=markers[module], files=len(group),
                            lines=sum(f['lines'] for f in group), batches=ids))
    summary = dict(files=len(files), lines=sum(f['lines'] for f in files), modules=len(modules),
                   batches=len(batches), unknown=len(unknown), skipped=len(skipped),
                   languages=dict(sorted(Counter(f['language'] for f in files).items())))
    return dict(schema_version=1, scope=str(scope), batch_size=batch_size, summary=summary,
                modules=modules, batches=batches, files=files, unknown=unknown,
                skipped=skipped, large_files=sorted(large))


def md(data):
    def tag(text):
        return '`' + re.sub(r'[`|\x00-\x1f\x7f]', lambda m: '%%%02X' % ord(m[0]), text) + '`'
    s = data['summary']
    rows = ['# 项目盘点', '', f"分析范围　{tag(data['scope'])}　·　每批最多 {data['batch_size']} 个文件", '',
            f"**{s['modules']:,} 个分组 · {s['files']:,} 个候选文件 · {s['lines']:,} 行文本 · {s['batches']:,} 批**",
            '', '> 本页只统计已识别的文本文件，包含工程配置和文档。未解析调用关系，也不代表需求或交互覆盖率。', '',
            '## 文件类型', '', '　·　'.join(f'{k} {v:,}' for k,v in s['languages'].items()) or '未发现已支持的文件。',
            '', '## 模块与分析批次', '', '优先按最近的工程清单分组，无清单时按范围内顶层目录分组。分组不等于业务模块。', '',
            '| 模块或目录 | 清单 | 文件 | 行数 | 批次 |', '| --- | --- | ---: | ---: | --- |']
    for m in data['modules']:
        ids = m['batches']
        batch = (ids[0]+'–'+ids[-1]) if len(ids)>1 else (ids[0] if ids else '无')
        labels = '、'.join(tag(Path(x).name) for x in m['markers']) or '按目录'
        rows.append(f"| {tag(m['id'])} | {labels} | {m['files']:,} | {m['lines']:,} | {batch} |")
    rows += ['', '## 待核对的范围', '', '每类最多列出 12 项。整批跳过的目录记为一项，未枚举内部文件。', '']
    for key, label in [('large_files','大文件（至少 1,000 行或 1 MiB，超过 4 MiB 未读取）'), ('unknown','未知类型或编码'), ('skipped','排除或无法读取')]:
        items = data[key]
        rows.extend([f'### {label} · {len(items):,} 项', ''])
        for x in items[:12]:
            rows.append('- '+(tag(x) if isinstance(x,str) else tag(x['path'])+'　'+x['reason']))
        if not items:
            rows.append('无。')
        rows.append('')
    rows += ['[完整清单与文件批次](inventory.json)', '']
    return '\n'.join(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('--scope', default='.', type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--batch-size', default=30, type=int)
    a = p.parse_args()
    if os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW') or os.listdir not in os.supports_fd:
        p.error('需要支持目录文件描述符和 O_NOFOLLOW 的 POSIX 平台')
    if a.batch_size < 1 or a.scope.is_absolute() or '..' in a.scope.parts:
        p.error('批大小必须为正整数，范围必须为根目录内的相对目录，不允许 ..')
    if a.root.is_symlink() or not a.root.is_dir():
        p.error('ROOT 必须是实际目录')
    root, out = a.root.resolve(strict=True), a.out.resolve()
    if (out == root or root in out.parents or a.out.is_symlink() or '..' in a.out.parts
            or a.root.absolute() in a.out.absolute().parents
            or any(path.exists() and root.samefile(path) for path in (out, *out.parents))):
        p.error('输出目录必须在 ROOT 外，且不能为符号链接或包含 ..')
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        p.error('输出目录必须位于 ROOT 外且为空')
    fd = os.open(root, DIR_FLAGS)
    try:
        for i, part in enumerate(a.scope.parts):
            if ignore(part, True, str(Path(*a.scope.parts[:i+1]))):
                p.error('指定的范围属于默认排除目录')
            child = os.open(part, DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
        data = scan(fd, a.scope, a.batch_size)
    finally:
        os.close(fd)
    index = md(data).encode('utf-8', 'backslashreplace')
    out.mkdir(parents=True, exist_ok=True)
    if out.resolve() != out or any(out.iterdir()):
        p.error('扫描期间输出目录发生变化')
    with (out/'inventory.json').open('x', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=True, indent=2)
        f.write('\n')
    with (out/'INDEX.md').open('xb') as f:
        f.write(index)
    print(f"已登记 {data['summary']['files']} 个文件，分成 {len(data['batches'])} 批。")


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError) as exc:
        print(f'盘点失败：{exc}', file=sys.stderr)
        sys.exit(2)
