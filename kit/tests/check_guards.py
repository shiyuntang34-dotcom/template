"""每个守卫：完好时绿，手工弄坏时红。没有“弄坏它”的守卫不许存在。"""
import datetime
import json
import os
import unittest

from kit import guards, util
from kit.tests.base import Project

TODAY = datetime.date.today()
FAKE = "ghp_" + "a1B2" * 9  # 拼出来，免得这个文件自己被当成泄露


def ago(n):
    return (TODAY - datetime.timedelta(days=n)).isoformat()


LESSON = """---
id: L-9001
rule: 测试用
status: {status}
severity: {severity}
applies_to: [src/**]
seen: [{seen}]
guard: {guard}
guard_since: {since}
recurred: [{recurred}]
review_by: {review_by}
evidence: x
origin: local
---
"""


def lesson(t, status="observed", severity="normal", seen="", guard="", since="", recurred="", review_by=""):
    t.write("lessons/L-9001-x.md", LESSON.format(**{k: v for k, v in locals().items() if k != "t"}))


def contract(t, version):
    t.write("contracts/registry.json", json.dumps({"contracts": [{
        "id": "orders-v1", "path": "contracts/orders.json", "version": version, "producer": "orders",
        "consumers": ["billing"], "acceptance": "true"}]}))


def break_contract(t):
    t.git("checkout", "-q", "main")
    contract(t, "1.0.0")
    t.write("contracts/orders.json", '{"state": "open"}')
    t.commit()
    t.git("checkout", "-q", "-B", "t")
    t.write("contracts/orders.json", '{"state": "opened"}')


# 守卫名 -> [(弄坏的办法, 报错里必须出现的字)]
BREAK = {
    "context-budget": [(lambda t: t.write("AGENTS.md", t.read("AGENTS.md") + "长" * 9000), "超过预算"),
                       (lambda t: (t.write("CLAUDE.md", "@AGENTS.md\n@lessons/big.md\n"), t.write("lessons/big.md", "x" * 20000)), "超过预算")],
    "links": [(lambda t: t.write("docs/x.md", "[a](没有这个文件.md)"), "链接断了")],
    "system-docs": [(lambda t: t.write("docs/system/x.md", "---\nowner: a\npaths: [src/**]\nverified: 2026-01-01\n---\n" + "x" * 30000), "按职责拆开"),
                    (lambda t: t.write("docs/system/x.md", "---\nowner: a\npaths: [src/**]\nverified: 2026-01-01\n---\n| INV-90 | 钱不会凭空多出来 | |\n"), "INV-90")],
    "lessons": [(lambda t: lesson(t, seen=", ".join(ago(n) for n in (40, 30, 20))), "逾期未升级"),
                (lambda t: lesson(t, severity="critical", seen=ago(20)), "逾期未升级"),
                (lambda t: lesson(t, status="guarded", seen=ago(1), guard="path:tests/没有.py"), "不存在"),
                (lambda t: lesson(t, status="guarded", seen=ago(60), guard="kit:links", since=ago(50), recurred=ago(20)), "守卫没拦住"),
                (lambda t: lesson(t, status="judgement", seen=ago(1)), "review_by")],
    "standards": [(lambda t: t.write("docs/standards.md", "| S-01 | 要写好代码 | |\n"), "S-01"),
                  (lambda t: t.write("docs/standards.md", "| S-01 | 要写好代码 | `kit:没有` |\n"), "不存在的守卫"),
                  (lambda t: t.write("docs/standards.md", "# 空\n"), "一条 S- 规则都没读到")],
    "decisions": [(lambda t: t.write("docs/decisions/0009-x.md", "---\nstatus: active\ndate: 2026-01-01\ndecided_by: a\noverrides: S-01\n---\n"), "必须写 expires"),
                  (lambda t: t.write("docs/decisions/0009-x.md", "---\nstatus: active\ndate: 2026-01-01\ndecided_by: a\noverrides: S-01\nexpires: %s\n---\n" % ago(1)), "到期"),
                  (lambda t: t.write("docs/decisions/0001-again.md", "---\nstatus: active\ndate: 2026-01-01\ndecided_by: a\n---\n"), "编号重复")],
    "contracts": [(break_contract, "版本号没变"),
                  (lambda t: (break_contract(t), contract(t, "2.0.0")), "没有改动记录"),
                  (lambda t: (break_contract(t), t.write("contracts/registry.json", '{"contracts": []}')), "被移除")],
    "change-records": [(lambda t: t.write("src/a.py", "x = 1\n" * 30), "没有改动记录"),
                       (lambda t: t.write("kit.json", t.read("kit.json") + "\n"), "approval"),
                       (lambda t: t.write("changes/r.md", "---\nid: r\ntitle: t\ntype: fix\nrisk: low\n---\n"), "red_cmd"),
                       (lambda t: t.write("changes/r.md", "---\nid: r\ntitle: t\ntype: feature\nrisk: high\nnot_run: 无\n---\n"), "独立评审"),
                       (lambda t: t.write("changes/r.md", "---\nid: r\ntitle: t\ntype: docs\nrisk: low\ninvariants: [INV-99]\n---\n"), "INV-99")],
    "project": [(lambda t: t.write("backend/a.py", "x = 1\n"), "commands 是空的"),
                (lambda t: (t.write("backend/a.py", "x = 1\n"), t.edit("kit.json", '"fixture"', '"template"')), "还没初始化"),
                (lambda t: (t.write("backend/a.py", "x = 1\n"), t.write("product/CHARTER.md", "待填：一句话\n")), "还有“待填”"),
                (lambda t: (t.write("backend/a.py", "x = 1\n"), t.write("README.md", "# x\n\n待填：一句话\n")), "README.md 还有“待填”"),
                (lambda t: (t.write("backend/a.py", "x = 1\n"), os.remove(t.root + "/product/CHARTER.md")), "没有 product/CHARTER.md")],
    "secrets": [(lambda t: t.write("conf/.env.local", "A=1\n"), "conf/.env.local：看文件名"),
                (lambda t: t.write("src/a.py", "k = '%s'\n" % FAKE), "src/a.py：里面有形状像密钥"),
                (lambda t: (t.write("src/a.py", "k = '%s'\n" % FAKE), t.commit(),
                            t.write("src/a.py", "k = ''\n"), t.commit()), "src/a.py：在这个分支的历史里出现过"),
                (lambda t: (t.write("src/配 置.py", "k = '%s'\n" % FAKE), t.commit()), "src/配 置.py：里面有形状像密钥"),
                (lambda t: (t.write("src/配 置.py", "k = '%s'\n" % FAKE), t.commit(), t.write("src/配 置.py", ""), t.commit()), "src/配 置.py：在这个分支的历史里"),
                (lambda t: (t.write("release.p12", "\0\1\2"), t.commit(), os.remove(t.root + "/release.p12"), t.commit()), "release.p12：在这个分支的历史里")],
    "workflows": [(lambda t: t.write(".github/workflows/x.yml", "on:\n  pull_request_target:\npermissions: {}\njobs:\n  a:\n    steps:\n      - uses: actions/checkout@%s\n" % ("a" * 40)), "任何人的 PR"),
                  (lambda t: t.write(".github/workflows/x.yml", "on: push\npermissions: {}\njobs:\n  a:\n    steps:\n      - uses: a/b@v1\n"), "没有固定到提交"),
                  (lambda t: t.edit(".github/workflows/gate.yml", "github.sha", "github.ref"), "顶掉"),
                  (lambda t: t.write(".github/workflows/x.yml", "on: push\njobs: {}\n"), "没有顶层 permissions")],
    "skills": [(lambda t: t.write(".claude/skills/demo/SKILL.md", "另一套"), "两套规则"),
               (lambda t: t.write(".agents/skills/x/SKILL.md", "没有 front matter"), "name/description")],
    "loops": [(lambda t: t.edit("loops/hygiene.md", "stop:", "stop_:"), "缺 stop")],
}


class Guards(Project):
    def setUp(self):
        super().setUp()
        self.commit("init")

    def run_guard(self, name):
        cfg = util.config(self.root)
        return guards.GUARDS[name](self.root, cfg, guards.context(self.root, cfg, gate="merge"))[0]

    def test_fixture_is_green(self):
        cfg = util.config(self.root)
        got = guards.run_all(self.root, cfg, guards.context(self.root, cfg, gate="merge"))
        self.assertEqual({k: v[0] for k, v in got.items() if v[0]}, {})

    def test_every_guard_is_broken_by_hand(self):
        self.assertEqual(set(BREAK), set(guards.GUARDS))

    def break_it(self, name):
        for n, (how, want) in enumerate(BREAK[name]):
            with self.subTest(case=n):
                self.git("add", "-A")
                self.git("reset", "-q", "--hard")
                self.git("checkout", "-q", "-B", "t", "main")
                self.assertEqual(self.run_guard(name), [], "没弄坏之前就红了")
                how(self)
                self.assertIn(want, "\n".join(self.run_guard(name)))

    def test_secret_guard_stays_quiet_on_examples(self):
        self.write("docs/aws.txt", "AKIA" + "IOSFODNN7EXAMPLE\n")
        self.write(".env.example", "TOKEN=\n")
        self.write("conf/.env.local.example", "TOKEN=\n")
        self.assertEqual(self.run_guard("secrets"), [])

    def test_links_and_decisions_accept_common_styles(self):
        self.write("docs/a.md", "[从仓库根算](/docs/b.md)\n")
        self.write("docs/b.md", "x\n")
        head = "---\nstatus: active\ndate: 2026-01-01\ndecided_by: a\n---\n"
        self.write("docs/decisions/2024-01-15-a.md", head)
        self.write("docs/decisions/2024-03-02-b.md", head)
        self.assertEqual((self.run_guard("links"), self.run_guard("decisions")), ([], []))
        os.remove(self.root + "/docs/b.md")
        self.assertIn("/docs/b.md", "\n".join(self.run_guard("links")))

    def test_problems_older_than_this_change_only_warn(self):
        """接入已有仓库时，旧工作流和旧断链只提醒；这次改到的、这次弄断的才拦。"""
        self.write(".github/workflows/old.yml", "on: push\njobs:\n  a:\n    steps:\n      - uses: a/b@v1\n")
        self.write("docs/old.md", "[a](早就没了.md) [b](here.md)\n")
        self.write("docs/here.md", "x\n")
        self.commit("旧内容")
        self.git("checkout", "-q", "-b", "t")
        self.write("src/a.py", "x = 1\n")
        self.assertEqual((self.run_guard("workflows"), self.run_guard("links")), ([], []))
        os.remove(self.root + "/docs/here.md")
        self.assertIn("here.md", "\n".join(self.run_guard("links")))
        self.write(".github/workflows/old.yml", self.read(".github/workflows/old.yml") + "\n")
        self.assertIn("没有固定到提交", "\n".join(self.run_guard("workflows")))

    def test_unreadable_input_is_a_failure(self):
        self.write("contracts/registry.json", "{坏的")
        cfg = util.config(self.root)
        code, out = self.dev("check")
        self.assertEqual(code, 1, out)
        self.assertIn("读不出算失败", out)

    def test_lesson_waits_for_three_days_and_same_day_counts_once(self):
        lesson(self, seen=", ".join([ago(2), ago(2), ago(1)]))
        self.assertEqual(self.dev("lesson", "due")[1].strip(), "共 0 条该升级")
        code, out = self.dev("lesson", "seen", "L-9001", "--evidence", "abc123")
        self.assertEqual(code, 0, out)
        self.assertIn("L-9001", self.dev("lesson", "due")[1])
        self.assertIn("abc123", self.read("lessons/L-9001-x.md"))

    def test_judgement_past_review_date_only_warns(self):
        lesson(self, status="judgement", seen=ago(9), review_by=ago(1))
        self.assertEqual(self.run_guard("lessons"), [])


for _name in BREAK:
    setattr(Guards, "test_break_" + _name.replace("-", "_"), lambda self, name=_name: self.break_it(name))


class FrontMatter(unittest.TestCase):
    def test_comments_quotes_lists(self):
        m, body = util.front('---\na: x # 注释\nb: "x # 不是注释" # 注释\nc: [p, q] # 注释\nd:   # 空\ne:\n  - 1\n  - 2\n---\n正文')
        self.assertEqual(m, {"a": "x", "b": "x # 不是注释", "c": ["p", "q"], "d": "", "e": ["1", "2"]})
        self.assertEqual(body, "正文")

    def test_garbage_raises(self):
        for bad in ("---\na: x\n", "---\n乱写\n---\n", "---\na: [x\n---\n"):
            with self.assertRaises(util.KitError):
                util.front(bad)

    def test_glob(self):
        self.assertTrue(util.match("a/b/tests/c.py", ["**/tests/**"]) and util.match("tests/c.py", ["**/tests/**"]))
        self.assertTrue(util.match("src/a/b.py", ["src/**"]) and not util.match("src2/a.py", ["src/**"]))
        self.assertFalse(util.match("a/b.py", ["*.py"]))
