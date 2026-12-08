"""Selftest for shell-search-gate.py. Run: python -I shell-search-gate.selftest.py"""

import json
import os
import subprocess
import sys
import tempfile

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
    ("incident shape: grep.exe full path, quoted", bash(GREP_EXE), "deny"),
    ("grep.exe full path, forward slashes", bash("/usr/bin/grep.exe -r x ."), "deny"),
    ("find . -name x", bash("find . -name x"), "deny"),
    ("find x | grep y (find heads)", bash("find x | grep y"), "deny"),
    ("rg after cd &&", bash("cd src && rg foo"), "deny"),
    ("egrep after semicolon", bash("ls; egrep foo a.txt"), "deny"),
    ("fgrep after ||", bash("false || fgrep foo a.txt"), "deny"),
    ("grep on the second line", bash("echo hi\ngrep foo a.txt"), "deny"),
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
    ("unbalanced quote passes", bash('echo "grep'), "allow"),
]

failed = 0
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
failed += not ok
total += 1
print("%s: deny reason text" % ("PASS" if ok else "FAIL"))

print("%d/%d passed" % (total - failed, total))
sys.exit(1 if failed else 0)
