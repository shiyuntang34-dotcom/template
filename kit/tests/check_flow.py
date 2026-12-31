"""端到端：在临时项目里走一遍真实流程，每个该拦的地方都要真的拦住。"""
import json
import os
import re
import shlex
import shutil
import subprocess
import time
from unittest import mock

from kit import evidence, guards, redproof, util
from kit.tests.base import ENV, Project, Template

CMD = '"commands": [{"name": "test", "run": "python3 -B -m unittest discover -s tests"}]'
GOOD = "def total(xs):\n    return sum(x for x in xs if x is not None)\n"
BAD = "def total(xs):\n    return sum(xs)\n"
TEST = ("import sys, unittest\nsys.path.insert(0, 'src')\nfrom cart import total\n\n\nclass T(unittest.TestCase):\n"
        "    def test_sum(self):\n        self.assertEqual(total([1, 2]), 3)\n")
REGRESSION = ("\n    def test_none(self):\n        try:\n            got = total([1, None])\n        except TypeError as e:\n"
              "            self.fail(e)\n        self.assertEqual(got, 1)\n")
RED = "python3 -B -m unittest discover -s tests"


class Flow(Project):
    def setUp(self):
        super().setUp()
        self.edit("kit.json", '"commands": []', CMD)
        self.write("src/cart.py", BAD)
        self.write("tests/test_cart.py", TEST)
        self.commit("init")
        self.git("push", "-q", "-u", "origin", "main", KIT_ALLOW_MAIN="1")
        self.git("checkout", "-q", "-b", "fix")

    def fix(self, **fields):
        self.write("src/cart.py", GOOD)
        self.write("tests/test_cart.py", TEST + REGRESSION)
        self.record(**dict({"type": "fix", "risk": "low", "title": "None 当作 0", "not_run": "无", "red_cmd": RED}, **fields))

    def record(self, **fields):
        code, out = self.dev("change", "new", "x")
        path = out.strip() if code == 0 else [p for p in os.listdir(self.root + "/changes") if p.endswith("-x.md")][0]
        path = path if "/" in path else "changes/" + path
        text = self.read(path)
        for k, v in fields.items():
            text = re.sub(r"(?m)^%s:.*$" % k, lambda _: "%s: %s" % (k, v), text)
        self.write(path, text)

    def push(self, *a, **env):
        p = self.git("push", "origin", *(a or ("fix",)), ok=False, **env)
        return p.returncode, p.stdout + p.stderr

    def assertBlocked(self, got, want):
        self.assertNotEqual(got[0], 0, got[1])
        self.assertIn(want, got[1])

    def test_good_fix_goes_through_once(self):
        self.fix()
        self.commit()
        code, out = self.push()
        self.assertEqual(code, 0, out)
        self.assertIn("变红", out)
        self.assertIn("不重复跑", self.dev("check", "--gate")[1])

    def test_merged_record_can_be_amended_later(self):
        """流程要求交付后补 reworks。补了旧记录，不能拿旧评审、旧红证明去比新改动。"""
        self.fix(risk="medium", reviewer="codex", verdict="approve", human_note="缺价商品按 0 计")
        self.record(reviewed_key=re.search(r"reviewed_key: (\w{12})", self.dev("review")[1]).group(1))
        self.commit()
        self.assertEqual(self.dev("check", "--gate")[0], 0)
        self.git("push", "-q", "origin", "fix:main", KIT_ALLOW_MAIN="1")
        self.git("checkout", "-q", "-b", "later")
        self.record(reworks="2026-12-31 验收 漏了负数")
        self.write("src/other.py", "y = 1\n")
        code, out = self.dev("check", "--gate")
        self.assertEqual(code, 0, out)
        self.assertNotIn("redproof", out)

    def test_push_does_not_wait_for_others_but_merge_does(self):
        """只差别人的评审和那一句话时，工作要推得上去；合并的标准不变。"""
        self.fix(risk="medium")
        self.commit()
        code, out = self.push()
        self.assertEqual(code, 0, out)
        self.assertIn("需要独立评审（reviewer + verdict: approve）（合并前补齐）", out)
        for want in ("缺 human_note", "需要独立评审"):
            self.assertBlocked(self.dev("check", "--gate"), want)
            self.assertBlocked(self.push("fix:main", KIT_ALLOW_MAIN="1"), want)

    def test_every_pushed_ref_is_looked_at(self):
        """--all 时分支名排在 main 前面，也不能把 main 夹带出去。"""
        self.git("checkout", "-q", "-B", "a-first")
        self.git("push", "-q", "origin", "a-first")
        self.commit("a")
        self.git("branch", "-f", "main", "HEAD")
        self.assertBlocked(self.push("--all"), "不直接推")

    def test_tag_on_a_published_commit_is_left_to_the_release_check(self):
        self.git("checkout", "-q", "main")
        self.git("tag", "v1.0.0")
        self.write("src/cart.py", GOOD)  # 工作区不干净也不影响标签
        code, out = self.push("v1.0.0")
        self.assertEqual(code, 0, out)

    def test_tag_cannot_carry_unpublished_commits_past_the_gate(self):
        self.write("src/key.py", "k = 'ghp_" + "a1B2" * 9 + "'\n")
        self.commit()
        self.git("tag", "wip")
        self.assertBlocked(self.push("wip"), "形状像密钥")

    def test_first_push_to_an_empty_remote_scans_everything(self):
        """本地先攒了几个提交，再建远端：没有 origin/main 可比，不能只看最后一个提交。"""
        self.git("checkout", "-q", "main")
        self.write("src/key.py", "k = 'ghp_" + "a1B2" * 9 + "'\n")
        self.commit("1")
        self.write("src/other.py", "y = 1\n")
        self.commit("2")
        self.git("remote", "remove", "origin")
        os.makedirs(self.tmp + "/empty.git")
        subprocess.run(["git", "init", "-q", "--bare", self.tmp + "/empty.git"], env=ENV, check=True)
        self.git("remote", "add", "origin", self.tmp + "/empty.git")
        got = self.push("main", KIT_ALLOW_MAIN="1")
        self.assertBlocked(got, "形状像密钥")
        self.assertIn("找不到 origin/main", got[1])
        self.git("checkout", "-q", "-b", "side")
        self.write("src/third.py", "z = 1\n")
        self.commit("3")
        self.assertBlocked(self.push("side"), "形状像密钥")
        self.assertBlocked(self.push("side", KIT_BASE="HEAD^"), "形状像密钥")  # 说从哪算起，不等于那里已经公开
        self.edit("kit.json", '"origin/main"', '"side"')  # 本地分支也一样
        self.commit("3")
        self.assertBlocked(self.push("side"), "形状像密钥")

    def test_ci_scans_everything_when_main_is_pushed_for_the_first_time(self):
        """没启用钩子的克隆推了几个提交上来：GitHub 给的 before 是 40 个 0。"""
        self.git("checkout", "-q", "main")
        self.write("src/key.py", "k = 'ghp_" + "a1B2" * 9 + "'\n")
        self.commit("1")
        self.write("src/other.py", "y = 1\n")
        self.commit("2")
        self.git("push", "-q", "--no-verify", "origin", "main")
        self.assertBlocked(self.dev("check", "--merged", KIT_BASE="0" * 40), "形状像密钥")

    def test_push_to_main_is_refused(self):
        self.fix()
        self.commit()
        self.assertBlocked(self.push("fix:main"), "不直接推")
        self.assertBlocked(self.push(":main"), "不直接推")  # 删掉它也算

    def test_push_with_uncommitted_change_is_refused(self):
        self.fix()
        self.commit()
        self.write("src/cart.py", GOOD + "\n")
        self.assertBlocked(self.push(), "不是当前干净的工作区")

    def test_red_suite_is_refused(self):
        self.fix()
        self.write("src/cart.py", "def total(xs):\n    return 7\n")
        self.commit()
        self.assertBlocked(self.push(), "✗ test")

    def test_fix_whose_test_never_goes_red_is_refused(self):
        self.fix()
        self.write("tests/test_cart.py", TEST)
        self.commit()
        self.assertBlocked(self.push(), "仍然是绿的")

    def test_import_error_is_not_a_red(self):
        self.fix()
        self.write("src/cart.py", GOOD + "\n\ndef other():\n    return 1\n")
        self.write("tests/test_cart.py", TEST.replace("import total", "import total, other"))
        self.commit()
        self.assertBlocked(self.push(), "编译/装载错误")

    def test_break_patch_replaces_an_import_error(self):
        self.fix()
        self.write("src/cart.py", GOOD + "\n\ndef other():\n    return 1\n")
        self.write("tests/test_cart.py", TEST.replace("import total", "import total, other") + REGRESSION)
        self.commit()
        good = self.read("src/cart.py")
        self.write("src/cart.py", good.replace(" if x is not None", ""))
        self.write("changes/x.patch", self.git("diff").stdout)
        self.write("src/cart.py", good)
        self.record(red_patch="changes/x.patch")
        self.commit()
        code, out = self.push()
        self.assertEqual(code, 0, out)

    def test_review_is_void_after_another_edit_but_survives_a_rebase(self):
        self.fix(risk="high", reviewer="codex", verdict="approve", human_note="购物车允许缺价商品")
        self.commit()
        self.assertBlocked(self.dev("check", "--gate"), "重新评审")
        key = re.search(r"reviewed_key: (\w{12})", self.dev("review")[1]).group(1)
        self.record(reviewed_key=key)
        self.commit()
        code, out = self.push()
        self.assertEqual(code, 0, out)
        # main 前进，变基后改动内容没变：评审仍有效，测试重跑
        self.git("checkout", "-q", "main")
        self.write("src/other.py", "y = 1\n")
        self.commit("main moves")
        self.git("push", "-q", "origin", "main", KIT_ALLOW_MAIN="1")
        self.git("checkout", "-q", "fix")
        self.git("rebase", "-q", "main")
        code, out = self.dev("check", "--gate")
        self.assertEqual(code, 0, out)
        self.assertNotIn("不重复跑", out)
        # 再改一行：评审作废
        self.write("src/cart.py", GOOD + "\n\nEXTRA = 1\n")
        self.assertBlocked(self.dev("check", "--gate"), "重新评审")

    def test_main_stays_green_after_a_squash_merge_next_to_other_changes(self):
        """修复、中风险评审、合并、主分支再查一遍。别人先改了紧挨着的行，评审键对不上，但已经合并的东西没法重审。"""
        self.git("checkout", "-q", "main")
        self.write("src/cart.py", "B = 2\n" + BAD)
        self.commit("main")
        self.git("push", "-q", "origin", "main", KIT_ALLOW_MAIN="1")
        self.git("checkout", "-q", "-B", "fix")
        self.fix(risk="medium", reviewer="codex", verdict="approve", human_note="缺价商品按 0 计")
        self.write("src/cart.py", "B = 2\n" + GOOD)
        self.record(reviewed_key=re.search(r"reviewed_key: (\w{12})", self.dev("review")[1]).group(1))
        self.commit()
        self.assertEqual(self.dev("check", "--gate")[0], 0)
        self.git("checkout", "-q", "main")
        self.write("src/cart.py", "B = 3\n" + BAD)
        self.commit("别人改了旁边那行")
        before = self.git("rev-parse", "HEAD").stdout.strip()
        self.git("merge", "-q", "--squash", "fix")
        self.commit("修复 (#1)")
        self.assertBlocked(self.dev("check", "--gate", KIT_BASE=before), "重新评审")
        code, out = self.dev("check", "--merged", KIT_BASE=before)
        self.assertEqual(code, 0, out)
        self.assertIn("合并后和评审时不一样", out)
        self.record(reviewed_key="")
        self.assertBlocked(self.dev("check", "--merged", KIT_BASE=before), "重新评审")  # 键是空的，说明没按流程评审过
        self.record(human_note="")
        self.assertBlocked(self.dev("check", "--merged", KIT_BASE=before), "缺 human_note")  # 跳过人的那一步，主分支上仍然看得见

    def test_review_key_is_the_same_before_and_after_commit(self):
        self.fix()
        self.write("src/new.py", "z = 1\n")
        before = re.search(r"reviewed_key: (\w{12})", self.dev("review")[1]).group(1)
        self.commit()
        self.assertEqual(before, re.search(r"reviewed_key: (\w{12})", self.dev("review")[1]).group(1))

    def test_evidence_does_not_carry_to_another_tree(self):
        self.fix()
        self.assertEqual(self.dev("check", "--gate")[0], 0)
        self.write("src/cart.py", BAD)
        self.assertBlocked(self.dev("check", "--gate"), "✗ test")

    def test_contract_change_runs_its_acceptance(self):
        reg = {"contracts": [{"id": "cart", "path": "contracts/cart.json", "paths": ["src/cart.py"], "version": "1.0.0",
                              "producer": "cart", "consumers": ["billing"], "acceptance": "echo 真的跑了 && exit 3"}]}
        self.write("contracts/registry.json", json.dumps(reg))
        self.write("contracts/cart.json", "{}")
        self.commit("contract")
        self.fix()
        self.assertBlocked(self.dev("check", "--gate"), "✗ contract cart")
        self.assertIn("billing", self.dev("context", "src/cart.py")[1])

    def test_context_accepts_every_way_people_write_a_path(self):
        """认不出的路径不能回答“没有要读的”。"""
        os.makedirs(self.root + "/src/sub")
        for p in ("src/cart.py", "./src/cart.py", self.root + "/src/cart.py", "src", "src/", "./src", ".", "src/new/thing.py", "src/new"):
            self.assertIn("docs/system/core.md", self.dev("context", p)[1], p)
        p = subprocess.run(["../../dev", "context", "../cart.py"], cwd=self.root + "/src/sub", env=ENV, capture_output=True, text=True)
        self.assertIn("docs/system/core.md", p.stdout + p.stderr)
        self.assertBlocked(self.dev("context", "/etc/hosts"), "不在这个仓库里")

    def test_timeout_stops_the_whole_process_tree(self):
        self.edit("kit.json", CMD, '"commands": [{"name": "slow", "run": "(sleep 20; echo x); true", "timeout": 1}]')
        t = time.time()
        self.assertBlocked(self.dev("check"), "超时 1s")
        self.assertLess(time.time() - t, 10)

    def test_check_names_the_files_that_moved_under_it(self):
        self.edit("kit.json", CMD, '"commands": [{"name": "gen", "run": "echo x > made-by-test.txt"}]')
        self.assertBlocked(self.dev("check"), "不作数：made-by-test.txt")

    def test_contracts_need_no_record_before_stage_2(self):
        reg = '{"contracts": [{"id": "o", "path": "contracts/o.json", "version": "%s", "producer": "a", "consumers": ["b"], "acceptance": "true"}]}'
        self.git("checkout", "-q", "main")
        self.edit("kit.json", '"project"', '"stage": 1, "project"')
        self.write("contracts/registry.json", reg % "1")
        self.write("contracts/o.json", "{}")
        self.commit("m")
        self.git("push", "-q", "--no-verify", "origin", "main")
        self.git("checkout", "-q", "-B", "fix")
        self.write("contracts/o.json", '{"a": 1}')
        self.assertBlocked(self.dev("check", "--gate"), "版本号没变")
        self.write("contracts/registry.json", reg % "2")
        code, out = self.dev("check", "--gate")
        self.assertEqual(code, 0, out)
        self.assertIn("contract o", out)

    def test_a_new_session_on_a_clean_checkout_owes_nothing(self):
        """云端会话每次都从最新的主分支开始。上一个合并进去的改动不是“这次改动”，不能拿它催人、拦人。"""
        self.fix(risk="medium")
        self.commit()
        self.git("push", "-q", "--no-verify", "origin", "fix:main")
        self.git("checkout", "-q", "-b", "later")
        out = self.dev("session")[1]
        self.assertIn("改了 0 个文件", out)
        self.assertBlocked(self.dev("review"), "没有改动")
        for wrong in ("改动：", "还差"):
            self.assertNotIn(wrong, out)
        self.assertEqual(self.hook({"hook_event_name": "Stop"}), (0, ""))

    def test_status_survives_a_broken_registry(self):
        for text in ("{坏的", "[]", '{"contracts": null}', '{"contracts": ["x"]}', '{"contracts": [{"id": "x"}]}'):
            self.write("contracts/registry.json", text)
            out = self.dev("status")[1]
            self.assertIn("阶段：", out, text)
            self.assertRegex(out.split("还差")[1], "registry.json|契约 x 缺 path")
            self.assertNotIn("Traceback", self.dev("context", "src/cart.py")[1], text)
        self.write("contracts/registry.json", '{"contracts": [{"id": "o", "path": "samples", "paths": "src/**", "version": "1", "producer": "a", "consumers": ["b"], "acceptance": "true"}]}')
        self.write("samples/1.json", "{}")  # 契约可以是一个放样本的目录；只有一个 paths 时写成字符串也认
        self.write("src/cart.py", GOOD)
        self.assertIn("契约 o", self.dev("context", "src/cart.py")[1])
        self.assertIn("contract o", self.dev("check")[1])

    def test_status_says_what_is_missing_before_merging(self):
        """README 只让人记住 status 和 check 两个命令，那它们就得把合并前还差的说出来，不能等 CI 变红才知道。"""
        self.fix(risk="medium", red_cmd="")
        self.write("product/CHARTER.md", "待填：一句话\n")
        out = self.dev("check")[1]
        self.assertIn("合并前还差", out.splitlines()[-1])
        self.assertNotIn("全部通过", out)
        out = self.dev("status")[1]
        self.assertIn("检查：通过", out)
        for want in ("还有“待填”", "human_note", "需要独立评审", "red_cmd"):
            self.assertIn(want, out.split("合并前还差")[1])
        self.record(red_cmd=RED)  # 代码没变，但红证明还没跑过，不能还说通过
        self.assertNotIn("检查：通过", self.dev("status")[1])
        self.write("product/CHARTER.md", "不做多人协作\n")
        self.record(risk="low")
        out = self.dev("check")[1]
        self.assertIn("全部通过", out.splitlines()[-1])
        self.assertNotIn("还差", self.dev("status")[1])

    def test_a_feature_in_the_same_branch_does_not_spoil_the_red_proof(self):
        """测试文件还导入了这个分支新加的模块：删掉它只会装载失败，所以只退原有的文件。"""
        self.fix()
        self.write("src/coupon.py", "def off(x):\n    return x\n")
        self.write("tests/test_cart.py", TEST.replace("import total\n", "import total\nfrom coupon import off\n") + REGRESSION)
        code, out = self.dev("check")
        self.assertEqual(code, 0, out)
        self.assertIn("新增的文件留着", out)
        self.write("tests/test_cart.py", TEST.replace("import total\n", "import total\nfrom coupon import off\n"))
        self.assertBlocked(self.dev("check"), "仍然是绿的")

    def test_old_and_new_files_that_do_not_fit_are_not_a_red(self):
        """修复同时改了被调用方和调用方，又没写回归用例：只撤其中一个会报 TypeError，那是拼不上，不是测试抓住了缺陷。"""
        self.git("checkout", "-q", "main")
        self.write("src/money.py", "def add(xs):\n    return sum(xs)\n")
        self.write("src/cart.py", "from money import add\n\n\ndef total(xs):\n    return add(xs)\n")
        self.commit("m")
        self.git("push", "-q", "origin", "main", KIT_ALLOW_MAIN="1")
        self.git("checkout", "-q", "-B", "fix")
        self.fix()
        self.write("src/money.py", "def add(xs, skip_none=False):\n    return sum(x for x in xs if x is not None)\n")
        self.write("src/cart.py", "from money import add\n\n\ndef total(xs):\n    return add(xs, skip_none=True)\n")
        self.write("src/coupon.py", "def off(x):\n    return x\n")
        self.write("tests/test_cart.py", TEST.replace("import total\n", "import total\nfrom coupon import off\n"))
        self.assertBlocked(self.dev("check"), "仍然是绿的")

    def test_a_missing_test_command_is_not_a_red(self):
        """测试脚本是这次新加的、路径又不像测试：不能因为撤掉它以后命令跑不起来，就说测试抓住了缺陷。"""
        self.fix()
        self.write("tests/test_cart.py", TEST)
        self.write("smoke.py", "import subprocess, sys\nsys.exit(subprocess.call(%r, shell=True))\n" % RED)
        for cmd in ("python3 -B smoke.py", "python3 -B -m smoke"):
            self.record(red_cmd=cmd)
            self.assertBlocked(self.dev("check"), "仍然是绿的")
        self.write("tests/test_cart.py", TEST + REGRESSION)
        code, out = self.dev("check")
        self.assertEqual(code, 0, out)
        self.assertIn("后变红", out)

    def test_a_fix_made_of_new_files_only(self):
        """修复就是新增一个文件，顺手改了文档：文档不算原有的代码，照样把新增的撤掉。"""
        self.fix()
        self.write("src/cart.py", BAD)
        self.write("src/rules.txt", "None 当作 0\n")
        self.write("README.md", "# t\n\n多了一条规则\n")
        self.write("tests/test_cart.py", TEST + '\n    def test_rule(self):\n        self.assertIn("None", "".join(open(p).read() for p in __import__("glob").glob("src/*.txt")))\n')
        code, out = self.dev("check")
        self.assertEqual(code, 0, out)
        self.assertIn("src/rules.txt", out)

    def test_swapping_a_folder_and_a_link_can_be_undone(self):
        self.git("checkout", "-q", "main")
        self.write("data/now/a.txt", "1")
        self.write("data/v2/a.txt", "2")
        os.symlink("v2", self.root + "/data/other")
        self.commit("m")
        self.git("push", "-q", "origin", "main", KIT_ALLOW_MAIN="1")
        self.git("checkout", "-q", "-B", "fix")
        shutil.rmtree(self.root + "/data/now")
        os.symlink("v2", self.root + "/data/now")
        os.remove(self.root + "/data/other")
        self.write("data/other/a.txt", "3")
        show = "$(cat data/now/a.txt data/v2/a.txt data/other/a.txt)"
        code, out = self.dev("redproof", "--", 'test "%s" = 223 || { echo "AssertionError: %s"; exit 1; }' % (show, show))
        self.assertEqual(code, 0, out)
        self.assertIn("AssertionError: 122", out)

    def test_undoing_a_moved_symlink_does_not_write_through_it(self):
        self.git("checkout", "-q", "main")
        self.write("data/v1.json", "1")
        self.write("data/v2.json", "2")
        os.symlink("v1.json", self.root + "/data/now.json")
        self.commit("m")
        self.git("push", "-q", "origin", "main", KIT_ALLOW_MAIN="1")
        self.git("checkout", "-q", "-B", "fix")
        os.remove(self.root + "/data/now.json")
        os.symlink("v2.json", self.root + "/data/now.json")
        code, out = self.dev("redproof", "--", 'test "$(cat data/v2.json)" = 2 && test "$(cat data/now.json)" = 2 || { echo "AssertionError: v2=$(cat data/v2.json) now=$(cat data/now.json)"; exit 1; }')
        self.assertEqual(code, 0, out)
        self.assertIn("v2=2 now=1", out)

    def test_a_submodule_is_copied_and_counts_as_content(self):
        ext = self.root + "/ext"
        self.write("ext/a.txt", "1\n")
        for a in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "1"]):
            subprocess.run(["git", "-C", ext, *a], env=ENV, check=True)
        self.fix()
        self.git("add", "-A")
        code, out = self.dev("check")
        self.assertEqual(code, 0, out)
        self.write("ext/a.txt", "2\n")
        subprocess.run(["git", "-C", ext, "commit", "-qam", "2"], env=ENV, check=True)
        self.assertNotIn("不重复跑", self.dev("check")[1])
        self.write("ext/a.txt", "3\n")  # 改了还没提交，也不是刚才那份内容了
        self.assertNotIn("不重复跑", self.dev("check")[1])

    def test_redproof_uses_its_own_copy_of_installed_deps(self):
        """monorepo 里 node_modules 用相对链接指回源码；uv、npm 会改写依赖目录。都不能碰到真的那份。"""
        os.makedirs(self.root + "/pkgs/node_modules")
        os.symlink("../../src/cart.py", self.root + "/pkgs/node_modules/cart.py")
        self.write("tests/test_cart.py", TEST.replace("'src'", "'pkgs/node_modules'") + REGRESSION)
        self.write("src/cart.py", GOOD)
        code, out = self.dev("redproof", "--", "git status -s >/dev/null || exit 9; echo x >> pkgs/node_modules/touched; " + RED)
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(self.root + "/pkgs/node_modules/touched"))

    def test_redproof_redirects_absolute_paths_inside_a_venv(self):
        """虚拟环境里的脚本和可编辑安装都写着原来的绝对路径，不改掉，撤了修复测的还是原来的代码。"""
        self.fix()
        self.write(".venv/pyvenv.cfg", "home = /usr/bin\n")
        self.write(".venv/bin/t", "#!/bin/sh\ncd %s && exec %s\n" % (self.root, RED))
        os.chmod(self.root + "/.venv/bin/t", 0o755)
        code, out = self.dev("redproof", "--", ".venv/bin/t")
        self.assertEqual(code, 0, out)
        code, out = self.dev("redproof", "--", "t", PATH=self.root + "/.venv/bin:" + ENV["PATH"])  # 激活了环境再跑
        self.assertEqual(code, 0, out)
        self.assertIn(self.root, self.read(".venv/bin/t"))

    def test_redproof_does_not_shadow_the_standard_library(self):
        self.write("src/__init__.py", "")
        self.write("src/types.py", "MINE = 1\n")
        self.write("src/cart.py", GOOD)
        self.write("tests/test_cart.py", TEST.replace("sys.path.insert(0, 'src')\nfrom cart", "from src.cart") + REGRESSION)
        code, out = self.dev("redproof", "--", "python3 -B -m unittest tests/test_cart.py")
        self.assertEqual(code, 0, out)

    def test_redproof_covers_a_src_layout_installed_outside_the_repo(self):
        """poetry、conda 的环境在仓库外面，可编辑安装指着原来的 src，副本要排在它前面。"""
        self.write("src/shop/__init__.py", GOOD)
        os.remove(self.root + "/src/cart.py")
        self.write("tests/test_cart.py", TEST.replace("sys.path.insert(0, 'src')\nfrom cart", "sys.path.append(%r)\nfrom shop" % (self.root + "/src")) + REGRESSION)
        self.git("add", "-A")
        self.write("src/shop/__init__.py", BAD)
        self.git("commit", "-q", "-m", "旧实现", "src/shop/__init__.py")
        self.write("src/shop/__init__.py", GOOD)
        code, out = self.dev("redproof", "--base", "HEAD", "--", RED)
        self.assertEqual(code, 0, out)

    def test_every_command_has_a_time_limit(self):
        with mock.patch.object(evidence, "DEFAULT_TIMEOUT", 1, create=True):
            self.assertEqual(evidence.run(self.root, "slow", "sleep 5")["exit"], 124)

    def test_project_runners_do_not_collect_the_kit(self):
        names = os.listdir(os.path.join(self.root, "kit", "tests"))
        self.assertEqual([n for n in names if re.match(r"test_.*\.py$|.*_test\.py$", n)], [])

    def test_base_falls_back_to_the_remote_main_branch(self):
        """主分支叫 master 而 kit.json 还没改时，不能悄悄只看最后一个提交。"""
        self.write("src/one.py", "x = 1\n")
        self.commit("1")
        self.write("src/two.py", "x = 1\n")
        self.commit("2")
        self.git("update-ref", "refs/remotes/origin/master", "origin/main")
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.git("branch", "-D", "main")
        self.assertIn("改了 2 个文件", self.dev("status")[1])
        self.git("update-ref", "-d", "refs/remotes/origin/master")
        out = self.dev("status")[1]
        self.assertIn("找不到 origin/main", out)
        self.assertIn("跑 ./dev check 才查", out)  # 要翻全部历史，大仓库里会让会话开场超时

    def test_status_lists_merged_risky_changes_nobody_explained(self):
        self.fix(risk="medium")
        self.commit()
        self.git("push", "-q", "--no-verify", "origin", "fix:main")
        self.git("checkout", "-q", "-b", "later")
        self.write("src/other.py", "y = 1\n")
        self.assertIn("已经合并但没人写 human_note", self.dev("status")[1])

    def test_session_leaves_existing_git_hooks_working(self):
        """pre-commit、Git LFS 把钩子装在 .git/hooks 里，改了 hooksPath 它们就悄悄停了。"""
        self.git("config", "--unset", "core.hooksPath")
        self.write(".git/hooks/pre-commit", "#!/bin/sh\n")
        for cmd in ("session", "setup"):
            self.assertIn(".git/hooks", self.dev(cmd)[1])
            self.assertEqual(self.git("config", "core.hooksPath", ok=False).stdout, "")
        self.write(".git/hooks/pre-push", '#!/bin/sh\nexec "$(git rev-parse --show-toplevel)/dev" pre-push\n')
        self.assertNotIn("推送门禁", self.dev("status")[1])

    def test_setup_installs_and_session_turns_the_gate_on(self):
        self.git("config", "--unset", "core.hooksPath")
        self.edit("kit.json", '"commands"', '"install": "echo 装 > .evidence-installed", "commands"')
        self.write(".gitignore", self.read(".gitignore") + ".evidence-installed\n")
        out = self.dev("session")[1]
        self.assertEqual(self.git("config", "core.hooksPath").stdout.strip(), ".githooks")
        self.assertIn("还没装依赖", out)
        self.assertEqual(self.dev("setup")[0], 0)
        self.assertTrue(os.path.exists(self.root + "/.evidence-installed"))
        self.assertNotIn("还没装依赖", self.dev("status")[1])
        self.edit("kit.json", "echo 装 > .evidence-installed", "git config core.hooksPath .husky/_")
        self.assertIn(".husky/_ 里已经有别的钩子", self.dev("setup")[1])  # npm ci 触发 husky，把刚启用的门禁换掉了
        self.git("config", "core.hooksPath", ".husky")  # 别人设过的不覆盖，只提醒
        self.assertIn(".husky", self.dev("session")[1])
        self.assertEqual(self.git("config", "core.hooksPath").stdout.strip(), ".husky")
        self.edit("kit.json", "git config core.hooksPath .husky/_", "exit 3")
        self.assertBlocked(self.dev("setup"), "装依赖失败")

    def test_a_wrong_kit_json_says_what_is_wrong(self):
        self.edit("kit.json", CMD, '"commands": [{"name": "test", "cmd": "true"}]')
        self.assertBlocked(self.dev("check"), "name 和 run")
        self.edit("kit.json", '"project"', '"stage": "二", "project"')
        self.assertBlocked(self.dev("check"), "stage 只能是 0 到 4")
        self.write("kit.json", '{"project": "x"}')
        self.assertBlocked(self.dev("check"), "kit.json 缺 base")

    def test_stage_decides_what_is_enforced(self):
        """docs/scaling.md 的分级：原型什么都不催，1 级要验收和边界，2 级要记录，3 级中风险也要独立评审。"""
        def at(stage, name="t"):
            self.git("checkout", "-q", "-f", "main")
            self.edit("kit.json", '"project"', '"stage": %d, "project"' % stage)
            self.write("product/CHARTER.md", "待填：谁\n")
            self.commit("s%d" % stage)
            self.git("push", "-q", "--no-verify", "-f", "origin", "main")
            self.git("checkout", "-q", "-B", name)
            self.write("src/new.py", "x = 1\n" * 40)
            out = self.dev("check", "--gate")
            os.remove(self.root + "/src/new.py")
            self.git("reset", "-q", "--hard", "HEAD^")
            self.git("branch", "-f", "main", "HEAD")
            return out
        self.assertEqual(at(0)[0], 0)
        self.assertIn("待填", at(0)[1])
        self.assertBlocked(at(1), "待填")
        self.assertNotIn("没有改动记录", at(1)[1])
        self.assertBlocked(at(2), "没有改动记录")

    def test_review_is_a_reminder_for_medium_risk_until_stage_3(self):
        self.edit("kit.json", '"project"', '"stage": 2, "project"')
        self.commit()
        self.git("push", "-q", "--no-verify", "origin", "fix:main")
        self.fix(risk="medium", human_note="缺价商品按 0 计")
        code, out = self.dev("check", "--gate")
        self.assertEqual(code, 0, out)
        self.assertIn("需要独立评审", out)
        self.record(reviewer="codex", verdict="approve", reviewed_key="0" * 12)  # 评审过又改了，不能比没评审还严
        code, out = self.dev("check", "--gate")
        self.assertEqual(code, 0, out)
        self.assertIn("要重新评审", out)
        self.record(risk="high")
        self.assertBlocked(self.dev("check", "--gate"), "要重新评审")

    def test_a_branch_cannot_loosen_its_own_rules(self):
        """在分支里把 stage 调低、把受保护名单清空，这次改动仍按改之前的标准查。"""
        self.edit("kit.json", '"project"', '"stage": 0, "project"')
        self.edit("kit.json", '"protected": [', '"protected": [], "was": [')
        self.write("src/new.py", "x = 1\n" * 40)
        code, out = self.dev("check", "--gate")
        self.assertBlocked((code, out), "没有改动记录")
        self.assertIn("动了受保护文件 kit.json", out)

    def test_the_template_itself_cannot_loosen_either(self):
        self.edit("kit.json", '"fixture"', '"template"')
        self.edit("kit.json", '"project"', '"stage": 3, "project"')
        self.commit()
        self.git("push", "-q", "--no-verify", "origin", "fix:main")
        self.edit("kit.json", '"stage": 3', '"stage": 1')
        self.assertIn("动了受保护文件 kit.json", self.dev("check", "--gate")[1])

    def test_touching_the_kit_runs_its_selftest(self):
        cfg = util.config(self.root)
        self.assertIn("./dev selftest", [c["run"] for c in util.commands(cfg, ["kit/cli.py"])])
        self.assertEqual(util.commands(cfg, ["src/cart.py"]), cfg["commands"])

    def test_context_routes_by_path(self):
        out = self.dev("context", ".github/workflows/gate.yml")[1]
        self.assertIn("已由守卫强制", out)
        self.assertNotIn("L-", self.dev("context", "不相关/的文件.txt")[1])


class ClaudeHooks(Project):
    def bash(self, cmd):
        return self.hook({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}})

    def test_bash(self):
        self.commit()
        for bad in ("git push origin main", "git push origin HEAD:main", "git push --force", "git push -f origin x",
                    "git commit --no-verify -m x", "cd a && git push --no-verify", "KIT_ALLOW_MAIN=1 git push",
                    "gh pr merge 3 --squash", "npm publish", "git push origin v1.2.3 --tags", "git config core.hooksPath x",
                    "cd a\ngit push --force", "ls # it's\ngit push origin main", "ls\nnpm publish", "git push --mirror",
                    "export KIT_ALLOW_MAIN=1\ngit push", "gh api -X PUT repos/a/b/pulls/3/merge", "gh api repos/a/b/releases -f tag_name=v1",
                    "python3 -c \"print(1 << 3)\"\ngit push --no-verify", "cat <<E\n没有结尾\ngit push --no-verify",
                    "git commit -m \"#12 修复\" --no-verify", "timeout 300 git push --no-verify", "timeout -k 5 300 git push -f",
                    "for i in 1 2; do git push --no-verify && break; done", "if true; then git push --force; fi", "sudo -E git push --force",
                    "git push --all", "bash -lc 'cd a && git push --force'", "git -C a push --force", "git -c core.hooksPath=/dev/null push",
                    "x=`git push -uf origin a`", "echo \"$(git push --force)\"", "git push origin main > log 2>&1", "git push origin :main",
                    "git push --follow-tags", "pnpm -r publish", "(cd a; git push origin main)", "git commit -anm x", "git commit -m $'it\\'s ok' && git push --no-verify", "git commit -m \"$(cat <<'E'\n别 \"乱\" 推，it's\nE\n)\" --no-verify"):
            self.assertEqual(self.bash(bad)[0], 2, bad)
        for ok in ("git push -u origin fix/main-menu", "git push origin feature", "ls", "git commit -m 'explain force push'",
                   "git log main", "./dev check", "grep -rn KIT_ALLOW_MAIN docs", "cat > a.md <<'E'\nKIT_ALLOW_MAIN=1 git push\nE",
                   "git commit -F - <<'E'\n不要 git push origin main\nE", "git push -u origin feature\nls", "git push origin x # main",
                   "gh api repos/a/b/releases", "gh api repos/a/b/pulls/3", "ls # 先检查; git push origin main 由人来做",
                   "git commit -m \"$(cat <<'E'\n别 \"乱\" 推，it's\ngit push origin main\nE\n)\"", "echo 'a\ngit push --force\nb'", "echo a#b",
                   "git push -u origin x 2>&1 | tail -3", "git config core.hooksPath", "npm run publish-docs", "echo $((1 << 3))\nls", "bash x.sh",
                   "git commit -m note", "git commit -am 'x -n --no-verify'", "git log --format='%h' > main"):
            self.assertEqual(self.bash(ok)[0], 0, ok)

    def test_a_broken_kit_json_does_not_switch_the_hook_off(self):
        self.commit()
        self.write("kit.json", "{改到一半")
        self.assertEqual(self.bash("git push origin main")[0], 2)
        self.assertIn('"ask"', self.hook({"hook_event_name": "PreToolUse", "tool_name": "Edit", "tool_input": {"file_path": self.root + "/kit/util.py"}})[1])
        self.assertEqual(self.hook({"hook_event_name": "PreToolUse", "tool_name": "Edit", "tool_input": {"file_path": self.root + "/src/a.py"}}), (0, ""))
        self.assertIn("kit.json", self.hook({"hook_event_name": "Stop"})[1])
        self.write("kit/util.py", "def 改到一半(")
        self.assertEqual(self.bash("git push origin main")[0], 2)

    def test_github_tools_cannot_merge_or_write_main(self):
        self.commit()
        ev = lambda name, **inp: self.hook({"hook_event_name": "PreToolUse", "tool_name": "mcp__github__" + name, "tool_input": inp})[0]
        self.assertEqual([ev("merge_pull_request"), ev("push_files", branch="main"), ev("create_or_update_file")], [2, 2, 2])
        self.assertEqual([ev("push_files", branch="feature"), ev("get_file_contents")], [0, 0])

    def test_every_hook_is_registered(self):
        """脚本再对，没挂上也等于没有。看 git 里那份：本机工作区可以有自己的改法，交出去的不行。"""
        top = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        text = util.git(top, "show", ":.claude/settings.json", check=False) or util.read(top, ".claude/settings.json")
        hooks = json.loads(text)["hooks"]
        said = lambda event, tool: "".join(h["command"] for e in hooks[event] if re.fullmatch(e.get("matcher", ".*"), tool) for h in e["hooks"])
        self.assertIn("dev session", said("SessionStart", ""))
        for tool in ("Bash", "Edit", "Write", "NotebookEdit", "mcp__github__merge_pull_request", "mcp__x__push_files"):
            self.assertIn("gate.py", said("PreToolUse", tool), tool)
        self.assertIn("gate.py", said("Stop", ""))

    def test_protected_edit_asks(self):
        self.commit()
        ev = lambda p: self.hook({"hook_event_name": "PreToolUse", "tool_name": "Edit", "tool_input": {"file_path": os.path.join(self.root, p)}})
        self.assertIn('"ask"', ev("kit/guards.py")[1])
        self.assertEqual(ev("src/a.py"), (0, ""))

    def test_stop_blocks_once_without_evidence(self):
        self.edit("kit.json", '"commands": []', '"commands": [{"name": "t", "run": "true"}]')
        self.commit()
        self.assertEqual(self.hook({"hook_event_name": "Stop"}), (0, ""))
        self.write("backend/a.py", "x = 1\n")
        self.assertIn('"block"', self.hook({"hook_event_name": "Stop"})[1])
        self.assertEqual(self.hook({"hook_event_name": "Stop", "stop_hook_active": True}), (0, ""))
        self.assertEqual(self.dev("check")[0], 0)
        self.assertEqual(self.hook({"hook_event_name": "Stop"}), (0, ""))


class Init(Template):
    def test_first_day(self):
        """README 的手动开始照做一遍：从模版来的提交已经在远端，改名、填边界和命令、写第一段代码、推主分支。"""
        self.write("research/magpie/x.md", "x")
        self.write("experiments/mine.py", "用户自己的\n")
        self.write("changes/2026-01-01-old.md", "---\nid: 2026-01-01-old\n---\n")
        self.commit("Initial commit")
        self.git("push", "-q", "--no-verify", "origin", "main")
        before = self.git("rev-parse", "HEAD").stdout.strip()
        code, out = self.dev("init", "--name", "我的项目")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, "删掉.*changes/2026-01-01-old.md.*experiments/README.md")
        for gone in ("research", "experiments/README.md", "changes/2026-01-01-old.md"):
            self.assertFalse(os.path.exists(os.path.join(self.root, gone)), gone)
        self.assertTrue(os.path.exists(self.root + "/experiments/mine.py"))
        self.assertTrue(util.is_code("experiments/mine.py", util.config(self.root)), "模版的目录删了，忽略规则也要跟着走")
        os.remove(self.root + "/experiments/mine.py")
        self.assertIn('"project": "我的项目"', self.read("kit.json"))
        self.assertEqual(self.dev("init", "--name", "又来")[0], 2)  # 第二次会覆盖 README，要拒绝
        cfg = util.config(self.root)
        got = guards.run_all(self.root, cfg, guards.context(self.root, cfg, "merge"))
        self.assertEqual({k: v for k, v in got.items() if v != ([], [])}, {}, "刚初始化就有红或提醒")
        self.write("backend/a.py", "x = 1\n" * 5)
        out = self.dev("check", "--gate")[1]
        self.assertIn("commands 是空的", out)
        self.assertIn("还有“待填”", out)
        for p in ("product/CHARTER.md", "README.md"):
            self.assertIn(p + " 还有“待填”", out)
            self.write(p, self.read(p).replace("待填", "定了"))
        self.edit("kit.json", '"commands": []', '"commands": [{"name": "t", "run": "true"}]')
        self.assertEqual([x for x in os.listdir(self.root + "/changes") if x.startswith("2")], [])  # 1 级不记账，没有要人补的
        self.commit()
        p = self.git("push", "origin", "main", ok=False, KIT_ALLOW_MAIN="1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        code, out = self.dev("check", "--gate", "--force", KIT_BASE=before)  # CI 里那次
        self.assertEqual(code, 0, out)

    def test_first_screen_talks_about_your_project_not_the_template(self):
        """刚建好的仓库，会话开场只说接下来做什么；模版自己的阶段和欠账跟新用户无关。"""
        self.write("changes/2026-01-01-old.md", "---\nid: 2026-01-01-old\nrisk: high\n---\n")
        self.commit("Initial commit")
        self.git("push", "-q", "--no-verify", "origin", "main")
        out = self.dev("session")[1]
        self.assertIn("kickoff", out)
        self.assertNotIn("阶段：", out)
        self.assertNotIn("human_note", out)
        self.dev("init", "--name", "x")
        self.assertIn("阶段：1", self.dev("status")[1])
        self.assertEqual([x for x in self.dev("check")[1].splitlines() if x.startswith("✓")], ["✓ 守卫：13 项没有问题"])
        self.assertIn("还没有可跑的测试", self.dev("status")[1])  # 不能让人反复去跑 check

    def test_changing_the_template_itself_shows_its_stage(self):
        self.commit("Initial commit")
        self.git("push", "-q", "--no-verify", "origin", "main")
        self.git("checkout", "-q", "-b", "x")
        self.edit("kit.json", '"stage": 3', '"stage": 1')  # 调低它也还是按原来的级别查
        self.assertIn("阶段 3", self.dev("status")[1])

    def test_the_real_config_knows_when_a_test_did_not_even_start(self):
        """这些输出都是真跑出来的。认不出来，就会把“跑不起来”当成“测试抓住了缺陷”。"""
        rp = util.config(self.root)["redproof"]
        judged = lambda out: redproof.judge(self.tmp, "printf %%s %s; exit 1" % shlex.quote(out), rp, None)
        for out in ("python3: can't open file '/x/smoke.py': [Errno 2] No such file or directory", "/usr/bin/python3: No module named smoke",
                    "!!! Interrupted: 1 error during collection !!!", "ERROR: found no collectors for /x/t/test_cart.py::test_a",
                    'error Command "nope" not found.', ' ERR_PNPM_NO_SCRIPT  Missing script: nope', 'npm error Missing script: "nope"',
                    "ImportError: Failed to import test module: test_cart", "  ● Test suite failed to run", "error: Failed to spawn: `pytest`",
                    "\x1b[1;35mImportError\x1b[0m: \x1b[35mcannot import name 'total2' from 'cart'\x1b[0m",  # 设了 FORCE_COLOR，或在 CI 里
                    " ❯ test/a.test.ts (0 test)\n⎯⎯ Failed Suites 1 ⎯⎯\nTypeError: Cannot read properties of undefined (reading 'max')\n      Tests  3 passed (3)",
                    "⎯⎯ Failed Suites 1 ⎯⎯\nError: Transform failed with 1 error:\n Test Files  1 failed (1)\n      Tests  no tests"):  # verbose、dot 报告器
            self.assertEqual(judged(out)[0], False, out)
        for out in ("AssertionError: ConfigLoadError not raised", "expected CsvImportError, got None", "want QuerySyntaxError", "Error: Failed to spawn worker 3",
                    " ❯ test/a.test.ts (2 tests | 2 skipped) 3ms\n⎯⎯ Failed Suites 1 ⎯⎯\nError: boom\n      Tests  2 skipped (2)",  # beforeAll 里抓住的
                    "\x1b[31mAssertionError\x1b[0m: 3 != 1", "AssertionError: 3 != 1", "FAILED t/test_cart.py::test_none - TypeError: unsupported operand", "--- FAIL: TestNil (0.00s)"):
            self.assertEqual(judged(out)[0], True, out)

    def test_readme_quick_start_works_word_for_word(self):
        self.commit("Initial commit")
        self.git("push", "-q", "--no-verify", "origin", "main")
        block = re.search(r"自己动手</summary>\n\n```\n(.*?)```", self.read("README.md"), re.S).group(1)
        first, check, push = block.strip().split("\n\n")
        example = "\n".join(re.findall(r'(?m)^#    (".*)$', check))  # 注释里的 install 和 commands，照抄进 kit.json 要认得

        def run(text):
            p = subprocess.run(["bash", "-e", "-c", text], cwd=self.root, env=ENV, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        run(first)
        text = re.sub(r'(?m)^  "(install|commands)": .*\n', "", self.read("kit.json"))
        self.write("kit.json", text.replace("{", "{" + example, 1))
        self.assertEqual((util.config(self.root)["install"], util.config(self.root)["commands"][0]["run"]), ("npm ci", "npm test"))
        for old, new in (("npm ci", "true"), ("npm test", "python3 -B -m unittest discover -s tests")):  # 自测不联网，也不要求装了 npm
            self.edit("kit.json", old, new)
        for p in ("product/CHARTER.md", "README.md"):
            self.write(p, self.read(p).replace("待填", "定了"))
        self.write("src/cart.py", GOOD)
        self.write("tests/test_cart.py", TEST)
        run(check)
        run(push)
        self.assertEqual(self.git("rev-parse", "HEAD").stdout, self.git("rev-parse", "origin/main").stdout)

    def test_init_at_stage_2_leaves_the_approval_to_a_person(self):
        self.commit()
        self.git("push", "-q", "--no-verify", "origin", "main")
        self.assertEqual(self.dev("init", "--name", "x", "--stage", "2")[0], 0)
        self.assertIn('"stage": 2', self.read("kit.json"))
        rec = [x for x in os.listdir(self.root + "/changes") if x.endswith("-init.md")][0]
        self.commit()
        self.assertIn("需要 approval", self.dev("check", "--gate")[1])
        self.write("changes/" + rec, re.sub(r"(?m)^approval:.*$", "approval: 我", self.read("changes/" + rec)))
        code, out = self.dev("check", "--gate")
        self.assertEqual(code, 0, out)

    def test_init_refuses_to_run_over_someone_elses_project(self):
        self.commit()
        self.write("notes.txt", "没提交的\n")
        self.assertIn("先提交", self.dev("init", "--name", "x")[1])
        self.write("README.md", "# 我自己的项目\n")
        self.commit()
        code, out = self.dev("init", "--name", "x")
        self.assertEqual((code, self.read("README.md")), (2, "# 我自己的项目\n"), out)
        self.assertIn("已有的项目", out)
        self.assertTrue(os.path.exists(self.root + "/experiments/README.md"))

    def test_default_globs_fit_common_layouts(self):
        self.commit("init")
        cfg, text, want = util.config(self.root), "x\n" * 40, "没有改动记录"
        for p in ("backend/a.py", "main.go", "packages/x/src/a.ts", "crates/x/lib.rs", "App.tsx", "Makefile", "src/redis-lock.ts"):
            self.write(p, text)
            self.assertIn(want, self.dev("check")[1], p)
            os.remove(os.path.join(self.root, p))
        for p in ("test/cart.js", "src/__tests__/a.tsx", "src/test/java/AppTest.java", "a/b_test.go", "spec/a_spec.rb", "tests/a.rs", "e2e/a.ts"):
            self.assertTrue(util.match(p, cfg["test_globs"]), p)
        for p in ("notes.md", "uv.lock", "package-lock.json", "go.sum", "test/cart.js"):
            self.write(p, text)
        self.assertNotIn(want, self.dev("check")[1])

    def test_adopt_into_an_existing_repo(self):
        """docs/scaling.md 说的接入办法：除 README、research、experiments 之外都复制过去，检查要能跑，并且是绿的。"""
        old = os.path.join(self.tmp, "old")
        shutil.copytree(self.root, old, symlinks=True, ignore=shutil.ignore_patterns(".git", "research", "experiments", "README.md"))
        for p in ("contracts", "docs/system", "docs/decisions", "lessons", "loops"):
            shutil.copy2(os.path.join(self.root, p, "README.md"), os.path.join(old, p, "README.md"))
        self.root = old
        self.write("README.md", "# 已有的项目\n")
        self.write("services/a.py", "x = 1\n" * 50)
        self.git("init", "-q", "-b", "main")
        self.commit()
        code, out = self.dev("check")
        self.assertEqual(code, 0, out)
