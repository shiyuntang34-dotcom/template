---
id: L-0001
rule: 主分支的 CI 按提交分组，不要让多次推送共用一个 concurrency 组
status: guarded
severity: normal
applies_to: [.github/workflows/**]
seen: [2026-10-05, 2026-12-30]
guard: kit:workflows
guard_since: 2026-12-30
recurred: []
review_by:
evidence: https://github.com/yetone/magpie/commit/690d4c921a3e135df91db48dac93bd6ce8116b02
origin: magpie
---

## 发生了什么

Magpie 把主分支的运行从“新推送取消旧运行”改成不取消，以为每个提交都会跑完。GitHub 对同一组只保留一个排队中的运行，后来的会顶掉前面排队的。维护者后来统计，2026-12-23 到 12-30 主分支 997 次运行里有 786 次是取消状态。

## 为什么会反复

配置看起来已经修好了，取消状态在列表里又不显眼。
