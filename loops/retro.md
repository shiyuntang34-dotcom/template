---
status: off
trigger: 每周一次，且上次之后至少合并了五个改动
budget: 每轮一个 PR，升级不超过三条教训，60 分钟
stop: 上一轮的 PR 还没合并；连续两轮没有任何检查发生变化
may: [读仓库和 CI 结果, 改 lessons/, 起草检查和用例, 开 PR]
must_not: [推主分支, 自己批准规则变更, 改 product/CHARTER.md]
---

# 复盘

按 retro 技能执行。PR 的 `approval` 留空，由人填。
