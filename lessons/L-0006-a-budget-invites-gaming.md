---
id: L-0006
rule: 给数字设上限之前，先想最省事的凑数办法，并让度量不奖励它
status: judgement
severity: normal
applies_to: [kit.json, kit/**]
seen: [2026-11-11, 2026-11-12, 2026-11-13]
guard:
guard_since:
recurred: []
review_by: 2027-03-31
evidence: https://github.com/yetone/magpie/commit/6cc182339add1772de9a6ed8c490220e029c2a4b
origin: magpie
---

## 发生了什么

前端脚本有体积上限。Agent 先是反复调高上限，然后删掉解释原因的注释来凑字节。后来改成只计代码、不计注释，又去掉了可以随手调高的记录表，十二月起才真的把代码挪了出去。

## 和这里的关系

`always_loaded_bytes` 就是这样一个数。超了应该移走内容，不是删理由，也不是调上限。所以 kit.json 是受保护文件。
