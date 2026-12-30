---
id: {{id}}
rule:                # 一句祈使句，读了就知道下次怎么做
status: observed     # observed | guarded | judgement | retired
severity: normal     # normal | critical（丢数据、泄密、不可逆：一次就升级）
applies_to: []       # glob，./dev context 靠它决定要不要给你看
seen: [{{date}}]     # 不同日期才算数，同一天踩三次只算一次
guard:               # kit:<守卫> | path:<测试文件> | cmd:<kit.json 里的命令名>
guard_since:         # 守卫生效或加强的日期，之后再犯会重新变成“该升级”
recurred: []
review_by:           # judgement 必填：到期重新判断还成不成立
evidence:            # 第一次的提交、PR 或日志
origin: local
---

## 发生了什么

## 为什么会反复

## 证据

