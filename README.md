# AI-Native 项目模版

给“人和 Agent 一起长期维护”的项目用的起点。它不提供业务代码，提供三样东西：一道对任何工具都生效的门禁，一套让重复错误变成检查的办法，几处人必须出现的位置。

做法来自对 [yetone/magpie](https://github.com/yetone/magpie) 三个月、15,208 个提交的逆向。搬过来的是被证据支持的部分，它没守住的地方换了做法。

- 想知道为什么这样设计：[研究报告](research/magpie/README.md)、[九个跨时间案例](research/magpie/cases.md)、[源码导读](research/magpie/source-guide.md)
- 想直接用：继续往下看
- 要交给另一位工程 Agent：让它从 [AGENTS.md](AGENTS.md) 开始

## 三个核心想法

1. **规则要会变红。** 写在文档里的规则，Magpie 有 38 条，其中至少 17 条升级后又再犯。所以这里每条规则都要写明由什么守住，守不住的老实写“人工判断”。
2. **检查要在必经之路上。** 推送前拦一次，CI 再拦一次，发布前再核对一次。推送之后才跑的检查只是通知。
3. **人的理解也是产出。** 有人在用之后，中高风险改动要由人写一句“这次改变了系统的哪条事实”。写不出来就先别合并。

## 开一个新项目

需要 git 和 Python 3（3.9、3.11、3.12、3.13 上自测全过），门禁本身不装任何依赖。

1. 用这个仓库建一个新仓库（GitHub 上的 “Use this template”，要先在本仓库设置里勾选 Template repository）。
2. 用 Claude Code 打开新仓库，网页、桌面、终端都行，说一句：

   > 用 kickoff 开新项目：我想做一个……

它会一次问清边界，和你定技术栈，搭出第一条能跑的用户路径，让你看到门禁真的红过一次，然后开分支交给你看。[技术栈手册](.agents/skills/kickoff/stacks.md)里 Python、Node/TypeScript、Go 都真的走过一遍。Codex 等其他工具说同一句话，它们也读 `.agents/skills/`。

<details><summary>不用 Agent，自己动手</summary>

```
# 改名、启用推送门禁；删掉研究资料、实验和模版自己的改动记录（--keep-research 可以留下前两样）
# 工作区要干净；认出这是已有的项目就不跑。从阶段 1 开始，不用写改动记录
./dev init --name 我的项目

# 填 product/CHARTER.md 里的“待填”，尤其是“明确不做”
# 写第一条用户路径，把 kit.json 里 install 和 commands 那两行换成你的，例如
#    "install": "npm ci",
#    "commands": [{"name": "test", "run": "npm test", "timeout": 600}],
./dev setup && ./dev check

# 第一次推主分支是初始化，由人来做；之后都走 PR
git add -A && git commit -m "从模版初始化"
KIT_ALLOW_MAIN=1 git push -u origin main
```

</details>

然后在 GitHub 的仓库设置里做两件事，**没有它们，CI 只会提醒，不会拦**：

- 给 `main` 加分支保护：必须走 PR，必需检查选 `gate`，并勾选“合并前必须是最新”。
- 新建 `release` 环境并要求审批，发布前会停下来等你。

私有仓库在免费套餐下可能没有分支保护，这时真正拦人的只有本机的 pre-push。

## 每天怎么用

门禁拦多少，由 `kit.json` 的 `stage` 决定，从 0（随时能扔的原型）到 4（多服务）。新项目从 1 开始：只要有能重复跑的验收和写下来的边界。有了真实用户再升到 2，才开始要改动记录、红证明和 `human_note`。什么时候升，`./dev status` 会提示，每一级多什么见 [docs/scaling.md](docs/scaling.md)。

打开 Claude Code，直接说要什么。它会读 `AGENTS.md`，按 [流程](docs/workflow.md) 走。你需要亲自做的只有：确认高风险改动的验收，看 PR，写 `human_note`，合并，每周批准一次复盘的结果。

| 命令 | 作用 |
| --- | --- |
| `./dev setup` | 启用推送门禁，装依赖；每个克隆一次。Claude Code 会话开始时会自动启用门禁 |
| `./dev status` | 分支、有没有通过的检查记录、该升级的教训 |
| `./dev context <路径>` | 改这些文件或目录前该读什么，只列相关的 |
| `./dev change new <短名>` | 新建改动记录 |
| `./dev check` | 守卫加项目测试，结果绑定到当前这棵树 |
| `./dev redproof -- <命令>` | 撤掉修复，确认测试真的会红 |
| `./dev review` | 生成评审包，换一个模型评审 |
| `./dev lesson new / seen / due` | 经验账本 |
| `./dev metrics` | 返工、逃逸、理解的覆盖面 |

## 目录

```
AGENTS.md            所有 Agent 的入口，只放路由和底线
CLAUDE.md .claude/   Claude Code 专属：钩子、评审子代理、技能软链接
.agents/skills/      五个技能：开项目、改动、评审、复盘、分诊
dev  kit/  kit.json  门禁本身，纯标准库，带自测
.githooks/ .github/  推送前和 CI 的门禁，发布前的核对
product/CHARTER.md   做什么、不做什么，只由人改
docs/                流程、规则、系统文档、决定
contracts/           谁依赖谁，改了怎么验证
changes/             每次改动的验收、证据、返工
lessons/             重复的错误，按路径挑给需要的人
loops/               无人值守的循环，默认全关
experiments/         判断这套东西对你有没有用
research/magpie/     研究报告和可重算的数据
```

## 接下来读什么

- `kit.json` 每个字段、什么时候拦什么：[docs/kit.md](docs/kit.md)
- 从小项目长到多服务系统：[docs/scaling.md](docs/scaling.md)
- Codex、Antigravity 怎么配合，额度怎么分：[docs/tools.md](docs/tools.md)
- 半天就能做的对照实验：[experiments/001-plain-vs-loop.md](experiments/001-plain-vs-loop.md)

## 它拦不住什么

- 改动记录里的评审人和批准是文字，Agent 写得出来。要强制就用分支保护，让人在 GitHub 上批准。
- Claude Code 的钩子防手滑，不防蓄意绕过。它看不到用 `sed` 之类的命令改受保护文件，那要靠 CI 里的 `approval` 检查。
- 密钥守卫只认形状明确的几种，认不出自定义格式的密码。
- 全绿说明写下来的检查都过了，不说明产品好用。
- 这套模版本身还没有在真实项目里长期用过。门禁有自测，每个守卫都弄坏过一次；三种技术栈各走过一遍从初始化到一次修复；流程对你有没有用，要靠上面的实验来回答。

## 许可

仓库还没有选许可证。公开仓库没有许可证时，别人默认无权使用，需要的话由你加上。
