# rules.json

UTF-8 单个 JSON 对象。字段均需提供，列表可以为空。下面是虚构示意，路径和行号需替换为本次 inventory.json 的真实条目。保持 scope 与清单完全相同，整仓为 "."。证据路径相对仓库根，不相对子目录，行号从 1 开始、两端包含。

```json
{
  "title": "草稿发布 · 可见行为",
  "revision": "本地快照，提交未核实",
  "scope": "features/drafts",
  "rules": [
    {
      "id": "DRAFT-001",
      "feature": "内容编辑 / 发布草稿",
      "event": "点击发布",
      "when": "尚未填写标题",
      "action": "提前返回",
      "outcome": "本次不提交发布请求",
      "status": "源码确认",
      "evidence": [{"path":"features/drafts/Policy.kt","start":12,"end":17}],
      "related": [],
      "open": ["补齐标题后是否需要再次点击发布"]
    }
  ],
  "gaps": ["范围外的 SDK 回调未分析"]
}
```

每条只陈述一个可验证的分支，关联项 related 只写本次存在的其他 ID。源码确认、运行确认、待核实三选一。已确认条目须附直接依据。仅有测试代码不算运行确认。运行记录无法提供对应证据时保留源码等级。证据冲突时把分歧写入 open。只写逻辑和必要坐标，不复制长代码、凭据和个人数据。gaps 列项目级缺口和未处理范围；没有能确认的行为时可用空 rules，并列出原因和后续任务。

公开项目可选填根字段 `public_github`，值为已核实的 GitHub 公开仓库路径，例如 `owner/example`。搭配真实快照的 40 位提交号 revision，可在 HTML 和 Markdown 中生成固定到代码行的链接。私有、本地或有未提交改动的仓库省略该字段。
