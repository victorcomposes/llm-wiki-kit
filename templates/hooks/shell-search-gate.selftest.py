"""Selftest for shell-search-gate.py. Run: python -I shell-search-gate.selftest.py"""

import json
import os
import subprocess
import sys
import tempfile
import time

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shell-search-gate.py")
TEMP = tempfile.mkdtemp(prefix="shell-search-gate-")
ENV = dict(os.environ, TEMP=TEMP, TMP=TEMP)


def hook_output(payload):
    out = subprocess.run(
        [sys.executable, "-I", HOOK],
        input=json.dumps(payload), capture_output=True, text=True, check=True, env=ENV,
    ).stdout.strip()
    return json.loads(out)["hookSpecificOutput"] if out else None


def decision(payload):
    out = hook_output(payload)
    return "allow" if out is None else out["permissionDecision"]


def bash(cmd, tool="Bash", sid="s1"):
    return {"tool_name": tool, "session_id": sid, "tool_input": {"command": cmd}}


def ps(cmd):
    return bash(cmd, tool="PowerShell")


many = " ".join("evidence/f%d.txt" % i for i in range(968)) + " evidence/shadowcopy-doc.txt"
GREP_EXE = r'"C:\Program Files\Git\usr\bin\grep.exe" -l x a.txt'

CASES = [
    ("incident shape: grep -l -i with many paths", bash('grep -l -i "x" ' + many), "deny"),
    ("incident shape: grep.exe full path, quoted", bash(GREP_EXE), "allow"),
    ("grep.exe full path, six files", bash(GREP_EXE + " b c d e f"), "deny"),
    ("grep.exe full path, forward slashes", bash("/usr/bin/grep.exe -r x ."), "deny"),
    ("find . -name x", bash("find . -name x"), "deny"),
    ("find x | grep y (find heads)", bash("find x | grep y"), "deny"),
    ("rg after cd &&", bash("cd src && rg foo"), "deny"),
    ("egrep after semicolon", bash("ls; egrep -r foo ."), "deny"),
    ("fgrep after ||", bash("false || fgrep -r foo ."), "deny"),
    ("grep on the second line", bash("echo hi\ngrep -r foo ."), "deny"),
    ("sudo grep", bash("sudo grep foo a.txt"), "deny"),
    ("VAR=x grep", bash("LC_ALL=C grep foo a.txt"), "deny"),
    ("PowerShell findstr /s x *.txt", ps("findstr /s x *.txt"), "deny"),
    ("PowerShell call operator on grep.exe", ps(r"& 'C:\Git\usr\bin\grep.exe' x a.txt"), "deny"),
    ("git log | grep x reads stdin", bash("git log | grep x"), "allow"),
    ("ps | grep x reads stdin", bash("ps | grep x"), "allow"),
    ("PowerShell Get-Process | findstr x reads stdin", ps("Get-Process | findstr x"), "allow"),
    ("git grep x", bash("git grep x"), "allow"),
    ("git -C repo grep x", bash("git -C repo grep x"), "allow"),
    ('echo "use grep"', bash('echo "use grep"'), "allow"),
    ('quoted semicolon: echo "a; grep x"', bash('echo "a; grep x"'), "allow"),
    ("commit message mentions grep", bash('git commit -m "SD-1 stop grep sweeps"'), "allow"),
    ("heredoc body line starts with grep", bash("git commit -F - <<'EOF'\ngrep is blocked\nEOF"), "allow"),
    ("redirect 2>&1 is not a separator", bash("dotnet build 2>&1 | tail -5"), "allow"),
    ("PowerShell Select-String", ps("Select-String -Path a.txt -Pattern x"), "allow"),
    ("PowerShell Get-ChildItem", ps("Get-ChildItem -Recurse -Filter *.txt"), "allow"),
    ("ls and cat", bash("ls -la && cat a.txt"), "allow"),
    ("word starting with grep (grepper)", bash("grepper foo"), "allow"),
    ("other tool ignored", {"tool_name": "Read", "tool_input": {"command": "grep x"}}, "allow"),
    ("empty command", bash(""), "allow"),
    ("unbalanced quote passes (not a searcher)", bash('echo "grep'), "allow"),
]

NL = "\n"
NAMED = {
    "allow": [
        # 1 to 5 named files
        "grep foo a.md", "grep -n foo a.md b.md c.md d.md e.md", "egrep -i foo a.md", "fgrep -c foo a.md",
        "/usr/bin/grep foo a.md",
        # allowed options
        "grep -n -i -c -o -v -l -L -w -x -E foo a.md", "grep -FPHhqsa foo a.md", "grep -nicovlLwxEFPHhqsa foo a.md",
        "grep -A 3 -B2 -C 1 -m5 foo a.md", "grep -nA3 foo a.md", "grep -nA 3 foo a.md",
        "grep -e foo a.md", "grep -efoo a.md", "grep -ne foo -e bar a.md", "grep -e foo a b c d e",
        "grep -e -r a.md", "grep -n -- -r a.md", "grep -- foo a.md",
        "grep --color=never foo a.md", "grep --color=auto foo a.md", "grep foo a.md -n",
        # patterns: quoted metacharacters, a `$` that ends a regex
        'grep "a.*b" a.md', "grep 'a|b' a.md", 'grep "x[0-9]?{2}" a.md', 'grep "a;b && c" a.md',
        'grep "foo$" a.md', "grep 'foo$' a.md", "grep foo$ a.md", 'grep "a$|b" a.md', 'grep "(a$)" a.md',
        "grep '$HOME' a.md", "grep '$(cat x)' a.md", "grep '`x`' a.md", r'grep "\$HOME" a.md',
        r'grep "a\|b" a.md',
        # file names
        "grep foo ~/notes/a.md", "grep foo 'my notes/a b.md' \"other file.md\"", r"grep foo my\ file.md",
        # redirects are not file operands, `< file` is one
        "grep foo a.md 2>/dev/null", "grep foo a.md 2>&1", "grep foo a.md > out.txt", "grep foo a.md >> out.txt",
        "grep foo a.md &>/dev/null", "grep foo a.md >&2", "grep foo >out.txt a.md", "grep foo < a.md",
        "grep -n foo <a.md 2>/dev/null", "grep foo a b c d e > out.txt 2>&1",
        # inside a longer command
        "cd x && grep -n foo a.md", "grep foo a.md | head", "grep -q foo a.md || echo no",
        "grep foo a.md; echo done",
        # existing rule, unchanged: `do` heads the segment, so the guard never saw this grep
        'for f in *.md; do grep foo "$f"; done',
    ],
    "deny": [
        # file count
        "grep foo a b c d e f", "grep -e x a b c d e f", "grep foo a b c d e < f", "grep -e '' a b c d e f",
        "grep foo", "grep -e foo", "grep", 'grep foo a b c d e "1">o', "grep foo a b c d 1&>o 2&>o",
        # recursion, pattern files, every option outside the list
        "grep -r foo .", "grep -R foo .", "grep -rn foo .", "grep -nr foo .", "grep --recursive foo .",
        "grep foo . -r", "grep -d recurse foo .", "grep -drecurse foo .", "grep --directories=recurse foo .",
        "grep -f list a.md", "grep -flist a.md", "grep --file=list a.md", "grep --include=*.md foo a.md",
        "grep --exclude x foo a.md", "grep --color foo a.md", "grep --color=always foo a.md",
        "grep --line-number foo a.md", "grep -z foo a.md", "grep -3 foo a.md", "grep -D skip foo a.md",
        "grep -A x foo a.md", "grep foo a.md -A", "grep -Afoo a.md", "grep -m -1 foo a.md", "grep foo a.md -e",
        "export GREP_OPTIONS=-r; grep foo .", "GREP_OPTIONS=-r grep foo .", "GREP_OPTIONS=-r/grep grep foo .",
        # file patterns and braces
        "grep foo *.md", "grep foo a?.md", "grep foo [ab].md", "grep foo {a,b}.md", "grep foo {1..900}",
        'grep foo "*.md"', r"grep foo \*.md", 'grep foo "a"*', "grep foo < *.md", "grep * a.md", "grep foo* a.md",
        "grep -e * a.md", "grep {a,b} x.md", "grep -m {1,2} x.md", "grep foo a.md > *.log",
        # variables and command substitution
        "grep foo $f", 'grep foo "$f"', "grep foo ${f}", 'grep foo "${f}"', "grep foo $(cat list)",
        "grep foo `cat list`", 'grep foo "$(cat list)"', 'grep "$pat" a.md', "grep $pat a.md",
        'grep "`cat p`" a.md', 'grep "x$1" a.md', 'grep "$@" a.md', "grep $'a' a.md", 'grep $"a" a.md',
        "grep foo '$f'", "grep foo 'a`b'", "grep foo a.md > $log", "grep foo <(cat list)",
        "grep foo $((1+1))", "grep foo a.md $IFS",
        # the word that raised the alarm
        "grep foo shadowcopy-doc.txt", "grep foo SHADOW.md", "grep foo sha''dow.txt", r"grep foo sha\dow.txt",
        "grep foo < shadow.txt", "grep 'shadow' a.md", 'grep "vssadmin delete Shadows" a.md', "grep -e sha''dow a.md",
        # what the parser cannot read
        'grep foo "a.md', "grep foo 'a.md", "grep foo a.md }{", "grep foo a.md # note", "grep foo a.md \\",
        # text that bash joins to the grep line although the guard splits it off
        "grep foo a.md \\" + NL + "*.md", "grep foo a.md \\\r" + NL + "b.md", r"grep foo a.md \; -r .",
        r"grep foo a.md \'; grep -r x . \'", "grep foo a.md # don't" + NL + "grep -r x .",
        "grep foo a.md &>out *.md", "grep foo a.md &>out b c d e f", "grep foo a.md &>>out -r .",
        "grep foo a.md >| out b.md", "grep foo a.md <<<x" + NL + "grep -r y .", "grep foo a.md <<EOF" + NL + "EOF",
        "grep foo a.md >", "grep foo a.md > > o",
        # attack round: `&\` newline `>` is `&>` to bash, so the words after it are grep's
        "grep foo a.md &" + "\\" + NL + ">out *.md", r"grep foo a.md \&>out *.md", "grep foo a 2>&1 b c d e f",
        "grep -A -r foo .", "grep --rec foo .", "grep foo a.md > >(cat)", "grep foo @(a|b)", "grep foo a.md {fd}>out",
        # a search the guard never judges, beside a named grep: the command stays refused
        "grep foo a.md; for f in *; do grep x $f; done", 'grep foo a.md; echo "$(grep -c x *.md)"',
        "grep foo a.md; for f in */s.md; do s=$(grep -m1 x $f); done", "grep foo a.md; cat list | xargs grep x",
        "grep foo a.md; cat list | xargs -0 -n 900 grep x", "grep foo a.md; n=$(find . | wc -l)",
        "grep foo a.md; (grep -r x .)", "grep foo a.md; if grep -rq x .; then :; fi",
        # review round 1: joined lines, arrays, a new meaning for grep, a hidden prefix
        "git ls-files | xargs " + "\\" + NL + "grep -n foo /dev/null", "git ls-files | xargs -0 " + "\\" + NL + "grep foo a.md",
        "cmd=(" + NL + "grep -n foo a.md" + NL + "**/*.cs" + NL + ")" + NL + '"${cmd[@]}"',
        "grep foo a.md; git ls-files | xargs -d '" + "\\" + "n' grep x", "grep foo a.md; for f in *; do LC_ALL=C grep x $f *; done",
        "alias grep='grep -r'" + NL + "grep foo src", 'grep() { command grep -r "$@"; }' + NL + "grep foo src",
        "function grep { command egrep -r x; }" + NL + "grep foo src",
        "grep foo a.md > shadowcopy-doc.txt", "cd shadowcopy && grep foo a.md",
        "grep " + "-e p " * 300 + "a.md", "grep " + "p" * 1000 + " a.md",
        # review round 2: more than one line, so bash may join the lines
        "grep foo a.md" + NL + "ls", "for f in a b" + NL + "do" + NL + "grep -c foo a.md" + NL + "done", '${x:-' + NL + "grep foo a.md" + NL + "**/*.cs" + NL + '}',
        '${x:-' + NL + "grep foo src" + NL + "-r" + NL + '}', "BASH_ALIASES[grep]='grep -r'" + NL + "grep foo src",
        "tr x ' ' <<E-1 | bash" + NL + "E" + NL + "grep foo a.md" + NL + "*.md" + NL + "E-1",
        "hash -p /usr/bin/rg grep; grep foo src", "HOME=$(git ls-files); grep foo ~",
        # not grep
        "rg foo a.md", "find a.md", "findstr foo a.md", "find . -name x", "xargs ls; rg foo a.md",
        # prefixes stay refused
        "env grep foo a.md", "command grep foo a.md", "time grep foo a.md",
        # a sweep in the same command still counts
        "grep foo a.md && grep -r foo .", "grep foo a.md | head; find . -name x",
    ],
}
CASES += [("Bash %s: %r" % (want, cmd), bash(cmd), want) for want, cmds in NAMED.items() for cmd in cmds]
CASES += [("PowerShell stays refused: %r" % cmd, ps(cmd), "deny")
          for cmd in ("grep foo a.md", "egrep -n foo a.md", "fgrep foo a.md")]

XARGS = {
    "deny": ["cat list | xargs grep x", "git ls-files | xargs -0 -n 900 grep -l x", "git ls-files -z | xargs -0 /usr/bin/grep.exe x",
             "cat list | xargs rg x", "xargs grep x < list", "cat list | xargs -I{} sh -c 'grep x {}'",
             "cat list | xargs grep x | head", "cat list | sort | xargs egrep x"],
    "allow": ["cat list | xargs wc -l", "cat list | xargs rm", "git log | grep xargs", 'echo "a | xargs grep x"',
              "cat list | xargs cat | grep x", "cat list | xargs -n1 basename", "cat <<'EOF' > n.md" + NL + "a | xargs grep x" + NL + "EOF",
              "cat list | xargs cat grep-notes.md"],
}
CASES += [("xargs %s: %r" % (want, cmd), make(cmd), want) for want, cmds in XARGS.items() for cmd in cmds for make in (bash, ps)]
failed = 0
for text in ("xargs -", "do A=b ", "(a=", "$(", "do ", "`", "=( ", "'a' ", "-e ", "; grep foo a.md"):  # the hook has 10 s, a slow one is killed
    slow = bash("grep foo a.md; echo " + (text * 100000)[:100000])
    start = time.monotonic()
    decision(slow)
    took = time.monotonic() - start
    CASES.append(("fast on long input: %r" % text, bash("ls"), "allow" if took < 2 else "a decision under 2 s"))
for name, payload, want in CASES:
    got = decision(payload)
    ok = got == want
    failed += not ok
    print("%s: %s (want %s, got %s)" % ("PASS" if ok else "FAIL", name, want, got))

# Bypass file for the session id.
total = len(CASES)
bypass_file = os.path.join(TEMP, "claude-shell-search-off-s-bypass.txt")
checks = [
    ("no bypass file: denied", decision(bash("find . -name x", sid="s-bypass")), "deny"),
]
open(bypass_file, "w").close()
checks += [
    ("bypass file present: allowed", decision(bash("find . -name x", sid="s-bypass")), "allow"),
    ("bypass file of another session: denied", decision(bash("find . -name x", sid="s-other")), "deny"),
]
os.remove(bypass_file)
for name, got, want in checks:
    ok = got == want
    failed += not ok
    total += 1
    print("%s: %s (want %s, got %s)" % ("PASS" if ok else "FAIL", name, want, got))

out = hook_output(bash("find . -name x"))
ok = bool(out) and out["permissionDecisionReason"].startswith("Raw shell file search is blocked")
ok = ok and out["permissionDecisionReason"].endswith(
    "(SOC incident 2026-12-08). Use the Grep or Glob tool, scoped to one folder. In Bash, grep on 1 to 5 "
    "files typed by name is allowed in a one-line command: no -r, no file pattern, no variable.")
failed += not ok
total += 1
print("%s: deny reason text" % ("PASS" if ok else "FAIL"))

print("%d/%d passed" % (total - failed, total))
sys.exit(1 if failed else 0)
