#!/usr/bin/env python3
"""Reproduce the installable payload of a local Git release tag."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "repo-behavior-map"
PAYLOAD = f"skills/{NAME}"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def version(blob):
    match = re.search(rb"""(?m)^VERSION\s*=\s*['"](\d+\.\d+\.\d+)['"]""", blob)
    if not match:
        raise ValueError("找不到 scripts/model.py 的版本常量。")
    return "v" + match[1].decode("ascii")


def collect(tag=None):
    if not tag:
        if git("status", "--porcelain", "--untracked-files=all", "--", PAYLOAD):
            raise ValueError("Skill 有未提交的改动。请先提交，或显式指定要复现的旧标签。")
        tag = version(git("show", f"HEAD:{PAYLOAD}/scripts/model.py"))
        ref = "refs/tags/" + tag
        if git("rev-parse", f"{ref}:{PAYLOAD}") != git("rev-parse", f"HEAD:{PAYLOAD}"):
            raise ValueError("当前源码与同名标签不同，请升级版本并创建新的标签。")
    if not re.fullmatch(r"v\d+\.\d+(?:\.\d+)?", tag):
        raise ValueError("版本标签格式应为 vX.Y.Z 或早期的 vX.Y。")
    commit = git("rev-parse", "--verify", "refs/tags/" + tag + "^{commit}").decode().strip()
    payload = {}
    for line in git("ls-tree", "-rz", commit, "--", PAYLOAD + "/").split(b"\0"):
        if not line:
            continue
        meta, path = line.split(b"\t", 1)
        mode, kind, oid = meta.split()
        path = path.decode("utf-8")
        if kind != b"blob" or mode not in (b"100644", b"100755") or not path.startswith(PAYLOAD + "/"):
            raise ValueError("不支持链接或非普通文件 " + path)
        rel = path[len(PAYLOAD) + 1:]
        if "\\" in rel or any(v.startswith(".") for v in rel.split("/")) or "__pycache__" in rel:
            raise ValueError("拒绝打包隐藏文件或异常路径 " + path)
        if rel != "SKILL.md" and rel.split("/")[0] not in {"agents","scripts","assets","references"}:
            raise ValueError("请检查新增的安装包目录 " + path)
        payload[NAME + "/" + rel] = (git("cat-file", "blob", oid.decode("ascii")), mode)
    if NAME + "/SKILL.md" not in payload:
        raise ValueError("安装包缺少 SKILL.md。")
    model = payload.get(NAME + "/scripts/model.py")
    if model is not None and version(model[0]) != tag:
        raise ValueError("标签与 Skill 的版本号不一致。")
    day = time.gmtime(int(git("show", "-s", "--format=%ct", commit)))[:3]
    return tag, payload, day


def build(dest, tag=None):
    tag, payload, day = collect(tag)
    dest = dest.expanduser().resolve()
    if dest == ROOT / PAYLOAD or ROOT / PAYLOAD in dest.parents:
        raise ValueError("请将安装包保存在 Skill 目录之外。")
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / f"{NAME}-{tag}.zip"
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        staged = Path(tmp) / archive.name
        with zipfile.ZipFile(staged, "w") as z:
            for key, (data, mode) in sorted(payload.items()):
                entry = zipfile.ZipInfo(key, (*day, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = int(mode, 8) << 16
                z.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        with zipfile.ZipFile(staged) as z:
            if z.testzip() or sorted(z.namelist()) != sorted(payload) or any(
                z.read(k) != v[0] for k, v in payload.items()
            ):
                raise ValueError("发布包内容校验失败。")
        if os.path.lexists(archive):
            if archive.is_symlink() or not archive.is_file() or archive.read_bytes() != staged.read_bytes():
                raise ValueError("同名文件已存在且内容不同，未覆盖 " + str(archive))
        else:
            os.link(staged, archive)
    return archive


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="从版本标签重建本地安装包，不联网或上传。")
    p.add_argument("--tag", help="指定历史标签，省略时按当前已提交的 Skill 版本选择")
    p.add_argument("--out", type=Path, default=ROOT / "dist")
    a = p.parse_args()
    try:
        f = build(a.out, a.tag)
        print(hashlib.sha256(f.read_bytes()).hexdigest(), f)
    except (OSError, ValueError, subprocess.CalledProcessError, zipfile.BadZipFile) as e:
        p.exit(2, f"未生成安装包，{e}\n")
