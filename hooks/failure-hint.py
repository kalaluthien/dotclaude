#!/usr/bin/env python3
"""PostToolUseFailure hook on Bash: when a failed call's error holds a line of a known failure, add the known fix as
context, so the next call takes it instead of a guess. It owns every such reminder: to teach a new repeat failure, add a
row to HINTS, a regex anchored at a line start, so a quote of the error inside other output never matches, and the fix
in one sentence. Any error, or no match, prints nothing."""
import json
import re
import sys

HINTS = [
    (re.compile(r"^KeyError: ", re.M),
     "A KeyError from reading a tool's JSON: read it by key, each by `.get(...)` or `jq '.k // empty'`, and print the "
     "reply when one is missing, since the shape varies by call and a failed call returns an error body."),
    (re.compile(r"^\(eval\):\d+: diff: function definition file not found", re.M),
     "The tool shell's `diff` is a broken zsh autoload stub: call `/usr/bin/diff` instead."),
    (re.compile(r"^\(eval\):\d+: parse error near `\(\)'", re.M),
     "zsh refuses `name() { … }` when `name` is an alias: define the function as `function name { … }`."),
    (re.compile(r"^open \S.*: no such file or directory$", re.M),
     "A file the command names was never written, often because the call meant to write it was denied or failed, "
     "so nothing in it ran: write the file in its own step, check it exists, then rerun."),
    (re.compile(r"^\s*(?:\\___)?exceeds complexity limits", re.M),
     "The tool shell's `grep` is ugrep, which refuses a wide `.\\{0,N\\}` window: call `/usr/bin/grep` with each repeat "
     "count at 255 or less, its cap."),
    (re.compile(r"^fatal: ambiguous argument '[^':]*/[^':]*': unknown revision", re.M),
     "If the call wrote `$ref:path`, zsh read the `:` and the path's first letter as a modifier (`:h` cuts the ref to its "
     "folder), in double quotes too: write `${ref}:path`."),
]


def hints(error):
    """The fix of each row whose pattern the error text matches."""
    return [fix for pattern, fix in HINTS if pattern.search(error)]


def main():
    try:
        found = hints(str(json.load(sys.stdin).get("error") or ""))
    except Exception:
        return
    if found:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUseFailure",
                                                 "additionalContext": "\n".join(["Known failure, known fix:", *found])}}))


if __name__ == "__main__":
    main()
