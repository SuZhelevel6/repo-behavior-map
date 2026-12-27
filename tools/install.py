#!/usr/bin/env python3
"""Install one live user-scope symlink. Never copy over, merge, or delete a skill tree."""
import argparse
import hashlib
import os
from pathlib import Path
import stat
import sys
import tempfile

NAME = "repo-behavior-map"
ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "skills" / NAME


def require(ok, message):
    if not ok:
        raise ValueError(message)


def tree(directory):
    """Include hidden files and empty directories when deciding if adoption is safe."""
    items = {}
    for f in sorted(directory.rglob("*")):
        key = f.relative_to(directory).as_posix()
        mode = f.lstat().st_mode
        if stat.S_ISDIR(mode):
            items[key] = None
        elif stat.S_ISREG(mode):
            items[key] = hashlib.sha256(f.read_bytes()).hexdigest()
        else:
            raise ValueError(f"不接管符号链接或特殊文件 {f}")
    return items


def at_source(link, source):
    return link.is_symlink() and link.resolve() == source.resolve()


def configure(source, home, operation, backups=None):
    require(os.name == "posix", "本项目的目录链接支持 macOS 和 Linux。")
    home = home.expanduser().resolve()
    source = source.resolve()
    dest = home / "skills" / NAME
    require((source / "SKILL.md").is_file() and (source / "scripts/rbm.py").is_file(),
            "找不到完整的 Skill 目录。")
    parent = dest.parent.resolve()
    require(source != parent and source not in parent.parents and parent / NAME != source,
            "安装位置和 Git 源码位置不能互相包含。")
    if at_source(dest, source):
        if operation == "unlink":
            dest.unlink()
            print(f"已移除安装链接，保留源码 {source}")
        else:
            require((dest / "SKILL.md").samefile(source / "SKILL.md"), "文件未指向同一对象。")
            print(f"链接有效 {dest} -> {source}")
        return
    if operation == "unlink" and not os.path.lexists(dest):
        print("没有需要移除的链接。")
        return
    require(operation not in {"check", "unlink"},
            f"安装位置未链接到本仓库，已保持原状 {dest}")
    if dest.is_symlink():
        require(not dest.exists() and operation == "repair",
                f"已有其他链接 {dest}，请先核对来源。只有失效的链接可用 --repair 修复。")
        with tempfile.TemporaryDirectory(prefix=".rbm-link-", dir=parent) as tmp:
            replacement = Path(tmp) / NAME
            replacement.symlink_to(source, target_is_directory=True)
            require(dest.is_symlink() and not dest.exists(), "原链接发生变化，取消切换。")
            os.replace(replacement, dest)
        print(f"已修复失效链接 {dest} -> {source}")
        return
    saved = None
    if os.path.lexists(dest):
        require(dest.is_dir() and operation == "adopt",
                f"{dest} 已存在。请先核对内容；仅内容完全一致的普通目录可以使用 --adopt。")
        require(source != dest.resolve() and dest.resolve() not in source.parents,
                "源码位于旧安装目录内，不能迁移。")
        expected = tree(source)
        require(tree(dest) == expected, "安装目录与源码有差异，已停止。请先保留并合并现有改动。")
        depot = (backups or home / "skill-backups").expanduser().resolve()
        require(parent != depot and parent not in depot.parents and
                source != depot and source not in depot.parents,
                "备份目录应在扫描目录与源码之外。")
        depot.mkdir(parents=True, exist_ok=True, mode=0o700)
        require(depot.stat().st_dev == dest.stat().st_dev, "备份目录需与安装目录位于同一卷。")
        saved = Path(tempfile.mkdtemp(prefix=NAME + "-", dir=depot)) / NAME
        dest.rename(saved)
        print(f"已保留原安装目录 {saved}", flush=True)
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        if saved is not None:
            require(tree(saved) == expected, "切换期间原安装内容发生变化。")
        dest.symlink_to(source, target_is_directory=True)
        require((dest / "SKILL.md").samefile(source / "SKILL.md"), "安装后检查未通过。")
    except BaseException:
        if at_source(dest, source):
            dest.unlink()
        if saved and not os.path.lexists(dest):
            saved.rename(dest)
        raise
    print(f"已链接 {dest} -> {source}")


def main():
    parser = argparse.ArgumentParser(description="把 Codex 用户级安装目录链接到本仓库。")
    parser.add_argument("--codex-home", type=Path,
                        default=Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex"))
    parser.add_argument("--backup-dir", type=Path, help="接管旧安装时另存原目录的位置")
    group = parser.add_mutually_exclusive_group()
    for flag, desc in (("check", "只检查链接"), ("adopt", "接管与源码完全一致的安装，保留原目录"),
                       ("unlink", "仅移除本仓库创建的同目标链接"), ("repair", "仓库移动后修复失效链接")):
        group.add_argument("--" + flag, action="store_const", const=flag, dest="operation", help=desc)
    args = parser.parse_args()
    try:
        configure(SOURCE, args.codex_home, args.operation, args.backup_dir)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"操作未完成，{exc}\n")


if __name__ == "__main__":
    main()
