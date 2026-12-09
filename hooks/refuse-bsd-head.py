#!/usr/bin/env python3
"""PreToolUse hook on Bash: refuse a `head` whose count BSD head rejects (`head -0`, `head -n 0`, `head -n -3`, `head -c 0`), which
exits 1 with "illegal line count" and turns a passed call into a failed one; a valid `head` runs. It reads commands with the shell
helpers of kill-guard.py, so `head` inside a quoted string, a heredoc body or a `bash -c` text is judged as the shell would."""
import importlib.util
import json
import os
import re
import sys

spec = importlib.util.spec_from_file_location("kill_guard", os.path.join(os.path.dirname(__file__), "kill-guard.py"))
shell = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shell)

COUNT = re.compile(r"[+-]?\d+")
HINT = "to drop output write `>/dev/null` or leave the command out; to cut the last lines use `sed '$d'` or Python; `head -n 5` is valid"


def illegal(args):
    """The option text of the first count in args that BSD head rejects, or None."""
    i = 0
    while i < len(args) and args[i] not in ("-", "--") and args[i].startswith("-"):
        arg = args[i]
        i += 1
        if arg[1] in "nc":
            flag, value = arg[:2], arg[2:]
            if not value and i < len(args):
                value, i = args[i], i + 1
        else:
            flag, value = "-n", arg[1:]
        if COUNT.fullmatch(value) and int(value) <= 0:
            return f"{flag} {value}"
    return None


def refusal(words):
    """Why the words run a `head` BSD rejects, or None."""
    words, _ = shell.unwrap(words)
    if not words:
        return None
    name = os.path.basename(words[0])
    if name in shell.SHELLS:
        for i, word in enumerate(words[1:-1], 1):
            if re.fullmatch(r"-[a-z]*c[a-z]*", word):
                return check(words[i + 1])
        return None
    bad = illegal(words[1:]) if name == "head" else None
    return f"BSD `head {bad}` exits 1 (illegal count)" if bad else None


def check(command):
    """Why command runs a `head` BSD rejects, or None."""
    command = shell.unheredoc(command)
    text, inner = shell.substitutions(command)
    for body in inner:
        reason = check(body)
        if reason:
            return reason
    try:
        lists = list(shell.segments(text))
    except ValueError:  # an unclosed quote: read each line that lexes
        return next(filter(None, (check(line) for line in command.split("\n") if line != command)), None)
    return next(filter(None, map(refusal, lists)), None)


def main():
    try:
        command = json.loads(sys.stdin.buffer.read())["tool_input"]["command"]
        reason = check(command) if "head" in command else None
    except (KeyError, TypeError, ValueError, RecursionError) as err:
        print(f"refuse-bsd-head: warning: the guard could not read the call ({type(err).__name__}) and let it run.", file=sys.stderr)
        return 0
    if reason:
        print(f"refuse-bsd-head: {reason}; {HINT}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
