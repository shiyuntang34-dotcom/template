# 决定

记录当时为什么这么定，尤其是放弃了什么。写给半年后想推翻它的人。

文件名 `NNNN-短名.md`，front matter：

- `status`：`active` 或 `superseded`。
- `date`、`decided_by`：谁定的。Agent 可以起草，不能自己当决定人。
- `applies_to`：可选，glob。改到这些文件时 `./dev context` 会让人先读它。
- `overrides`：可选。它让哪条规则（`S-xx`）暂时失效。
- `expires`：有 `overrides` 时必填。到期后门禁变红，逼你续期、改规则或撤销。

为什么例外必须过期：Magpie 的规则写着“绿了才发布”，后来提交信息里长期引用另一条口头指令“修好一个就立刻打标签，不等测试”。两条规则并存，文档里的那条就失效了，而且没有任何东西会提醒。证据见[案例 C6](https://github.com/shiyuntang34-dotcom/template/blob/main/research/magpie/cases.md)。
