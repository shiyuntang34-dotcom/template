---
id: L-0002
rule: 不要在能拿到密钥的任务里检出或运行外部 PR 的代码
status: guarded
severity: critical
applies_to: [.github/workflows/**]
seen: [2026-12-30]
guard: kit:workflows
guard_since: 2026-12-30
recurred: []
review_by:
evidence: https://github.com/yetone/magpie/commit/04b955eecbd77f1551a6da3dd0a5b35407a36687
origin: magpie
---

## 发生了什么

为了给每个 PR 自动生成界面截图，工作流用 `pull_request_target` 检出 PR 的代码，同一个任务里有模型服务的密钥。最初有人工批准，后来嫌麻烦去掉了。三个月后整个功能被删除，维护者统计有 105 个 fork 跑过 1,161 次。

## 为什么会反复

每一步单独看都合理：要截图，要密钥，批准太烦。合在一起就是任何人都能取走密钥。
