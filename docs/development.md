# 开发与发布

## 只维护 Git 工作树

[可安装目录](../skills/repo-behavior-map) 同时是开发源码和 Codex 的加载目标。`make check-link` 会检查目录指向和 `SKILL.md` 的文件身份。已链接的环境直接读取当前工作树，包括尚未提交的修改。切换分支也会切换实际加载的版本。

```sh
git status --short --branch
make check-link
python3 -B skills/repo-behavior-map/scripts/rbm.py --version
```

用 `git diff v0.4.0 v0.5.0 -- skills/repo-behavior-map` 可直接查看两个历史版本的差异，无需切换工作树。若使用图形化 Git 工具，打开包含本页和 Makefile 的项目根目录。

## 代码边界

| 工作 | 入口与验证 |
| --- | --- |
| 调整触发和用户体验 | [SKILL.md](../skills/repo-behavior-map/SKILL.md) 与 [agents/openai.yaml](../skills/repo-behavior-map/agents/openai.yaml) |
| 盘点、读取与脱敏 | `scan_core.py`、`sources.py`、`discovery.py`。尤其要验证严格目录之外的文件不会被读取。 |
| 追踪接收端与生成端 | `reach_scan.py` 提供静态候选，`paths.py` 回放模型。实际语义见 [可达性约定](../skills/repo-behavior-map/references/reachability.md)。 |
| 修改记录或迁移 | `model.py`、`records.py`、`workspace.py`、`handoff.py`。更新 [记录契约](../skills/repo-behavior-map/references/contract.md)，保留旧版真实数据的迁移测试。 |
| 离线阅读与打包 | `edition.py`、`documents.py`、`publish.py`、`delivery.py`、`verify.py`、`assets/`。交付物由同一份已校验记录生成。 |

## 测试

仅需 Git 和 Python 3.9+ 标准库。内置全文检索对照还需要 SQLite 的 FTS4 支持。可指定第二个解释器交叉验证。

```sh
make test
make PYTHON=python3.13 test
python3 -B -m unittest discover -s tests -p 'test_project.py' -v
```

项目管理测试使用独立的临时 Codex 目录和临时 Git 仓库，不写真实安装。沿用旧测试时可以显式设置 `RBM_PACKAGE` 指向另一份可安装目录。提交前注意清除这个环境变量，避免误测别的副本。

更改用户行为分析或交互界面时，另用公开样例或虚构输入验证一次整仓和一次限目录分析。检查 HTML 的页面选择、分支回退、见证来源与移动设备布局，解压输出包执行 `python3 -B verify.py`。不要提交用户样例、原始工作数据库、密钥或测试产生的大文件。

## 版本策略

- 主分支为 `main`。提交代码时附上功能和验证依据，使用 `git diff --cached --check` 复查新增修改。
- `v0.2`、`v0.4.0`、`v0.5.0` 是按已有 ZIP 导入的源码快照。旧包的试用文档和示例不在安装目录中。历史版本的示例已做通用化处理，作者和标签统一使用项目标识。运行逻辑与原版本一致，重新打包的校验值可能不同。仓库工具、开发文档和测试在这些快照之后加入。
- 当前技能版本号来自 `skills/repo-behavior-map/scripts/model.py` 的 `VERSION`，同时参与底稿兼容性检查。升级时先评估已有状态库和 `review.json` 能否恢复。若格式发生变化，需要同步迁移代码和测试。
- 仅调整仓库工具、项目 README 等安装目录外文件时，Skill 的发布版本可保持不变。已经交付的标签不要移动或复用。

一次新版本发布示例，版本号应与本次实际修改匹配。先修改版本常量和必要的兼容逻辑，再执行下列操作。

```sh
make test
git add -- skills/repo-behavior-map tests docs tools README.md Makefile
git diff --cached --check
git diff --cached --stat
git commit -m "发布项目行为分析 Skill v0.5.1"
git tag -a v0.5.1 -m "项目行为分析 Skill v0.5.1"
make release
```

打包工具只读取标签中的 `skills/repo-behavior-map/`，不包含安装链接、Git 元数据、维护工具、测试和工作区输出。默认模式会拒绝未提交的 Skill 修改或标签与当前源码不一致的情况。指定旧标签时可在不切换分支的情况下重建已发布的安装内容。

```sh
python3 -B tools/release.py --tag v0.5.0
git log --oneline --decorate
git remote -v
```

## 更换机器或移动目录

迁移完整仓库可使用离线 Git 包。先在源仓库运行 `git bundle create ../repo-behavior-map.bundle --all`，再在目标机器执行下列操作。

```sh
git clone repo-behavior-map.bundle repo-behavior-map
cd repo-behavior-map
make install
make check-link
```

Git 从离线包克隆后可能将包路径保存为 `origin`。该路径不是托管服务。首次接管已有同版本普通安装可用 `make adopt`。备份默认保存在 Codex 用户目录的 `skill-backups/` 中；若有差异，请先核对改动。

同一台机器上移动仓库时，若旧路径依然存在，先在旧仓库 `make unlink`。若旧位置已失效，在新仓库 `make repair-link`。整个工作流不自动上传代码，不修改全局 Git 设置。
