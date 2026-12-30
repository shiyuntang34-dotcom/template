---
id: 2026-12-30-selftest-independent
title: 自测不再依赖项目自己的内容
type: kit
risk: low
contracts: []        # 改了哪些契约（contracts/registry.json 的 id）
invariants: []       # 碰了哪些不变量（docs/system/ 里的 INV-xx）
red_cmd:             # fix 必填：能抓住这个缺陷的测试命令，门禁会撤掉修复重跑一遍
red_patch:           # 可选：撤掉修复会编译不过时，给一个只破坏行为的补丁路径
not_run: macOS、Windows；真实 Claude Code 会话里的钩子
reviewer:            # medium/high 必填：谁或哪个模型，不能是写代码的那个会话
verdict:             # approve | changes
reviewed_key:        # ./dev review 给出的键；评审后再改代码会失效
approval: Sherry 在 2026-12-30 要求产出这个仓库，属于初始搭建；没有单独审批这次改动
human_note:          # medium/high 必填，由人写：这次改动让系统的哪条事实变了
reworks:             # 交付后又改过就补：日期 归因（需求/契约/实现/验收/环境） 一句话
escaped:             # 用户或下游先于我们发现的问题，补上链接
cost_minutes:        # 人花的分钟数：提需求、评审、返工都算
---

## 要解决什么

照 README 用模版建了一个演练项目，填上 `commands` 之后 `./dev selftest` 就红了，CI 也会跟着红。
原因是自测把整个项目复制过去当素材，并假设 `kit.json` 还是模版的样子。用户第一天就会撞上。

## 验收

- [x] 在填了 `commands`、删了研究资料、加了代码的演练项目里，`./dev selftest` 是绿的
- [x] 换回旧的自测，同一个项目里是红的

## 做法，以及放弃了什么

自测只从仓库里拿门禁本身，其余内容写死在 `kit/tests/base.py`。检查 README 用法的两个用例只在模版仓库里跑。
放弃了“把自测移出 CI”：项目以后会改 `kit/`，那时需要它。

## 影响面

只动 `kit/tests/`，门禁行为没有变化。

## 证据

见 PR 或提交信息里的运行结果。
