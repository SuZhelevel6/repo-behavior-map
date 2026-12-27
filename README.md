# repo-behavior-map · 项目行为分析

这个 Codex Skill 面向需要接手旧项目、梳理交互和对照需求的开发者。它把用户操作、结果、例外和源码依据连在一起，生成可离线阅读的网页、Markdown 和后续可复核的结构化记录。

## 安装或检查

在本仓库根目录执行。运行环境为 macOS 或 Linux、Python 3.9+ 与 Git。Make 是可选的命令入口。

```sh
make install
make check-link
```

安装位置为 `$CODEX_HOME/skills/repo-behavior-map`。未设置 `CODEX_HOME` 时使用 `~/.codex/skills/repo-behavior-map`。安装脚本创建一个指向 [skills/repo-behavior-map](skills/repo-behavior-map) 的目录符号链接。只维护仓库内这份源码，保存后两个路径读取相同的文件，无需同步或重新打包。修改技能描述后可在新会话中核对发现结果。

- 已有同内容的普通安装目录时，`make adopt` 先备份再接管。若存在不同文件、额外文件或未知链接，脚本拒绝覆盖。
- 移动仓库造成链接失效时，在新位置执行 `make repair-link`。有效的其他安装链接不会被替换。
- `make unlink` 只移除指向当前仓库的安装链接，保留 Git 工作树和已有报告。
- 没有 Make 时可用 `python3 -B tools/install.py`，加 `--check`、`--adopt`、`--repair` 或 `--unlink` 选择操作。

## 在目标项目中使用

进入准备分析的仓库，向 Codex 说明任务。只读某目录和重点分析某功能是两种不同的授权范围。

> $repo-behavior-map 分析整个项目。按用户任务还原需求和 UX 路径，重点看取消、失败、重试和只有测试能触发的状态。直接生成整套报告。

> $repo-behavior-map 只读 feature/orders 目录。按我提供的需求逐条核对，外部实现止于接口，单列不确定的部分。

> $repo-behavior-map 从上次底稿继续，先看哪些判断受代码或文档变化影响，保留编号和审核意见。

AI 负责理解语义、找反例和写入记录。脚本负责盘点、校验、回放和导出。默认不运行目标项目。静态线索与条件模型只代表已找到的证据，不能证明没有其它入口或真实设备一定会得到相同结果。

| 想查什么 | 在导出目录中打开 |
| --- | --- |
| 浏览整份报告，按编号看源码证据 | `report.html` |
| 按功能通读，再逐条追查 | `product.md`、`requirements.md` |
| 交互路径和条件阻断 | `ux.md`、`reachability.md` |
| 文档差异、实现漏项与复核步骤 | `audit.md`、`review.md` |
| 工程、模块、测试与覆盖范围 | `modules.md`、`coverage.md`、`tables/` |
| 给下一次 AI 分析或交接 | `review.json`、`review-bundle.zip` |

## 开发与版本

```sh
make test
make package
```

`make test` 使用临时目录执行测试。`make package` 从对应的本地 Git 标签重建安装包，文件输出到 `dist/`。`make release` 先测试再打包，不推送代码、不上传制品。详见 [开发与发布](docs/development.md)。

| 目录 | 内容 |
| --- | --- |
| [技能入口](skills/repo-behavior-map/SKILL.md) | 触发条件、工作流程、范围和交付约定 |
| [scripts](skills/repo-behavior-map/scripts) | 盘点、记录、条件模型、命令行及验证器 |
| [assets](skills/repo-behavior-map/assets) | 内嵌交互报告的界面资源 |
| [references](skills/repo-behavior-map/references) | 分析规则、记录格式与边界说明 |
| [tests](tests) | 业务分析、迁移、导出、安装和发布的回归测试 |
| [tools](tools) | 用户级安装链接和按标签打包工具 |

请把实际项目的私有底稿和报告放在本仓库外。交付物可能含原文、路径、批注和代码片段，分享前先审核。
