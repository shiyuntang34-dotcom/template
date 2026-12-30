---
id: L-0003
rule: 在测试入口统一断网，不要靠每个测试自己记得打桩
status: judgement
severity: normal
applies_to: ["**/tests/**", "**/*_test.*", "**/test_*.*", "**/*.test.*"]
seen: [2026-10-09, 2026-10-11, 2026-10-13, 2026-12-07]
guard:
guard_since:
recurred: []
review_by: 2027-03-31
evidence: https://github.com/yetone/magpie/commit/fcaa74db17fd63aba5479e7fbd7975f1adb5aaee
origin: magpie
---

## 发生了什么

测试偶尔访问真实服务，离线或限流时变红。第四天就写进了规则，但又过了 71 天才有一个覆盖所有包的检查，那时还有 67 个包没有断网入口。

## 你该做什么

选定语言后第一周就加上：Python 用 pytest-socket 或在 conftest 里替换 socket；Go 在 TestMain 里换掉默认 Transport，再写一个检查每个包都有 TestMain 的测试；Node 用 undici 的 MockAgent 并 disableNetConnect。然后把这条改成 guarded。
