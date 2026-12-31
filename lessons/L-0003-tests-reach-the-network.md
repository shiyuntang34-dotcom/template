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

搭骨架那天就加上，Python、Node、Go 的现成写法在 `.agents/skills/kickoff/stacks.md`。注意清掉代理变量，否则请求会从本机代理漏出去。写一条测试证明真的断了，然后把这条改成 `guarded`，`guard` 指向那条测试。
