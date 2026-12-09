#!/usr/bin/env python3
"""Property test of refuse-downloads.py over generated Bash calls: a call that only writes a protected path into a file
as text runs, and a call that reaches the folder is refused, alone or joined to such writes.

usage: fuzz-file-text.py [text|real] [<hooks folder>]
         text: the writes run; real: each reaching call, and each that writes no file, is refused while its text-only
         twin runs; default: both
"""
import importlib.util
import random
import sys
from pathlib import Path

WORD = "Down" + "loads"  # split, so the download guard does not refuse a command quoting this file
PATHS = [f"~/{WORD}", f"~/{WORD}/a.pdf", f"$HOME/{WORD}/a.pdf", "${HOME}/" + WORD, str(Path.home() / WORD / "a b"),
         "~/Docu" + "ments/x.txt"]

# {p} is the path, as text only
TEXT = [
    "cat > f.md <<'EOF'\nsee {p} for it\nEOF",
    "cat >> f.md <<\"EOF\"\nls {p}\nEOF",
    "cat <<EOF > f.md\nsee {p}\nEOF",
    "cat <<\\EOF >f.md\nsee $(ls {p})\nEOF",
    "cat > f.md <<-EOF\n\tsee {p}\n\tEOF",
    "tee f.md <<'EOF'\nrm -rf {p}\nEOF",
    "tee -a f.md > /dev/null <<'EOF'\n{p}\nEOF",
    "mkdir -p d && cat > d/f.py <<'EOF'\nopen(\"{p}\")\nEOF",
    "cd /private/tmp && cat > f.sh 2>/dev/null <<'EOF'\ncd {p}\nEOF",
    "cat <<'EOF' | tee f.md\n{p}\nEOF",
    "cat > a <<'A'; cat > b <<'B'\n{p}\nA\n{p}\nB",
    "echo '{p}' > f.txt",
    "echo \"keep out of {p}\" >> f.txt",
    "echo -n 'ls {p}/*' >f.txt 2>&1",
    "printf '%s\\n' '{p}' > f.txt",
    "printf 'path: %s\\n' \"{p}\" >> f.txt",
    "printf > g; echo '{p}' > f.txt",
    "mkdir -p -- d && echo '{p}' > d/f.txt",
    "tee > f.md <<'EOF'\n{p}\nEOF",
    "echo '{p}' > f; ls f; tail -n 1 f", "cd $TMPDIR && echo \"{p}\" > \"$PWD/f\"",
    "# notes\necho '{p}' > f.txt\ncat f.txt | head -1\nwc -l f.txt",
]
# {p} is the path, reached by the call
REAL = [
    "ls {q}", "cat {q}", "cd {q}", "mv {q} /private/tmp/x", "cp x {q}", "echo hi > {q}", "echo hi >> {q}",
    "cat > {q} <<'EOF'\nx\nEOF", "tee {q} <<'EOF'\nx\nEOF", "echo hi | tee -a {q}", "cat - {q} > f <<'EOF'\nx\nEOF",
    "mkdir {q}", "head -1 {q}", "wc -l < {q}",
    "echo {p}* > f.txt", "echo \"x\" {p}* > f.txt", "printf '%s' {p}* > f.txt",
    "bash <<'EOF'\nls {p}\nEOF", "cat <<'EOF' | sh\nls {p}\nEOF", "python3 - <<'EOF'\nopen(\"{p}\")\nEOF",
    "cat > f.sh <<'EOF'\nls {p}\nEOF\nbash f.sh", "cat > f.sh <<'EOF'\nls {p}\nEOF\n. ./f.sh",
    "cat > f.sh <<'EOF'\nls {p}\nEOF\n./f.sh", "echo 'ls {p}' > f.sh; sh f.sh",
    "echo \"{p}\" > list; xargs ls < list", "echo \"{p}\" > list && cat \"$(cat list)\"",
    "echo \"{p}\" > list; read d < list; ls \"$d\"", "echo 'ls {p}' | zsh", "echo 'ls {p}' > >(sh)",
    "cat <<EOF > f\n$(ls {p})\nEOF", "cat <<EOF > f\n`ls {p}`\nEOF", "echo \"$(ls {p})\" > f", "echo \"`ls {p}`\" > f",
    "cat <<EOF > f\nx\nEO\\\nF\nls {p}\nEOF",
    "cat > f <<'EOF'\nx\nEOF\nls {q}", "cat > f <<'EOF' && ls {q}\nx\nEOF", "echo 'x' > f # c\nls {q}",
    "printf '%d' 'a[$(ls {p})]' > f", "printf '%*s' 'a[$(ls {p})]' x > f", "printf -v PATH '%s' '{p}' > f",
    "printf -- '%d' 'a[$(ls {p})]' > f", "f='%d'; printf \"$f\" 'a[$(ls {p})]' > f",
    "wc --files0-from='{p}' > f",
    "cat > f <<EOF'\n'; ls {p}\nEOF", "echo \"$\\\n(ls {p})\" > f",
    "printf \\-v 'a[$(ls {p})]' x > f", "wc -\"\"-files0-from='{p}' > f",
    "printf '-v' 'a[$(ls {p})]' x > f", "printf \"$f\" 'a[$(ls {p})]' > f", "echo '{p}' > list; wc --files0-from=list > f",
    # the shell hands a dropped argument on through `_`
    "echo \"{p}\" > f && cd \"$_\" && ls", "echo \"{p}\" > f; cat $_", "printf '%s' \"{p}\" > f; ls ${_}",
    "echo \"{p}\" > f; ls $=_", "echo \"{p}\" > f; ls $~_", "echo \"{p}\" > f; ls $^_", "echo \"{p}\" > f; ls \"$=_\"",
    "echo \"{p}\" > f; ls $_:h", "echo \"{p}\" > f && cat > \"$_/x\" <<'EOF'\ny\nEOF",
    "echo 'a[$(ls {p})]' > f; echo \"$argv[_]\" > g", "echo 'a[$(ls {p})]' > f; cat <<EOF > g\n$argv[_]\nEOF",
    "echo \"{p}\" > f; ls ~_", "echo \"{p}\" > f; ls ~\\_", "echo \"{p}\" > f; ls ~''_", "echo \"{p}\" > f; ls ~\"_\"",
"echo \"{p}\" > f; cd ~_ && ls", "echo \"{p}\" > f; cat > ~_/x <<'EOF'\ny\nEOF",
    # one guard each of the lexer and the program list
    "echo '{p}' > list; cat list | xargs ls", "echo 'import os; os.listdir(\"{p}\")' > f.py; python3 f.py",
    "echo `bash -c 'ls {p}'` > f", "echo hi < '{p}' > f", "echo x & bash -c 'ls {p}' > f", "echo hi > f >&2'{p}'",
    "cat > f <<EOF-1\nEOF-1\nls {p}\nEOF", "echo '{p}' > list; wc -\"\"-files0-from=list > f",
]
# {p} is named but written to no file by `cat`, `tee`, `echo` or `printf`, so the call is judged as before
KEPT = [
    "cat <<'EOF'\n{p}\nEOF", "tee <<'EOF'\n{p}\nEOF", "head <<'EOF' > f\n{p}\nEOF", "cat <<'EOF' || echo no\n{p}\nEOF",
    "echo '{p}'", "printf '%s' '{p}'", "cat > f <<'EOF'\nls {p}",
]


def load(folder):
    spec = importlib.util.spec_from_file_location("guard", Path(folder) / "refuse-downloads.py")
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    protected = guard.folders()
    return lambda command: bool(guard.check_command(command, "/private/tmp", protected))


def fill(template, path):
    quoted = f'"{path}"' if " " in path else path
    return template.replace("{p}", path).replace("{q}", quoted)


def cases(rng):
    """(the call, its text-only twin, whether it reaches the folder)."""
    for path in PATHS:
        for write in TEXT:
            yield fill(write, path), None, False
        for reach in REAL:
            write = rng.choice(TEXT)
            yield fill(reach, path), fill(write, path), True
        for named in KEPT:
            yield fill(named, path), fill(rng.choice(TEXT), path), True
    for _ in range(1500):
        path = rng.choice(PATHS)
        parts = [fill(rng.choice(TEXT), path) for _ in range(rng.randint(1, 3))]
        yield "\n".join(parts), None, False
        twin = "\n".join(parts)
        parts.insert(rng.randint(0, len(parts)), fill(rng.choice(REAL), path))
        yield "\n".join(parts), twin, True


def main():
    mode = sys.argv[1] if sys.argv[1:] and sys.argv[1] in ("text", "real") else None
    rest = sys.argv[2 if mode else 1:]
    refused = load(rest[0] if rest else Path(__file__).resolve().parent.parent / "hooks")
    wrong = []
    for call, twin, reaches in cases(random.Random(325)):
        if reaches and mode != "text":
            if not refused(call):
                wrong.append(("reached the folder but ran", call))
            elif refused(twin):
                wrong.append(("text only but refused", twin))
        elif not reaches and mode != "real" and refused(call):
            wrong.append(("text only but refused", call))
    for why, call in wrong[:5]:
        print(f"{why}: {call!r}")
    print(f"{len(wrong)} wrong")
    print("FAIL" if wrong else "PASS")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
