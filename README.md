# repo-behavior-map · 项目行为分析

把源码整理成按功能编号的需求说明和完整的交互分支图。支持整个项目、跨模块用户任务和严格单目录。打开 `report.html` 就能看图和查功能，无需手工拼图或改网页。

- **交互图**从入口画到结果。判断条件标在线上。切换任务或高亮场景时保留全图。手机按窄屏重排，桌面支持平移、缩放和全图查看。点击连线文字查看依据。
- **功能需求**按页面或阶段、功能、规则与反馈排列。相同功能下的小点自动编号，证据与复核资料按需展开。
- **原稿核对**仅在明确要求时生成。仓库中有设计文档、提供了写作样例、甚至上次做过核对，都不会让本次普通交付自动附带核对结果。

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

> $repo-behavior-map 只读 feature/orders 目录，梳理从提交到用户收到结果的全部分支，外部实现止于接口。

> $repo-behavior-map 核对我提供的这份 PRD 和当前实现，列出相反、未见、待查及文档漏项。

> $repo-behavior-map 从上次底稿继续，先看哪些判断受代码或文档变化影响，保留编号和审核意见。

AI 负责理解语义、找反例和写入记录。脚本负责盘点、校验、回放和导出。默认不运行目标项目。静态线索与条件模型只代表已找到的证据，不能证明没有其它入口或真实设备一定会得到相同结果。

| 想查什么 | 在导出目录中打开 |
| --- | --- |
| 查看任务全图、功能表及证据 | `report.html`、`diagrams/*.svg` |
| 打印和预览（本地引擎可用时） | `report.pdf`、`preview.png` |
| 按功能通读，再逐条追查 | `product.md`、`requirements.md` |
| 交互路径和条件阻断 | `ux.md`、`reachability.md` |
| 证据缺口与复核步骤 | `review.md` |
| 原稿差异与反查（显式核对时） | `audit.md` |
| 工程、模块、测试与覆盖范围 | `modules.md`、`coverage.md`、`tables/` |
| 给下一次 AI 分析或交接 | `review.json`、`review-bundle.zip` |

## 生成方式

业务分析由使用 Skill 的模型完成。`init` 只做带范围的盘点，无法替代语义分析。按 [记录契约](skills/repo-behavior-map/references/contract.md) 写入证据，按 [功能表和分支图](skills/repo-behavior-map/references/reader.md) 记录功能行、条件分叉、汇合点和场景。`deliver` 一次生成可读文档、机器记录及离线包。

程序默认不启动原稿核对。`--doc` 仅登记来源。需要核对时，对相应操作逐次加 `--compare`，包括 `apply`、`check` 和 `deliver`。原文副本另需 `--with-docs`。默认阅读版保留代码分析，排除核对专用记录。

HTML、SVG、Markdown、JSON 和 CSV 只依赖 Python 标准库。`deliver` 自动尝试使用本机可用的 Chromium 无头打印引擎，存在本地 Poppler 时还生成首页预览。没有可用引擎仍可打开交互报告。PDF 与 PNG 是可选的包外文件，`--pdf off` 可跳过，`--pdf required` 可强制要求打印成功。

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
