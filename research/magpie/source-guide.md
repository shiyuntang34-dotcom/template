# 源码导读

给想自己核对，或者想接着研究的人。所有链接固定在提交 [`74cf6e779`](https://github.com/yetone/magpie/commit/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6)（2026-12-30 23:13，北京时间），之后仓库的变化不影响这里的行号。

## 先读这几处，一小时够了

| 顺序 | 位置 | 看什么 |
| --- | --- | --- |
| 1 | [`AGENTS.md`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/AGENTS.md) | 145 行。前三分之一是路由，其余大半在讲“哪段代码其实已经不生效”。它诞生的原因就是别的 Agent 改了不生效的代码 |
| 2 | [`LESSONS.md L1-L45`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/LESSONS.md#L1-L45) | 项目对自己工作方式的描述，以及最初几天的复盘 |
| 3 | [`LESSONS.md L566-L600`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/LESSONS.md#L566-L600) | 一条教训的完整样子：规则、逐次证据、什么时候把检查挪了位置 |
| 4 | [`docs/code-standards.md L53-L166`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/docs/code-standards.md#L53-L166) | 六条验收标准。重点看第 1 条（失败要真的失败）和第 5 条（真的用一遍） |
| 5 | [`docs/code-standards.md L166-L200`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/docs/code-standards.md#L166-L200) | 合并和发布的条件。对照 [案例 C6](cases.md#c6-绿了才发布文档里的规则输给了一句口头指令) 看执行情况 |
| 6 | [`docs/contributors.md L1-L90`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/docs/contributors.md#L1-L90) | 外部贡献怎么收，先查危害再看功能，Agent 只提议、人决定 |
| 7 | [`.github/workflows/test.yml L1-L40`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/.github/workflows/test.yml#L1-L40) | CI 的取消规则，和它自己承认的缺口 |

`docs/subsystems/` 有 5.4 MB，不要通读。看 [`docs/subsystems/README.md`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/docs/subsystems/README.md) 里规定的格式，再挑一个小的看。

## 关键提交

| 日期 | 提交 | 意义 |
| --- | --- | --- |
| 09-22 | [`0a234ce41`](https://github.com/yetone/magpie/commit/0a234ce41d2a0b2efc96dafb79d2dccded47f8af) | 第一个提交，当时叫 dial |
| 09-25 | [`fb258266e`](https://github.com/yetone/magpie/commit/fb258266ee28e91e9247180e56ca477104388e30) | 有了 CI |
| 10-02 | [`fa9daa694`](https://github.com/yetone/magpie/commit/fa9daa694590f7646d87c6503460a385dafae807) | `AGENTS.md` 和 `CLAUDE.md` 出现 |
| 10-05 | [`390db187c`](https://github.com/yetone/magpie/commit/390db187c155c2f3fcf72dfb299cf9c0ca27ed9e) | 子系统文档，来自人类贡献者 Junjie Zhou 的 PR #889 |
| 10-06 01:37 | [`926bcaa37`](https://github.com/yetone/magpie/commit/926bcaa37964bb3f3bfdfe99979fd29e7e6a4c23) | 代码规范，来自同一位贡献者在 Discord 提的六条 |
| 10-06 02:17 | [`a5df344e4`](https://github.com/yetone/magpie/commit/a5df344e433536adab6afc4a91b43be070f21ec4) | 验收标准 |
| 10-06 03:10 | [`303819c58`](https://github.com/yetone/magpie/commit/303819c583c68b80c41f41530fc5c9c78f4429b1) | 经验账本和“每晚复盘” |
| 10-06 03:50 | [`9ae796d5b`](https://github.com/yetone/magpie/commit/9ae796d5b531490629249b3b94ee04e9a9332598) | 外部贡献规则 |
| 10-06 03:56 | [`690d4c921`](https://github.com/yetone/magpie/commit/690d4c921a3e135df91db48dac93bd6ce8116b02) | 主分支 CI 不再互相取消（只做到了一半） |
| 10-07 | [`8731dd9f3`](https://github.com/yetone/magpie/commit/8731dd9f386f8ab4e0c02c41e804df00bcf25ec9) | 第一批满三天的教训升级 |
| 10-14 | [`c48c49488`](https://github.com/yetone/magpie/commit/c48c49488dc7209cd55a8d79f0d8f5e6ffe3144f) | 大批升级，同时复盘的水位线停在这里 |
| 11-16 | [`3173c4f41`](https://github.com/yetone/magpie/commit/3173c4f41e29871bfdfbb887b98ea930bf83eb5b) | 第一次把检查挪到“本来就会跑的地方” |
| 11-30 | [`60a02bbae`](https://github.com/yetone/magpie/commit/60a02bbae879a634eb2e054f3ea9f36c22243a4c) | 账本从 115 KB 压到 84 KB，理由是它会进每个 Agent 的上下文 |
| 12-24 | [`fcaa74db1`](https://github.com/yetone/magpie/commit/fcaa74db17fd63aba5479e7fbd7975f1adb5aaee) | 断网检查，做检查的范本 |
| 12-30 | [`fe47af5ce`](https://github.com/yetone/magpie/commit/fe47af5ce1f2f94c3c304fea131c9490cc1be8f3) | 一次复盘 12-14 到 12-30，自己写出了取消率和漏发的版本 |

## 自己重算

```
git clone https://github.com/yetone/magpie /tmp/magpie
python3 -I research/magpie/data/analyze.py /tmp/magpie
```

只读 git 历史，不运行 Magpie 的任何代码，约半分钟。输出：

| 文件 | 内容 |
| --- | --- |
| [`data/daily.csv`](data/daily.csv) | 每天的提交数、标签数，以及提交信息的几项口径 |
| [`data/weekly.csv`](data/weekly.csv) | 同上，按周 |
| [`data/growth.csv`](data/growth.csv) | 账本、规范、子系统文档、代码和测试的体积 |
| [`data/owner_order_commits.csv`](data/owner_order_commits.csv) | 引用“不等测试”指令的提交，附原文片段 |
| [`data/promoted_rules.csv`](data/promoted_rules.csv) | 38 条已升级规则，以及升级后有没有再犯。人工整理，不由脚本生成 |

有用的命令：

```
git log --format='%h %ci %s' -- LESSONS.md docs/code-standards.md .github/workflows/test.yml
git log -L20,21:internal/gui/core_budget_test.go --format='%h %ci %s'
git show dfaca4f2c:LESSONS.md        # 压缩之前的完整账本
```

## 仓库之外的来源

| 来源 | 用了什么 | 可信度 |
| --- | --- | --- |
| [作者的帖子](https://x.com/yetone/status/2109855710444237018) | “并行执行三个 loop，每晚抽一点时间铲铲屎（主要是 UI/UX 的问题）” | 只从搜索引擎的标题里读到原话；页面本身抓不到，提示词是图片 |
| [作者的帖子](https://x.com/yetone/status/2109856834010132602) | 你给的第二条线索 | 没能读到内容，报告没有依赖它 |
| [《lonely loop》整理稿](https://www.jxxy.net/ai/articles/lonely-loop-acceptance-criteria/)，banzong，10-13 | 三个 loop 的分工；修复类提交占比从 33.2% 降到 8.9% | 二手。原文自己注明是关键词近似值。能用 git 核对的部分已核对，下降不能当作效果，见报告 |
| [WquGuru 的整理稿](https://www.jxxy.net/ai/articles/magpie-ai-self-maintain/)，10-15 | 发布数骤降、三天升级规则 | 二手，与 git 一致 |
| 宝玉在新浪的转述（编号 5353755600224639） | 三个 loop 的分工 | 二手，与第一篇一致，可能同源 |
