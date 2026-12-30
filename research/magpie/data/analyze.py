#!/usr/bin/env python3
"""从 Magpie 的 git 历史重算报告里用到的数。只读 git，不执行 Magpie 的任何代码。

  git clone https://github.com/yetone/magpie /tmp/magpie
  python3 -I analyze.py /tmp/magpie          # 在本目录写出 *.csv，约一分钟

按关键词数提交正文，口径都写在代码里。它们说明“记录里怎么写”，不说明“实际做得怎样”。
"""
import collections
import csv
import datetime as D
import os
import re
import subprocess
import sys

REPO, HERE = sys.argv[1], os.path.dirname(os.path.abspath(__file__))
HEAD = "74cf6e77920ae8830dfd1eb01d990ccf852ec7c6"
TZ = D.timezone(D.timedelta(hours=8))


def git(*a):
    return subprocess.run(["git", "-C", REPO, *a], check=True, capture_output=True).stdout.decode("utf-8", "replace")


def out(name, head, rows):
    with open(os.path.join(HERE, name), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(head)
        w.writerows(rows)


def day(t):
    return D.datetime.fromtimestamp(int(t), TZ)


commits = []
for r in git("log", "--format=%x1e%H%x1f%ct%x1f%an%x1f%s%x1f%b", HEAD).split("\x1e")[1:]:
    h, t, a, s, b = (r.rstrip("\n").split("\x1f") + [""] * 4)[:5]
    commits.append((h, day(t), a, s, b))
commits.sort(key=lambda c: c[1])

FIX = re.compile(r"\bfix(es|ed)?\b|修复|\bbug", re.I)
NOTRUN = re.compile(r"not (run|tried|tested)|wasn't (run|tried|tested)|isn't tried|没有?(测|跑|试)", re.I)
ORDER = re.compile(r"owner'?s? (?:standing )?(?:rule|order|ask|instruction)|the owner(?:'s)? (?:wants|asked|asks|said)", re.I)
TOPIC = re.compile(r"push|tag|wait|once|ship|behind", re.I)

weeks, days, orders = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter), []
for h, d, a, s, b in commits:
    full = re.sub(r"\s+", " ", s + " " + b)
    w, x = weeks[d.strftime("%G-W%V")], days[d.strftime("%Y-%m-%d")]
    for c in (w, x):
        c["n"] += 1
        c["fix_subject"] += bool(FIX.search(s))
        c["fix_message"] += bool(FIX.search(full))
        c["subject_chars"] += len(s)
        c["body_chars"] += len(b)
        c["has_body"] += len(b.strip()) > 80
        c["says_not_run"] += bool(NOTRUN.search(full))
    for m in ORDER.finditer(full):
        near = full[max(0, m.start() - 140):m.end() + 110]
        if re.search(r"suite|full", near, re.I) and TOPIC.search(near):
            orders.append((h, d.strftime("%Y-%m-%d %H:%M"), near.strip()))
            break

tags = collections.Counter(day(t).strftime("%Y-%m-%d") for t in git("for-each-ref", "--format=%(creatordate:unix)", "refs/tags/v*").split())


def rows(table, extra=None):
    for k in sorted(table):
        c = table[k]
        n = c["n"]
        yield ([k, n] + ([tags[k]] if extra else []) + ["%.1f" % (100 * c[f] / n) for f in ("fix_subject", "fix_message", "has_body", "says_not_run")]
               + [c["subject_chars"] // n, c["body_chars"] // n])


cols = ["fix_in_subject_pct", "fix_in_message_pct", "has_body_pct", "says_not_run_pct", "avg_subject_chars", "avg_body_chars"]
out("weekly.csv", ["week", "commits"] + cols, rows(weeks))
out("daily.csv", ["day", "commits", "tags"] + cols, rows(days, True))
out("owner_order_commits.csv", ["sha", "time_+0800", "quote"], orders)

grow = []
for at in ("2026-10-08", "2026-10-15", "2026-10-31", "2026-11-15", "2026-11-30", "2026-12-15", None):
    rev = git("rev-list", "-1", "--before=%sT00:00:00+0800" % at, HEAD).strip() if at else HEAD
    size, tests = collections.Counter(), 0
    for line in git("ls-tree", "-r", "-l", rev).splitlines():
        meta, path = line.split("\t", 1)
        n = meta.split()[3]
        n = 0 if n == "-" else int(n)
        for name, hit in (("LESSONS.md", path == "LESSONS.md"), ("code-standards.md", path == "docs/code-standards.md"),
                          ("subsystems", path.startswith("docs/subsystems/")),
                          ("go_test", path.endswith("_test.go")), ("go", path.endswith(".go") and not path.endswith("_test.go"))):
            size[name] += n if hit else 0
    p = subprocess.run(["git", "-C", REPO, "grep", "-c", "^func Test", rev, "--", "*_test.go"], capture_output=True, text=True).stdout
    tests = sum(int(x.rsplit(":", 1)[1]) for x in p.splitlines())
    grow.append([at or "HEAD", rev[:12], git("rev-list", "--count", rev).strip(), size["LESSONS.md"], size["code-standards.md"], size["subsystems"], size["go"], size["go_test"], tests])
out("growth.csv", ["before", "commit", "commits", "LESSONS_bytes", "standards_bytes", "subsystem_docs_bytes", "go_bytes", "go_test_bytes", "go_test_funcs"], grow)
print("提交 %d，标签 %d，引用“不等测试”口头指令的提交 %d" % (len(commits), sum(tags.values()), len(orders)))
