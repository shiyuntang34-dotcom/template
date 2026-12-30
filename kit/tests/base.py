"""测试用的临时项目：从本仓库复制一份，git init，远端是本地裸仓库。不碰真仓库，不联网。"""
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


class Project(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="kit-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "proj")
        for p in util.files(ROOT):
            if p.startswith(("research/", "changes/2")):
                continue
            dst = os.path.join(self.root, p)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(ROOT, p), dst, follow_symlinks=False)
        self.drop_research_links()
        self.git("init", "-q", "-b", "main")
        self.git("init", "-q", "--bare", os.path.join(self.tmp, "remote.git"))
        self.git("remote", "add", "origin", os.path.join(self.tmp, "remote.git"))
        self.git("config", "core.hooksPath", ".githooks")

    def drop_research_links(self):
        """真实项目会 init --drop-research；README 随之重写。"""
        self.write("README.md", "# t\n")

    def git(self, *a, ok=True, **env):
        p = subprocess.run(["git", *a], cwd=self.root, env=dict(ENV, **env), capture_output=True, text=True)
        if ok and p.returncode:
            raise AssertionError("git %s\n%s%s" % (a, p.stdout, p.stderr))
        return p

    def dev(self, *a, **env):
        p = subprocess.run(["./dev", *a], cwd=self.root, env=dict(ENV, **env), capture_output=True, text=True)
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
