---
id: L-0005
rule: 新检查必须放在会阻断的路径上，否则只是事后通知
status: judgement
severity: normal
applies_to: [kit/**, .github/**, .githooks/**, kit.json]
seen: [2026-11-18, 2026-12-11, 2026-12-21, 2026-12-27]
guard:
guard_since:
recurred: []
review_by: 2027-03-31
evidence: https://github.com/yetone/magpie/commit/3583670e76fcca5de01fcb2aa06bf302bda48c99
origin: magpie
---

## 发生了什么

一条关于端到端测试导航超时的检查写好了，也进了 CI，还补了一份能在本地快速跑的副本。之后六周里至少又红了六次，因为推送不等它。

## 你该做什么

加检查时写下它在哪一步运行、红了会挡住什么。答案是“什么都不挡”就继续改。
