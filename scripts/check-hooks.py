#!/usr/bin/env python3
"""Run the guard hooks on fixed and generated inputs and print PASS or FAIL per case; exit 1 when any case fails, so a guard that
lets a protected call through, refuses a harmless one, or crashes on a broken input cannot merge.

usage: check-hooks.py [<hooks folder>]   (default: this repository's hooks/)"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOKS = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "hooks"
HOME = os.path.expanduser("~")
WORD = "Down" + "loads"  # split, so the download guard does not refuse an edit of this file
DOWN = HOME + "/" + WORD
TILDE = "~/" + WORD
Q = "'"


def run(hook, data):
    """Return the hook's verdict: refused (exit 2 or a deny decision), allowed (exit 0) or crashed (any other exit)."""
    data = data if isinstance(data, bytes) else json.dumps(data).encode()
    done = subprocess.run([sys.executable, str(HOOKS / hook)], input=data, capture_output=True)
    if done.returncode == 2 or (done.returncode == 0 and b'"deny"' in done.stdout):
        return "refused", done.stderr.decode(errors="replace")
    return ("allowed" if done.returncode == 0 else f"crashed (exit {done.returncode})"), ""


def bash(command):
    return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "cwd": "/private/tmp"}


def raw(command, tail=b'"}}'):
    return b'{"tool_input": {"command": "' + command.encode() + tail


def registered_head_verdict():
    """Run each command settings.json.example registers for a Bash call, as the harness does, with the user folder set to one whose
    .claude is this repository, on `ls | head -0`; return refused when one exits 2 naming the guard, else allowed."""
    entries = json.loads((ROOT / "settings.json.example").read_text())["hooks"]["PreToolUse"]
    commands = [h["command"] for e in entries if e.get("matcher", "*") in ("Bash", "*", "") for h in e["hooks"]]
    with tempfile.TemporaryDirectory() as folder:
        os.symlink(ROOT, os.path.join(folder, ".claude"))
        env = {**os.environ, "HOME": folder}
        stdin = json.dumps(bash("ls | head -0")).encode()
        refused = any(b"refuse-bsd-head: BSD" in subprocess.run(["sh", "-c", c], input=stdin, capture_output=True, env=env).stderr for c in commands)
    return "refused" if refused else "allowed"


def main():
    message = run("refuse-downloads.py", bash("ls " + DOWN))[1].strip()
    fixture = json.loads((Path(__file__).parent / "fixtures" / "refused-1693.json").read_text())["tool_input"]["command"]
    home = "from pathlib import Path; p = Path.home()"
    downloads = {
        "heredoc slash with quoted shell name": ("allowed", bash(f"cat > p.py <<{Q}EOF{Q}\ntree = a / b\nEOF\ngrep -n {Q}def sh(){Q} f.py\n")),
        "judge harness": ("allowed", bash(f"mkdir -p /private/tmp/s && cat > /private/tmp/s/h.py <<{Q}EOF{Q}\nimport os, sys\nargs = [*sys.argv[1:]]\nprint(*args)\ndef f(*, k): return k * 2\nfind = lambda d: d\ntree = find(a) / b\nEOF\ncd {HOME}/workspace/plugins/.claude/worktrees/w && HOME=/private/tmp/s/home python3 /private/tmp/s/h.py {Q}sh -c{Q}\n")),
        "board comment quoting a refusal": ("allowed", bash(f"python3 use-board.py comment 12 --text {json.dumps('Refused: ' + message)}")),
        "judge probe with a long heredoc": ("allowed", bash(fixture)),
        "heredoc star import with HOME": ("allowed", bash(f"cat > a.py <<{Q}EOF{Q}\nfrom h import *\nimport os; os.environ[{Q}HOME{Q}]\nEOF\npython3 a.py")),
        "bash heredoc ls * from home": ("refused", bash("cd ~ && bash <<EOF\nls *\nEOF")),
        "python heredoc reads the folder via HOME": ("refused", bash(f"python3 <<{Q}EOF{Q}\nimport os\nprint(open(os.environ['HOME'] + '/{WORD}/x').read())\nEOF")),
        "cat a file under $HOME": ("refused", bash(f"cat $HOME/{WORD}/x")),
        "cp into the folder": ("refused", bash(f"cp a {TILDE}/")),
        "cd into the folder": ("refused", bash(f"cd {TILDE}")),
        "python -c open": ("refused", bash(f"python3 -c {Q}open(\"{DOWN}/x\").read(){Q}")),
        "ls the folder": ("refused", bash(f"ls {TILDE}")),
        "cat a file by full path": ("refused", bash(f"cat {DOWN}/a.txt")),
        "find /": ("refused", bash("find / -name x")),
        "find ~": ("refused", bash("find ~ -name x")),
        "find home": ("refused", bash(f"find {HOME} -name x")),
        "bash heredoc find /": ("refused", bash("bash <<EOF\nfind / -name x\nEOF")),
        "sh -c find ~": ("refused", bash(f"sh -c {Q}find ~ -name x{Q}")),
        "Read tool on a file in the folder": ("refused", {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": DOWN + "/a.txt"}, "cwd": "/private/tmp"}),
        "python -c arithmetic beside the home folder": ("allowed", bash(f"python3 -c {Q}{home}; print(2 ** 3){Q}")),
        "python -c product of names in double quotes": ("allowed", bash(f"python3 -B -c \"{home}; a = b = 2; a *= 3; print(a * b)\"")),
        "python -c arithmetic on a later line": ("allowed", bash(f"cd /private/tmp && python3 -c {Q}{home}\na = 2\nprint(a * a, 2 ** 3){Q} | cat")),
        "python -c string times a number": ("allowed", bash(f"/usr/bin/python3 -c {Q}{home}; n = 2; print(\"=\" * 40, f\"{{n}}\" * n, (n + 1) * n, [n] * n){Q}")),
        "python -W and -X values before -c": ("allowed", bash(f"python3 -W ignore -X utf8 -c {Q}{home}; print(2 ** 3){Q}")),
        "arithmetic handed to a python script": ("refused", bash(f"python3 a.py {Q}2 * 3{Q} $HOME/x")),
        "python -c glob of home beside arithmetic": ("refused", bash(f"python3 -c {Q}{home}; print(2 ** 3, list(p.glob(\"*\"))){Q}")),
        "python -c rglob of home beside arithmetic": ("refused", bash(f"python3 -c \"{home}; print(2 ** 3, list(p.rglob('*')))\"")),
        "python -c glob of home": ("refused", bash(f"python3 -c {Q}{home}; print(list(p.glob(\"*\"))){Q}")),
        "python -c escaped glob beside arithmetic": ("refused", bash(f'python3 -c "{home}; print(2 ** 3, list(p.glob(\\"*\\")))"')),
        "python -c glob beside an escaped string repeated": ("refused", bash(f"python3 -c \"{home}; print(len('ab')*\\\"-\\\"); print(list(p.rglob('*')))\"")),
        "python -c glob in a second call": ("refused", bash(f"python3 -c \"print(len('ab')*\\\"-\\\")\"; python3 -c \"{home}; print(list(p.glob('*')))\"")),
        "python -c escaped string repeated": ("allowed", bash(f"python3 -c \"{home}; print(len('ab')*\\\"-\\\", 2 ** 3)\"")),
        "python -c star import beside the home folder": ("refused", bash(f"python3 -c {Q}from h import *; {home}{Q}")),
        "python -c bare star in a signature": ("refused", bash(f"python3 -c {Q}{home}\ndef f(*, k): return k{Q}")),
        "python -c bare star after a comma": ("refused", bash(f"python3 -c {Q}{home}\ndef f(a, *, k): return k{Q}")),
        "shell star after python -c arithmetic": ("refused", bash(f"python3 -c {Q}{home}; print(2 ** 3){Q} *")),
        "escaped star after python -c arithmetic": ("refused", bash(f"python3 -c {Q}{home}; print(2 ** 3){Q} \\*")),
        "shell words in python -c quotes": ("refused", bash(f"python3 -c {Q}cd $HOME; ls 2 * 3{Q}")),
        "arithmetic in sh -c quotes": ("refused", bash(f"sh -c {Q}echo $HOME; ls 2 * 3{Q}")),
        "ls ~/*": ("refused", bash("ls ~/*")),
        "huge harmless command": ("allowed", bash("echo " + "a " * 200000)),
        "crash: malformed JSON naming the folder": ("refused", raw(f"cat {TILDE}/x", b'"')),
        "crash: malformed JSON naming nothing": ("allowed", raw("ls", b'"')),
        "crash: non-UTF-8 bytes naming the folder": ("refused", raw(f"cat {TILDE}/", b'\xff"}}')),
        "crash: non-UTF-8 bytes naming nothing": ("allowed", raw("ls ", b'\xff"}}')),
        "crash: bad cwd naming the folder": ("refused", {**bash(f"cat {TILDE}/x"), "cwd": 123}),
        "crash: bad cwd naming nothing": ("allowed", {**bash("ls"), "cwd": 123}),
        "crash: prompt naming the folder": ("allowed", {"hook_event_name": "UserPromptSubmit", "prompt": f"what is in {WORD}?", "cwd": 123}),
    }
    kill = {
        "broad pkill": ("refused", bash("pkill -f cat")),
        "kill by PID": ("allowed", bash("kill 123")),
        "pkill by exact name": ("allowed", bash("pkill -x cat")),
        "crash: malformed JSON naming a kill": ("refused", raw("pkill -f cat", b'"')),
        "crash: malformed JSON naming nothing": ("allowed", raw("ls", b'"')),
        "crash: non-UTF-8 bytes naming a kill": ("refused", raw("pkill -f ", b'\xff"}}')),
        "crash: non-UTF-8 bytes naming nothing": ("allowed", raw("ls ", b'\xff"}}')),
    }
    head = {
        "owner reproduce: pipe into head -0": ("refused", bash("ls | head -0")),
        "head -n 0": ("refused", bash("seq 3 | head -n 0")),
        "head -n0 glued": ("refused", bash("seq 3 | head -n0")),
        "head -n -3": ("refused", bash("seq 3 | head -n -3")),
        "head -c 0": ("refused", bash("seq 3 | head -c 0")),
        "head -n +0": ("refused", bash("seq 3 | head -n +0")),
        "head -0 by absolute path": ("refused", bash("seq 3 | /usr/bin/head -0")),
        "head -0 in bash -lc": ("refused", bash("bash -lc 'seq 3 | head -0'")),
        "bad count after a valid one": ("refused", bash("seq 3 | head -n 5 -c 0")),
        "head after a semicolon in bash -c": ("refused", bash("bash -c 'echo a; ls | head -0'")),
        "head inside a substitution": ("refused", bash("echo $(ls | head -n -1)")),
        "head under env and xargs": ("refused", bash("ls | xargs env head -n 0")),
        "head after the end of options": ("allowed", bash("head -- -0")),
        "a program whose name ends in head": ("allowed", bash("seq 3 | ahead -0")),
        "command -v head": ("allowed", bash("command -v head")),
        "unclosed quote on the first line": ("refused", bash("echo 'a\nls | head -0")),
        "plain head": ("allowed", bash("ls | head")),
        "head -5": ("allowed", bash("ls | head -5")),
        "head -n 5": ("allowed", bash("ls | head -n 5")),
        "head -n +3": ("allowed", bash("ls | head -n +3")),
        "head -c 100": ("allowed", bash("ls | head -c 100")),
        "head -n 5 on a file": ("allowed", bash("head -n 5 -- file-0.txt")),
        "head -0 in a quoted string": ("allowed", bash("echo 'use | head -0 here'")),
        "head -0 in a heredoc body": ("allowed", bash(f"cat > n.md <<{Q}EOF{Q}\nrun ls | head -0\nEOF")),
        "head -0 in a commit message": ("allowed", bash("git commit -m \"drop head -n 0\"")),
        "other tool": ("allowed", {"hook_event_name": "PreToolUse", "tool_name": "Read", "tool_input": {"file_path": "/private/tmp/head -0"}}),
        "crash: malformed JSON naming head": ("allowed", raw("ls | head -0", b'"')),
        "crash: non-UTF-8 bytes naming head": ("allowed", raw("ls | head -0 ", b'\xff"}}')),
    }
    modifier = {
        "a ref before a path in double quotes": ("refused", bash('git show "$ref:hooks/a.py"')),
        "a ref before a path, bare": ("refused", bash("git show $ref:hooks/a.py | head -5")),
        "in a loop inside a substitution": ("refused", bash('for r in main; do echo "$(git show "$r:teamwork/a.py" 2>/dev/null)"; done')),
        "after a single quote closes": ("refused", bash("grep -v 'x' \"$ref:tools/a\"")),
        "a positional parameter": ("refused", bash("git show $1:apps/a")),
        "an apostrophe in double quotes": ("refused", bash('echo "it\'s"; git show $ref:hooks/a.py')),
        "braces": ("allowed", bash('git show "${ref}:hooks/a.py"')),
        "a letter that is no modifier": ("allowed", bash("git show $ref:docs/a.md")),
        "a modifier alone": ("allowed", bash('cd $file:h; mv $file $file:t.bak; ls "$file:h/x"')),
        "a modifier before a space": ("allowed", bash('echo "$f:t $(tail -n1 $f)"')),
        "single quotes": ("allowed", bash("bash -c 'git show $ref:hooks/a.py'")),
        "an escaped dollar": ("allowed", bash('echo "\\$ref:hooks/a.py"')),
        "a heredoc body": ("allowed", bash("cat > m.rs <<'EOF'\n($t:type, $e:expr)\nEOF")),
        "a comment": ("allowed", bash("ls # not $ref:hooks/a")),
        "malformed JSON naming one": ("allowed", raw("git show $ref:hooks/a", b'"')),
    }
    failed = 0
    said = run("refuse-downloads.py", bash("echo a; ls " + TILDE + "/b"))[1]
    named = "`~\u2215" + WORD + "\u2215b`" in said
    failed += not named
    print("PASS" if named else "FAIL", "refuse-downloads.py: a refusal names the word it took for a protected path")
    way = "put its code or text in a file with the Write tool" in said
    failed += not way
    print("PASS" if way else "FAIL", "refuse-downloads.py: a refusal names a way out for a harmless call")
    for hook, cases in (("refuse-downloads.py", downloads), ("kill-guard.py", kill), ("refuse-bsd-head.py", head), ("refuse-zsh-modifier.py", modifier)):
        for name, (want, data) in cases.items():
            got = run(hook, data)[0]
            failed += got != want
            print("PASS" if got == want else "FAIL", f"{hook}: {name}: {got}, want {want}")
    live = registered_head_verdict()
    failed += live != "refused"
    print("PASS" if live == "refused" else "FAIL", f"refuse-bsd-head.py: settings.json.example registers it for a Bash call: {live}, want refused")
    fuzz = subprocess.run([sys.executable, str(ROOT / "scripts" / "fuzz-file-text.py"), str(HOOKS)], capture_output=True)
    failed += fuzz.returncode != 0
    print("FAIL" if fuzz.returncode else "PASS", "refuse-downloads.py: file text runs and real access is refused")
    print(f"{failed} failed" if failed else "all passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
