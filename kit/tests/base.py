"""测试用的临时项目。不碰真仓库，不联网，远端是本地裸仓库。

只从本仓库拿门禁本身（dev、kit、钩子）；其余内容写死在这里，
这样你改了 kit.json、文档、教训或工作流之后，自测仍然只测门禁。
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from kit import util

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "KIT_"))}
ENV.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
KIT = ("dev", "kit/", ".githooks/", ".claude/hooks/", "changes/_template.md", "lessons/_template.md")
IS_TEMPLATE = util.config(ROOT)["project"] == "template"  # 只对模版本身有意义的用例看它

CONFIG = {
    "project": "fixture", "base": "origin/main", "main_branches": ["main", "master"], "commands": [],
    "code_globs": ["**"], "not_code_globs": ["**/*.md"], "test_globs": ["**/test_*.*", "**/tests/**"],
    "evidence_ignores": ["changes/**", "lessons/**"],
    "protected": [".github/**", "kit/**", "kit.json"],
    "budgets": {"always_loaded_bytes": 16000, "system_doc_bytes": 24000, "context_bytes": 40000},
    "change_record": {"min_changed_lines": 20}, "lessons": {"promote_after_days": 3, "overdue_days": 14},
    "redproof": {"timeout_seconds": 60, "dep_dirs": ["node_modules", ".venv"],"invalid_red": ["SyntaxError", "ImportError", "ModuleNotFoundError", "Ran 0 tests"]},
}
SKILL = "---\nname: demo\ndescription: 演示\n---\n做事\n"
FILES = {
    "kit.json": json.dumps(CONFIG, ensure_ascii=False, indent=2) + "\n",
    ".gitignore": ".evidence/\n__pycache__/\nnode_modules/\n.venv/\n",
    "product/CHARTER.md": "# 边界\n\n不做多人协作\n", "README.md": "# t\n", "AGENTS.md": "# 入口\n", "CLAUDE.md": "@AGENTS.md\n",
    "docs/standards.md": "| S-01 | 修复要有红证明 | `kit:change-records` |\n",
    "docs/system/core.md": "---\nowner: a\npaths: [src/**]\nverified: 2026-01-01\n---\n| INV-01 | 合计不为负 | 人工判断 |\n",
    "docs/decisions/0001-x.md": "---\nstatus: active\ndate: 2026-01-01\ndecided_by: a\napplies_to: [src/**]\n---\n",
    "contracts/registry.json": '{"contracts": []}\n',
    ".agents/skills/demo/SKILL.md": SKILL, ".claude/skills/demo/SKILL.md": SKILL, ".agents/skills/review/SKILL.md": SKILL.replace("demo", "review"),
    ".claude/skills/review/SKILL.md": SKILL.replace("demo", "review"),
    "loops/hygiene.md": "---\nstatus: off\ntrigger: 每天\nbudget: 一个 PR\nstop: 没人看\nmay: [读]\nmust_not: [发布]\n---\n",
    "lessons/L-0001-ci.md": "---\nid: L-0001\nrule: 按提交分组\nstatus: guarded\nseverity: normal\napplies_to: [.github/workflows/**]\n"
                            "seen: [2026-01-01]\nguard: kit:workflows\nguard_since: 2026-01-02\nevidence: x\n---\n",
    ".github/workflows/gate.yml": "on:\n  push:\n    branches: [main]\npermissions:\n  contents: read\nconcurrency:\n"
                                  "  group: g-${{ github.sha }}\njobs:\n  gate:\n    steps:\n      - run: ./dev check\n",
}


class Project(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="kit-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "proj")
        self.fill()
        self.git("init", "-q", "-b", "main")
        self.git("init", "-q", "--bare", os.path.join(self.tmp, "remote.git"))
        self.git("remote", "add", "origin", os.path.join(self.tmp, "remote.git"))
        self.git("config", "core.hooksPath", ".githooks")

    def fill(self):
        self.copy(lambda p: p.startswith(KIT))
        for p, text in FILES.items():
            self.write(p, text)

    def copy(self, want):
        for p in util.files(ROOT):
            if want(p):
                dst = os.path.join(self.root, p)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(os.path.join(ROOT, p), dst, follow_symlinks=False)

    def git(self, *a, ok=True, **env):
        p = subprocess.run(["git", *a], cwd=self.root, env=dict(ENV, **env), capture_output=True, text=True)
        if ok and p.returncode:
            raise AssertionError("git %s\n%s%s" % (a, p.stdout, p.stderr))
        return p

    def dev(self, *a, **env):
        p = subprocess.run(["./dev", *a], cwd=self.root, env=dict(ENV, **env), capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def hook(self, event):
        p = subprocess.run(["python3", ".claude/hooks/gate.py"], cwd=self.root, input=json.dumps(event), text=True,
                           capture_output=True, env=dict(ENV, CLAUDE_PROJECT_DIR=self.root))
        return p.returncode, p.stdout + p.stderr

    def read(self, p):
        return util.read(self.root, p)

    def write(self, p, text):
        full = os.path.join(self.root, p)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def edit(self, p, old, new):
        text = self.read(p)
        self.assertIn(old, text, p)
        self.write(p, text.replace(old, new, 1))

    def commit(self, msg="x"):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", msg)


@unittest.skipUnless(IS_TEMPLATE, "只在模版仓库里跑")
class Template(Project):
    """整个模版的真实内容，用来检查 README 和文档里的用法说得对不对。"""

    def fill(self):
        self.copy(lambda p: not p.startswith("changes/2"))
