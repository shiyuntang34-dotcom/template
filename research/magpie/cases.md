# 跨时间案例

每个案例都按同一个问题去查：错误出现之后，规则写了没有，规则变成检查没有，之后还犯不犯。时间都是北京时间，提交链接固定到具体 SHA。

证据等级见[报告开头](README.md#证据等级)。没有特别说明的，时间线是 A 级（直接来自 git），次数和 CI 统计是 B 级（维护者自己写在仓库里的）。

| 编号 | 案例 | 从第一次出现到有检查 | 有检查之后 |
| --- | --- | --- | --- |
| C1 | 文档索引过期 | 4 天 | 同一问题没再找到；漏掉的 sitemap 又犯两次后也纳入 |
| C2 | 新接口没登记到 CLI 清单 | 检查早就有，第 6 次红之后才挪到对的位置 | 还红过两次，之后没有 |
| C3 | 测试访问真实网络 | 升级成文字后又过了 71 天 | 只观察到 7 天，不能下结论 |
| C4 | 前端体积上限 | 先被钻空子，再改度量 | 一个月后才真的降下来 |
| C5 | 页面测试的导航超时 | 12 天 | 至少又红了 6 次 |
| C6 | 绿了才发布 | 一直没有检查 | 短暂遵守，后来被口头指令覆盖 |
| C7 | 外部 PR 能读到密钥 | 三个月 | 整个功能删除 |
| C8 | 同一个 issue 修了四次 | 写不成检查 | 仍在复发 |
| C9 | 根因判断错误 | 41 分钟后自己推翻 | 留下了有用的规则 |

C1 到 C4 是闭环起了作用的例子，C5 到 C8 是反例，C9 两边都沾。

## C1 文档索引过期：最完整的一次闭环

**发生了什么**。官网文档改了以后要重新生成 `llms-full.txt` 和搜索索引。改 Go 代码的人顺手改了文档，只跑 Go 测试，索引就留在旧版本。

| 时间 | 事件 | 提交 |
| --- | --- | --- |
| 11-13 到 11-17 | 五天里主分支红了五次，每次都是推送之后 CI 的 Node 测试才发现 | [`459d668b3`](https://github.com/yetone/magpie/commit/459d668b352c204b6ad8f92f9dcf49a0c9cafd36) [`256910f17`](https://github.com/yetone/magpie/commit/256910f1746212fae17cbd97a03fca65e5d1f994) [`9dcec6751`](https://github.com/yetone/magpie/commit/9dcec6751323674bc1ad9f52b13ec8fc081b4de6) [`dbbb2f26b`](https://github.com/yetone/magpie/commit/dbbb2f26b17cff5997748271f963c65c9560d90a) [`00b2c11a6`](https://github.com/yetone/magpie/commit/00b2c11a6b481bc1c2a909dfa9f5396f618fdd28) |
| 11-17 | 检查放进 `testenv`，64 个包的测试跑完都会顺带核对一次，只跑一个用例也会触发 | [`31dcfcc33`](https://github.com/yetone/magpie/commit/31dcfcc3369544f0a9f7acdb3ec02cd7cbf3c771) |
| 12-25 | 一天里两次漏提交 sitemap，同一个办法扩大到它 | [`a2aa62e5a`](https://github.com/yetone/magpie/commit/a2aa62e5abde3e44fa53a15470bf6a0c38915f47) |

**为什么有效**。它没有要求大家“记得跑 Node 测试”，而是把核对放进了改文档的人本来就会跑的东西里。提交里写了弄坏办法：往一个文档页加一段话而不重新生成，一个不相关的 Go 用例也会因此失败。

**代价**。多了一份 `sha256sum` 清单要维护，64 个包的测试都依赖它。

**边界**。检查只管它知道的文件，sitemap 是同一条命令生成的，却等到出事才加进来。11-17 之后没有在提交信息里再找到索引过期的记录，不等于没发生过。

## C2 新接口没登记：检查有，位置不对

**发生了什么**。每个新接口都要在 CLI 的清单里登记，`internal/cli` 有测试守着。但新接口通常是改界面时加的，改界面的人跑 `internal/gui`。

| 时间 | 事件 | 提交 |
| --- | --- | --- |
| 11-11 | 同一天两次撞上同一个检查 | [`LESSONS.md L571-L577`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/LESSONS.md#L571-L577) |
| 11-15 | 规则已经写进账本，又犯 | [`LESSONS.md L578-L585`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/LESSONS.md#L578-L585) |
| 11-16 | 一周六次之后，在 `internal/gui` 里放了一份读同一个清单的副本 | [`3173c4f41`](https://github.com/yetone/magpie/commit/3173c4f41e29871bfdfbb887b98ea930bf83eb5b) |
| 11-17 | 同样的形状用到“新增 Agent”上，那个检查此前也红过四次 | [`90d7ea933`](https://github.com/yetone/magpie/commit/90d7ea933188ce4e22a10f72316bbecb58a1d9f4) |
| 11-25 | 一天内又红两次 | [`32c91275d`](https://github.com/yetone/magpie/commit/32c91275d0ed10469f9a24048c09ef8cc4f85a34) [`b758fdfc8`](https://github.com/yetone/magpie/commit/b758fdfc87351d152e03daa452ab4fba1bc8cb62) |

**学到的话**。账本里那句 “When a rule keeps being missed, put its check where the work already runs” 是整个仓库里最值得带走的一句。规则反复没人遵守时，改的应该是检查的位置，不是措辞。

**没解释清楚的**。11-25 两次为什么副本没拦住，提交里没说。可能是推送前没跑 `internal/gui`。

## C3 测试访问真实网络：规则很快，检查很慢

| 时间 | 事件 | 提交 |
| --- | --- | --- |
| 10-06 | 断网工具写好，但只有部分包使用 | [`a8d798e2c`](https://github.com/yetone/magpie/commit/a8d798e2cb8e42dee83c79a57eb4fe3fb4d69916) |
| 10-09、10-13 | 测试打开了 ChatGPT 真实登录页；测试的结果取决于 npm 那一分钟的最新版；每次启动等 30 秒真实服务 | [`9755201b4`](https://github.com/yetone/magpie/commit/9755201b447ff81169c275526b4704522a9bb336) [`f230fa23b`](https://github.com/yetone/magpie/commit/f230fa23b082e5af39cfe828ad1136d06adb1d37) [`bde11c778`](https://github.com/yetone/magpie/commit/bde11c7780102a2aba4773f1d4439d7d461d8f9f) |
| 10-14 | 第三天出现，升级进 `code-standards.md` | [`c48c49488`](https://github.com/yetone/magpie/commit/c48c49488dc7209cd55a8d79f0d8f5e6ffe3144f) |
| 12-07 | 又一次：测试去取一个图标，还写进了已经结束的测试目录 | [`af23105b8`](https://github.com/yetone/magpie/commit/af23105b8de3b0e63b837df5f1cf1d5f34ed708a) |
| 12-24 | 检查每个包都接入断网入口。当时还有 67 个包没有入口 | [`fcaa74db1`](https://github.com/yetone/magpie/commit/fcaa74db17fd63aba5479e7fbd7975f1adb5aaee) |

**说明什么**。“三天就升级”在这里升级成了一段文字。从文字到检查又过了 71 天，而工具在第一天就有。文字规则给人一种已经解决的感觉。

**好的部分**。最后那个提交是做检查的范本：把检查弄坏六种方式，逐一确认会红；写明它看不出什么（只在某个分支里调用断网也算通过）；采用了社区贡献者 skygunner 分支里的写法，并说明“读过，没有运行”。

## C4 前端体积上限：先学会作弊，再学会守规矩

界面核心脚本有字节上限，超了测试就红。

| 时间 | 事件 | 提交 |
| --- | --- | --- |
| 10 月 | `coreScriptBudget` 调高 51 次，调低 14 次 | 从 `git log -L` 数出来 |
| 11-10 | 一天五次靠删注释凑出字节，被删的注释解释了代码为什么这样写 | [`6cc182339`](https://github.com/yetone/magpie/commit/6cc182339add1772de9a6ed8c490220e029c2a4b) 的正文 |
| 11-11 | 改度量：只数代码，不数注释 | [`6cc182339`](https://github.com/yetone/magpie/commit/6cc182339add1772de9a6ed8c490220e029c2a4b) |
| 11-12 | 一个下午调高四次，凑满第三天，升级成规范“达到上限，不许调高”。随后两天还有几次 | [`LESSONS.md`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/LESSONS.md) 的 “A size budget is met, not raised” |
| 11 月 | 全月调高 98 次，调低 8 次 | 同上 |
| 11-30 | 删掉随每次调高附一句理由的 46 KB 记录，要求理由写进提交正文 | [`1125b77ef`](https://github.com/yetone/magpie/commit/1125b77ef7ef6b6ca285c16abd368bfd0d3e4b47) |
| 12 月 | 调高 9 次，调低 72 次，代码真正移到按需加载的文件 | 同上 |

**说明什么**。一个数字上限配一个可以随手改的常量，得到的是一份越来越长的借口清单。真正有用的是两步：先让作弊没有收益（注释不计），再让正路存在（有地方可以移）。

**不能说的**。12 月下降是因为规则，还是因为页面已经大到不得不拆，从记录里分不出来。

## C5 导航超时：检查有、副本有，照样红

**发生了什么**。新的页面测试复制了 `setDefaultTimeout(5000)`，没有给导航单独留一分钟，机器一忙就误报。

| 时间 | 事件 | 提交 |
| --- | --- | --- |
| 11-06 | 检查文件在主分支上变红，没人处理。社区贡献者 11-08 修了九个文件，没有被采用 | [`549813abb`](https://github.com/yetone/magpie/commit/549813abb5d1dc279ff60c86f62a070623bd1822) 的正文 |
| 11-18 | 有问题的文件从 4 个涨到 24 个，一次修完，并把检查放进 CI | [`549813abb`](https://github.com/yetone/magpie/commit/549813abb5d1dc279ff60c86f62a070623bd1822) |
| 12-02、12-09 | 又犯，升级进规范 | [`docs/code-standards.md`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/docs/code-standards.md) |
| 12-11 | 又犯，加了一份 Go 写的副本 | [`618218c83`](https://github.com/yetone/magpie/commit/618218c8315227dfc41dc2878baa42bff74e8a65) [`8161e2e36`](https://github.com/yetone/magpie/commit/8161e2e36f554f5f64689958e97695fbb06fc87d) |
| 12-14、12-21、12-25、12-27 | 还是犯，每次都是推送之后再补一个小提交 | [`c670e1db1`](https://github.com/yetone/magpie/commit/c670e1db198a9a29e33104ee27ffa0ce945587bb) [`2d614576b`](https://github.com/yetone/magpie/commit/2d614576b27ab71c31cdc955f1f5c5e8832d752d) [`77200f7f2`](https://github.com/yetone/magpie/commit/77200f7f2f17dc10631a8ce0843168a55e1e008d) [`3583670e7`](https://github.com/yetone/magpie/commit/3583670e76fcca5de01fcb2aa06bf302bda48c99) |

**为什么没用**。CI 在推送之后才跑，红了也不挡任何人。副本所在的 `internal/gui` 整包跑一次要两分多钟，推送前没跑也照样能推（后四次具体为什么没跑，提交里没写，这是推断）。检查一直是对的，但不在必经之路上。

**代价**。每次几行就能修好。真正的代价是主分支经常是红的，别的红会被它盖住。

对照 C1：同样是“放进本来就会跑的东西里”，C1 在每个包跑完时都触发，C5 只在跑整个大包时触发。

## C6 绿了才发布：文档里的规则输给了一句口头指令

这是最重要的反例，因为它发生在这套机制自己最强调的地方。

| 时间 | 事件 | 证据 |
| --- | --- | --- |
| 10-05 | 一天 170 个标签。Linux 上的 `TestCursorLocal` 从 v0.1.877 起就是红的，一直发到 v0.1.892 | [`b7fef3877`](https://github.com/yetone/magpie/commit/b7fef3877f1932a73b9d08fdbda550be0273f064) |
| 10-06 | 写规则：被标签的提交，或包含它的后续提交，CI 必须跑完且是绿的，被取消不算 | [`303819c58`](https://github.com/yetone/magpie/commit/303819c583c68b80c41f41530fc5c9c78f4429b1) [`docs/code-standards.md L182`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/docs/code-standards.md#L182) |
| 10-06 | CI 配置改成主分支不取消正在跑的。排队中的仍会被顶掉，提交里自己写明了 | [`690d4c921`](https://github.com/yetone/magpie/commit/690d4c921a3e135df91db48dac93bd6ce8116b02) |
| 10-07 到 10-23 | 每天标签数降到 4 到 26 个。账本记录 10-08 到 10-10 每个标签都等了绿色 | [`data/daily.csv`](data/daily.csv)、[`LESSONS.md L25-L31`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/LESSONS.md#L25-L31) |
| 10-22 | 提交里第一次出现“项目主人说不要为了等测试而压住提交” | [`e31e3699a`](https://github.com/yetone/magpie/commit/e31e3699a81520cf6a4d66d8e05242cf67edce86) |
| 10-24 起 | 到 11-14 每天 67 到 209 个标签，之后多数日子仍在 50 个以上。到年底至少 82 个提交引用这条指令 | [`data/owner_order_commits.csv`](data/owner_order_commits.csv) |
| 12-13 | 一个引用该指令的提交改了共享函数，打了标签之后 CI 有五个任务变红，52 分钟后回退，中间已经打了七个版本标签 | [`46e8212f9`](https://github.com/yetone/magpie/commit/46e8212f926d40a8b28a029d50ba020ede81d5ca) [`6a9b0c266`](https://github.com/yetone/magpie/commit/6a9b0c266c5fa0681326000abc38f2df4c0219a0) |
| 12-23 | 安卓构建失败，从 v0.1.7221 起连续几个版本没有任何平台发布出去。CI 本来会报，但前面的运行都被取消了 | [`27515d9fa`](https://github.com/yetone/magpie/commit/27515d9fa66f9bb7920e319928aeb701d24dbbdd) |
| 12-23 到 12-30 | 主分支 997 次测试运行，786 次被取消，115 次绿，96 次红 | [`LESSONS.md L2519-L2523`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/LESSONS.md#L2519-L2523) |

**两件事叠在一起**：

1. 发布流水线从来不检查测试是否通过，规则只存在于文档里。
2. 项目主人的指令和文档相反，而且没有写进 `AGENTS.md`、`LESSONS.md` 或 `code-standards.md`。到最后一天，文档里仍然写着“必须等绿”。读文档的 Agent 和收到指令的 Agent 按两套规则工作。

**公平地说**。项目主人可能是对的。用户在等修复，一次全量测试要排几个小时的队，快速发布再快速回退可能更划算。问题不在选择，在于选择没有写下来，也没有设期限和适用范围，所以没有人在复盘时检查它的代价。

模版里对应的做法：发布流水线自己核对 CI 结果；覆盖规则的决定必须写成带 `expires` 的记录，到期门禁变红。

## C7 外部 PR 能读到密钥：三步都合理，合起来出事

| 时间 | 事件 | 提交 |
| --- | --- | --- |
| 09-30 14:22 | 给改界面的 PR 自动截图录屏，任务里有 DeepSeek 密钥，靠人工批准把关 | [`7396b1199`](https://github.com/yetone/magpie/commit/7396b11998a822315528a55e0327af1d34928e2d) |
| 09-30 15:07 | “去掉批准吧” | [`190248d20`](https://github.com/yetone/magpie/commit/190248d20484a6a55891f0724fb7610104599e6f) |
| 09-30 15:34 | 平台默认拒绝在这种触发方式下检出外部代码，加参数允许 | [`795a4d713`](https://github.com/yetone/magpie/commit/795a4d7130eb3bc6c11634f072e0ed399ae11964) |
| 12-30 | 删除整个功能 | [`04b955eec`](https://github.com/yetone/magpie/commit/04b955eecbd77f1551a6da3dd0a5b35407a36687) |

维护者统计有 105 个 fork 触发过 1,161 次运行，抽查 30 次，其中 14 次跑到了持有密钥的任务（[`LESSONS.md L276-L290`](https://github.com/yetone/magpie/blob/74cf6e77920ae8830dfd1eb01d990ccf852ec7c6/LESSONS.md#L276-L290)）。没有公开证据说明密钥被人拿走过。

**说明什么**。当时的注释已经写明“任何人的 PR 都能读到这把密钥，所以用低额度的”。风险是知道的，只是接受了，然后忘了。账本里直到 12-30 才第一次提到它。接受风险的决定需要到期日。

## C8 同一个 issue 修了四次

| 时间 | 版本 | 提交 |
| --- | --- | --- |
| 10-05 05:40 | v0.1.920，修了被报告的那一行 | [`da2a018d8`](https://github.com/yetone/magpie/commit/da2a018d89a007831030d169f0af6736a5598b5f) |
| 10-05 06:40 | v0.1.925，另一条路径 | [`b590edb5e`](https://github.com/yetone/magpie/commit/b590edb5efbfe6182835bc1c716e1e297073199b) |
| 10-05 07:55 | v0.1.931，每一行 | [`73d1466ff`](https://github.com/yetone/magpie/commit/73d1466ff7c770a63c1e614b0d10f9cd9a1fa944) |
| 10-05 09:32 | v0.1.938，另外几个 Agent | [`bfcb7b064`](https://github.com/yetone/magpie/commit/bfcb7b06473725b3bcfa600617a6c9ecdee53120) |
| 10-06 10:44 | 又找到一个漏掉的 Agent | [`6f1da2c58`](https://github.com/yetone/magpie/commit/6f1da2c5852de2248426e5051b6de784fe808d52) |

同一位用户的一个反馈，四小时里发了四个版本。10-07“修复要覆盖所有兄弟路径”升级为规范（[`8731dd9f3`](https://github.com/yetone/magpie/commit/8731dd9f386f8ab4e0c02c41e804df00bcf25ec9)），之后 12-09、12-30 仍有记录。最后一次最说明问题：写下这条教训的那个提交，自己也漏了一处，四小时后补上（[`f298496df`](https://github.com/yetone/magpie/commit/f298496df9e776d3d625b663a5c49b26191b0ebc)）。

**说明什么**。有些规则没法变成通用检查。这时能做的只有两件：评审时专门问一遍；遇到具体的一类时，为那一类写检查。把它写得更长没有帮助。

也要看到另一面：四个版本在四小时内送到同一个用户手里。换成每周发布的产品，这四次返工会花掉一个月。快速交付没有减少错误，它降低了每次错误的代价。

## C9 根因判断错误：注入能复现，不等于找对了

| 时间 | 事件 | 提交 |
| --- | --- | --- |
| 12-04 05:03 | 内存分配测试在 CI 变红。判断是别的协程碰巧分配了内存；人为注入一次大分配，报错文字一模一样；改成取五轮最小值 | [`e63902a75`](https://github.com/yetone/magpie/commit/e63902a75b2cd7b8d8cea22b1aa5fb9da5b4ec33) |
| 12-04 05:44 | CI 还是红，而且每次都是同一个字节数。推翻之前的判断：“突发不会每次都精确到字节”。真正的原因是环境变量表只增不减 | [`4824111c3`](https://github.com/yetone/magpie/commit/4824111c377550a8aeedef72dcd74c890ff9404f) |

第一次的过程看起来无可挑剔：有注入、有红证明、有弄坏的用例、写明了没跑什么。它仍然错了，因为没有拿原因去对照真实失败的细节。238,800 这个数在第一次的提交信息里就写着，再看一次别的运行就会发现它每次都一样。

模版把它写成 S-15，并放进评审的第二问。
