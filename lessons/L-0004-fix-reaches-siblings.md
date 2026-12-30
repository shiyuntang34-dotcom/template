---
id: L-0004
rule: 修一处之前，先列出同样写法的所有地方，并在记录里写明每处的结论
status: judgement
severity: normal
applies_to: [src/**, app/**, lib/**, cmd/**, internal/**, pkg/**, services/**, web/**]
seen: [2026-10-05, 2026-10-06, 2026-10-07, 2026-12-09, 2026-12-30]
guard:
guard_since:
recurred: []
review_by: 2027-03-31
evidence: https://github.com/yetone/magpie/commit/f298496df9e776d3d625b663a5c49b26191b0ebc
origin: magpie
---

## 发生了什么

同一个 issue 发布了四次修复才真正修好，每次都只改了被报告的那条路径。写成规则之后仍然再犯，最近一次连修这条教训的提交自己也漏了一处。

## 为什么写不成检查

“同样的写法”没有通用的机器定义。能做的是遇到具体的一类时，为那一类写检查。
