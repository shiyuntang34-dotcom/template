"""端到端：在临时项目里走一遍真实流程，每个该拦的地方都要真的拦住。"""
import json
import os
import re
import shutil
import subprocess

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

    def test_push_to_main_is_refused(self):
        self.fix()
        self.commit()
        self.assertBlocked(self.push("fix:main"), "不直接推")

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
        self.assertBlocked(self.push(), "重新评审")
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

    def test_context_routes_by_path(self):
        out = self.dev("context", ".github/workflows/gate.yml")[1]
        self.assertIn("已由守卫强制", out)
        self.assertNotIn("L-", self.dev("context", "不相关/的文件.txt")[1])


class ClaudeHooks(Project):
    def hook(self, event):
        p = subprocess.run(["python3", ".claude/hooks/gate.py"], cwd=self.root, input=json.dumps(event), text=True,
                           capture_output=True, env=dict(ENV, CLAUDE_PROJECT_DIR=self.root))
        return p.returncode, p.stdout + p.stderr

    def bash(self, cmd):
        return self.hook({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}})

    def test_bash(self):
        self.commit()
        for bad in ("git push origin main", "git push origin HEAD:main", "git push --force", "git push -f origin x",
                    "git commit --no-verify -m x", "cd a && git push --no-verify", "KIT_ALLOW_MAIN=1 git push",
                    "gh pr merge 3 --squash", "npm publish", "git push origin v1.2.3 --tags", "git config core.hooksPath x"):
            self.assertEqual(self.bash(bad)[0], 2, bad)
        for ok in ("git push -u origin fix/main-menu", "git push origin feature", "ls", "git commit -m 'explain force push'",
                   "git log main", "./dev check"):
            self.assertEqual(self.bash(ok)[0], 0, ok)

    def test_protected_edit_asks(self):
        self.commit()
        ev = lambda p: self.hook({"hook_event_name": "PreToolUse", "tool_name": "Edit", "tool_input": {"file_path": os.path.join(self.root, p)}})
        self.assertIn('"ask"', ev("kit/guards.py")[1])
        self.assertEqual(ev("src/a.py"), (0, ""))

    def test_stop_blocks_once_without_evidence(self):
        self.edit("kit.json", '"commands": []', '"commands": [{"name": "t", "run": "true"}]')
        self.commit()
        self.assertEqual(self.hook({"hook_event_name": "Stop"}), (0, ""))
        self.write("src/a.py", "x = 1\n")
        self.assertIn('"block"', self.hook({"hook_event_name": "Stop"})[1])
        self.assertEqual(self.hook({"hook_event_name": "Stop", "stop_hook_active": True}), (0, ""))
        self.assertEqual(self.dev("check")[0], 0)
        self.assertEqual(self.hook({"hook_event_name": "Stop"}), (0, ""))


class Init(Template):
    def test_first_day(self):
        """README 的“十分钟开始”照做一遍：从模版来的提交已经在远端，改名、填命令、推主分支。"""
        self.write("research/x.md", "x")
        self.commit("Initial commit")
        self.git("push", "-q", "--no-verify", "origin", "main")
        before = self.git("rev-parse", "HEAD").stdout.strip()
        code, out = self.dev("init", "--name", "我的项目", "--drop-research")
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(self.root + "/research"))
        self.assertIn('"project": "我的项目"', self.read("kit.json"))
        self.edit("product/CHARTER.md", "## 明确不做", "## 明确不做\n\n- 不做多人协作")
        self.edit("kit.json", '"commands": []', '"commands": [{"name": "t", "run": "true"}]')
        self.commit()
        p = self.git("push", "origin", "main", ok=False, KIT_ALLOW_MAIN="1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        code, out = self.dev("check", "--gate", "--force", KIT_BASE=before)  # CI 里那次
        self.assertEqual(code, 0, out)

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
