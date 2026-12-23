#!/usr/bin/env python3
"""PreToolUse hook on Bash: refuse `$name:word` where zsh, the tool shell on macOS, reads the word's first letter as a modifier:
`$ref:homework/a` gives the folder of `$ref` and then `omework/a`, in double quotes too, so git is asked for a path that never was,
and a loop or a `2>/dev/null` hides it. `${name}:word` runs; so does a modifier alone, such as `$file:h` or `$file:t.bak`, and text
this shell leaves as written: single quotes, a comment, a heredoc body."""
import importlib.util
import json
import os
import re
import sys

spec = importlib.util.spec_from_file_location("kill_guard", os.path.join(os.path.dirname(__file__), "kill-guard.py"))
shell = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shell)

# the letters zsh takes; a second letter tells a word from a modifier meant as one
EATEN = re.compile(r"\$(\w+):([acehlqrtuAPQ][A-Za-z][\w.-]*)")


def expanded(text):
    """The text without what the shell leaves as written: single quotes, escaped characters and comments."""
    out, i, quotes = [], 0, [False]  # per open bracket, whether a double quote is open in it
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            out.append(" ")
            continue
        if c == "'" and not quotes[-1]:
            end = text.find("'", i + 1)
            i = len(text) if end < 0 else end + 1
            out.append(" ")
            continue
        if c == "#" and not quotes[-1] and (i == 0 or text[i - 1].isspace()):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        if c == '"':
            quotes[-1] = not quotes[-1]
        elif text.startswith("$(", i):
            quotes.append(False)
            out.append("$(")
            i += 2
            continue
        elif c == "(" and not quotes[-1]:
            quotes.append(False)
        elif c == ")" and not quotes[-1] and len(quotes) > 1:
            quotes.pop()
        out.append(c)
        i += 1
    return "".join(out)


def main():
    try:
        command = json.loads(sys.stdin.buffer.read())["tool_input"]["command"]
        eaten = EATEN.search(expanded(shell.unheredoc(command))) if EATEN.search(command) else None
    except (KeyError, TypeError, ValueError) as err:
        print(f"refuse-zsh-modifier: warning: the guard could not read the call ({type(err).__name__}) and let it run.", file=sys.stderr)
        return 0
    if eaten:
        name, word = eaten.groups()
        print(f"refuse-zsh-modifier: zsh reads the `:{word[0]}` of `${name}:{word}` as a modifier and changes the value; "
              f"write `${{{name}}}:{word}`", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
