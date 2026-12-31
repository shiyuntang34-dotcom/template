#!/usr/bin/env python3
"""Claude Code 钩子：把“别这么做”变成当场拦下。

它防的是手滑，不防蓄意绕过。真正的墙是 pre-push、CI 和 GitHub 分支保护，它们对任何工具都生效。
钩子自己报错时 Claude Code 会放行，所以拦命令这一段不依赖 kit/，kit.json 改坏了也照样拦。
"""
import json
import os
import re
import sys

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "export"}
WRAPPERS = {"timeout": "ks", "sudo": "ugp", "nice": "n", "env": "uC", "xargs": "nIPL", "nohup": "", "time": "", "exec": "", "command": ""}  # 命令 -> 带值的短选项
PROTECTED = [".github/**", ".githooks/**", ".claude/settings.json", ".claude/hooks/**", "kit/**", "kit.json", "dev", "product/CHARTER.md"]  # kit.json 读不出来时用
RELEASE = "合并和发布由人点头，不由会话决定"
TAG = "打发布标签由人来做"


def commands(text):
    """把一段 shell 拆成一条条命令，每条是一列词。换行、; 和 && 都是分隔；注释和 heredoc 正文是数据，不算命令。

    自己扫引号而不用 shlex：会话里的命令多半是多行的，提交信息里一个撇号就会让 shlex 放弃，后面的全漏掉。"""
    out, stack, ends, words, word, quoted, i = [], [], [], [], None, False, 0

    def cut():
        nonlocal words, word
        if word is not None:
            words.append(word)
        if words:
            out.append(words)
        words, word = [], None

    while i < len(text):
        c, two = text[i], text[i:i + 2]
        if c == "\\":
            word = word if two == "\\\n" else (word or "") + two[1:]
            i += 2
        elif two == "$'" and not quoted:  # $'…' 里可以写 \'
            m = re.compile(r"\$'((?:\\.|[^'\\])*)'?", re.S).match(text, i)
            word, i = (word or "") + m.group(1), m.end()
        elif c == "'" and not quoted:
            j = text.find("'", i + 1)
            j = len(text) if j < 0 else j
            word, i = (word or "") + text[i + 1:j], j + 1
        elif c == '"':
            word, quoted, i = word or "", not quoted, i + 1
        elif two == "$(" or (c == "`" and not (stack and stack[-1] and stack[-1][3] == "`")):  # 命令替换：里面也是命令，双引号里也算
            stack.append((words, word or "", quoted, c))
            words, word, quoted, i = [], None, False, i + (2 if c == "$" else 1)
        elif quoted:
            word, i = (word or "") + c, i + 1
        elif c in ")`":
            cut()
            back = stack.pop() if stack else None
            if back:
                words, word, quoted, _ = back
            i += 1
        elif c == "(":
            cut()
            stack.append(None)
            i += 1
        elif c == "#" and word is None:
            i = text.find("\n", i) if "\n" in text[i:] else len(text)
        elif c == "\n":
            cut()
            i += 1
            while ends:
                doc = ends.pop(0).search(text, i)
                i = doc.end() if doc else i
        elif c in "<>" or two == "&>":
            doc = re.compile(r"<<-?[ \t]*\\?(['\"]?)([A-Za-z_]\w*)\1").match(text, i) if text[i:i + 3] != "<<<" else None
            end = re.compile(r"(?m)^[ \t]*%s[ \t]*$" % doc.group(2)) if doc else None
            if end and "\n" in text[i:] and end.search(text, text.index("\n", i) + 1):
                ends.append(end)
                i = doc.end()
            else:  # 重定向：去哪不重要，连目标一起跳过
                i = re.compile(r"&?[<>]+[&|]?[ \t]*[^\s;&|()'\"<>`$]*").match(text, i).end()
            if word is not None and not word.isdigit():
                words.append(word)
            word = None
        elif c in ";&|":
            cut()
            i += 1
        elif c.isspace():
            if word is not None:
                words.append(word)
            word, i = None, i + 1
        else:
            word, i = (word or "") + c, i + 1
    cut()
    while stack:  # 括号或引号没写完
        back = stack.pop()
        if back:
            words, word = back[0], back[1]
            cut()
    return out


def bare(w):
    """去掉挡在真正命令前面的词：do、then、VAR=1、timeout 300、sudo -E ……"""
    while w and not w[0].startswith("KIT_ALLOW_MAIN="):
        if w[0] in KEYWORDS or re.match(r"\w+=", w[0]):
            w = w[1:]
        elif w[0] in WRAPPERS:
            name, w = w[0], w[1:]
            while w and w[0].startswith("-"):
                w = w[2:] if len(w[0]) == 2 and w[0][1] in WRAPPERS[name] else w[1:]
            w = w[1:] if name == "timeout" else w
        else:
            break
    return w


def bad_git(w, mains):
    while w and w[0].startswith("-"):  # git 自己的选项，在子命令前面
        if w[0] == "-c" and w[1:] and w[1].lower().startswith("core.hookspath"):
            return "不改钩子路径；启用门禁用 ./dev setup"
        w = w[2:] if w[0] in ("-C", "-c", "--git-dir", "--work-tree") else w[1:]
    sub, args = w[0] if w else "", w[1:]
    plain = [a for a in args if not a.startswith("-")]
    if sub == "push":
        if "--no-verify" in args:
            return "不跳过推送门禁；它红了就修，修不了就说明原因"
        if any(a.startswith(("--force", "+")) or a == "--mirror" or re.fullmatch(r"-[a-z]*f[a-z]*", a) for a in args):
            return "不强推：别人的提交可能在上面"
        if any(a in ("--tags", "--follow-tags") or re.fullmatch(r"(refs/tags/)?v\d\S*", a) for a in args):
            return TAG
        if "--all" in args or "--branches" in args:
            return "一次推所有分支会把主分支带上，只推这次的分支"
        if any(a.split(":")[-1].replace("refs/heads/", "") in mains for a in plain):
            return "不直接推主分支，走 PR"
    if sub in ("commit", "merge") and ("--no-verify" in args or sub == "commit" and any(re.fullmatch(r"-[aeqsv]*n[aeqsvm]*", a) for a in args)):
        return "不跳过提交钩子"
    if sub == "config":
        at = [n for n, a in enumerate(plain) if a.lower() == "core.hookspath"]
        if at and (len(plain) > at[0] + 1 or "unset" in plain or any(a.startswith("--unset") for a in args)):
            return "不改钩子路径；启用门禁用 ./dev setup"
    return None


def bad_command(text, mains):
    """-> 拒绝理由，或 None"""
    for w in map(bare, commands(text)):
        if not w:
            continue
        if w[0].startswith("KIT_ALLOW_MAIN="):
            return "KIT_ALLOW_MAIN 只给人在初始化仓库时用"
        tool, s = os.path.basename(w[0]), " ".join(w[1:])
        plain, why = [a for a in w[1:] if not a.startswith("-")], None
        if tool == "git":
            why = bad_git(w[1:], mains)
        elif tool in ("bash", "sh", "zsh", "eval"):  # bash -c "…" 里面还是命令
            at = [n for n, a in enumerate(w) if re.fullmatch(r"-\w*c", a)]
            why = bad_command(s if tool == "eval" else w[at[0] + 1] if at and len(w) > at[0] + 1 else "", mains)
        elif tool in ("npm", "pnpm", "yarn", "cargo", "uv", "poetry") and (plain[:1] == ["publish"] or plain[:2] == ["npm", "publish"]):
            why = RELEASE
        elif re.match(r"twine upload\b|gh pr merge\b|gh release (create|edit|delete|upload)\b", tool + " " + " ".join(plain)):
            why = RELEASE
        elif tool == "gh" and plain[:1] == ["api"] and re.search(r"/pulls/\d+/(merge|ccr/auto_merge)\b|/releases\b", s) and re.search(
                r"(-X|--method)[ =]?(PUT|POST|PATCH|DELETE)\b|(^|\s)(-f|-F|--field|--raw-field|--input)\b", s):
            why = RELEASE
        if why:
            return why
    return None


def bad_tool(name, inp, mains):
    """GitHub 的 MCP 工具不经过 git，pre-push 看不见它们。"""
    if re.search(r"__(merge_pull_request|enable_pr_auto_merge)$", name):
        return RELEASE
    if re.search(r"__(push_files|create_or_update_file|delete_file)$", name) and (inp.get("branch") or mains[0]) in mains:
        return "不直接写主分支：给 branch 传这次的分支，走 PR"
    return None


def main_branches():
    try:
        with open(os.path.join(ROOT, "kit.json"), encoding="utf-8") as f:
            return json.load(f)["main_branches"] or ["main", "master"]
    except (OSError, ValueError, KeyError, TypeError):
        return ["main", "master"]


def main():
    ev = json.load(sys.stdin)
    name, inp = ev.get("tool_name") or "", ev.get("tool_input") or {}
    if ev.get("hook_event_name") == "PreToolUse" and (name == "Bash" or name.startswith("mcp__")):
        why = bad_command(inp.get("command", ""), main_branches()) if name == "Bash" else bad_tool(name, inp, main_branches())
        if why:
            print(why, file=sys.stderr)
        return 2 if why else 0

    from kit import evidence, util
    try:
        cfg, broken = util.config(ROOT), ""
    except (util.KitError, OSError) as e:
        cfg, broken = {"protected": PROTECTED}, str(e)
    if ev.get("hook_event_name") == "PreToolUse":
        path = inp.get("file_path") or inp.get("notebook_path") or ""
        rel = os.path.relpath(os.path.join(ROOT, path), ROOT)
        if path and not rel.startswith("..") and util.match(rel, cfg["protected"]):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "ask",
                "permissionDecisionReason": "%s 是受保护文件（门禁、CI 或产品边界），需要你同意，并在改动记录的 approval 里写明" % rel}}, ensure_ascii=False))
    if ev.get("hook_event_name") == "Stop" and not ev.get("stop_hook_active"):
        why = broken and "%s。它修好之前，所有检查都跑不了" % broken
        if not why:
            paths = util.changed(ROOT, util.base_commit(ROOT, cfg))
            code, want = [p for p in paths if util.is_code(p, cfg)], util.commands(cfg, paths)
            if code and want and not evidence.covers(evidence.load(ROOT, evidence.key_worktree(ROOT, cfg)), want):
                why = ("改了 %s 等 %d 个代码文件，但当前这棵树没有通过的检查记录。跑 ./dev check；如果确实不该跑或跑不了，"
                       "就在回复里明确写出哪些没验证、为什么，然后结束。" % (code[0], len(code)))
        if why:
            print(json.dumps({"decision": "block", "reason": why}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
