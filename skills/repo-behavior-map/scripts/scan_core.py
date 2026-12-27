#!/usr/bin/env python3
"""Read-only, offline source inventory. Python 3.9+, POSIX (dir_fd + O_NOFOLLOW)."""

from collections import Counter, defaultdict
import hashlib

import os
from pathlib import Path
import re
import stat


# Deliberately avoid reading arbitrary files, external links and credential stores.
LIMIT = 4 * 1024 * 1024
EXCLUDED = set("""
.git .hg .svn .idea .vscode .gradle .kotlin .cxx .cache .venv venv __pycache__
.pytest_cache .mypy_cache .tox .next .nuxt .turbo .dart_tool .build .codegraph
.gitnexus node_modules vendor Pods target dist out coverage DerivedData .codewiki .rbm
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
        'Text': 'txt', 'SwiftUI': 'swiftui',
        'Shell': 'sh zsh bash', 'CMake': 'cmake', 'Markdown': 'md mdx markdown',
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


def scan(root_fd, scope, batch_size, on_text=None):
    files, unknown, skipped, large = [], [], [], []
    markers = defaultdict(list)

    def reject(rel, reason, category=skipped):
        category.append(dict(path=rel, reason=reason))

    def walk(fd, folder, inherited):
        names = sorted(os.listdir(fd))
        regular, children = [], []
        for name in names:
            rel = str(folder / name)
            if re.search(r'[\x00-\x1f\x7f\ud800-\udfff\\]', name):
                reject(ascii(rel), '特殊路径字符')
                continue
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
                    source = data.decode('utf-8')
                except UnicodeDecodeError:
                    reject(rel, '非 UTF-8 文本', unknown)
                    continue
                lines = data.count(b'\n') + int(bool(data) and not data.endswith(b'\n'))
                if lines >= 1000 or len(data) >= 1024 * 1024:
                    large.append(rel)
                files.append(dict(path=rel, language=language, lines=lines, bytes=len(data),
                                  module=module, sha256=hashlib.sha256(data).hexdigest()))
                if on_text:
                    on_text(files[-1], source)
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


