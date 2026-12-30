---
id: {{id}}
title:
type: feature        # feature | fix | refactor | contract | docs | kit
risk: low            # low | medium | high，怎么判见 docs/workflow.md
contracts: []        # 改了哪些契约（contracts/registry.json 的 id）
invariants: []       # 碰了哪些不变量（docs/system/ 里的 INV-xx）
red_cmd:             # fix 必填：能抓住这个缺陷的测试命令，门禁会撤掉修复重跑一遍
red_patch:           # 可选：撤掉修复会编译不过时，给一个只破坏行为的补丁路径
not_run:             # 必填：哪些检查没跑、为什么；都跑了写“无”
reviewer:            # medium/high 必填：谁或哪个模型，不能是写代码的那个会话
verdict:             # approve | changes
reviewed_key:        # ./dev review 给出的键；评审后再改代码会失效
approval:            # 动了受保护文件时必填：谁、何时同意
human_note:          # medium/high 必填，由人写：这次改动让系统的哪条事实变了
reworks:             # 交付后又改过就补：日期 归因（需求/契约/实现/验收/环境） 一句话
escaped:             # 用户或下游先于我们发现的问题，补上链接
cost_minutes:        # 人花的分钟数：提需求、评审、返工都算
---

## 要解决什么

## 验收

先写这里，再动手。每条都要能重复执行，并写明期望看到什么。

- [ ]

## 做法，以及放弃了什么

## 影响面

列出查过的调用方、消费者、数据和配置。没查的也写。

## 证据

