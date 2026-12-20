#!/usr/bin/env python3
"""Size budgets as a ratchet, a function budget and the `VAR=x func` lint. Python 3.8+, stdlib only.

Usage: python3 .specs/kit/scripts/hygiene.py [--specs DIR] | --help
       default DIR = the .specs/ this script is installed in; the project is the folder holding it.

It walks the project itself (no git; `.git`, `target`, `node_modules`, nested repos and virtualenvs are skipped) and
reads every `*.py` and `*.sh` file and every file a `budgets` glob matches. Settings: the `hygiene` key of
DIR/spec-kit.json. Every pin is exact: a file that grows FAILs, and so does one that shrinks until its pin follows.
  budgets    {glob: lines}, first match wins (fnmatch, `*` crosses `/`). A file over its budget FAILs unless pinned.
  pins       {path: lines}: a file over its budget, pinned at its size (a pin at or under its budget FAILs: drop it); a new file gets its budget.
  function_lines (80)  a Python function's own lines (nested defs counted once, in themselves).
  functions  ["module.qualname"]: allowed over the function budget, each with a `# shortcut:` comment in its body.
  line_chars (160) and long_lines {path: count}: lines longer than line_chars, a ratchet on the count per file (default 0).
`NAME=value… func` at the start of a command, where func is defined in the same shell file, FAILs: some shells keep
NAME set after a function returns. Inside `$( )` or `( )` on the same line it is ADVISORY, since the subshell contains it.
Exit 0: no FAIL (ADVISORY lines may print). Exit 1: a FAIL, or no file to check. Exit 2: bad settings.
"""
import ast
import fnmatch
import json
import os
import re
import sys
from pathlib import Path

SKIP = {".git", "target", "node_modules"}
FUNC_DEF = re.compile(r"^\s*(?:function\s+)?([A-Za-z_]\w*)\s*\(\)")
# shortcut: one line at a time, so a subshell opened on an earlier line reads as a FAIL; good enough for a lint
ASSIGN_CALL = re.compile(r"(?:^|[;&|({`]|\b(?:then|do|else|elif|if|while|until)\s)\s*"
                         r"""((?:[A-Za-z_]\w*=(?:"[^"]*"|'[^']*'|[^\s;&|()"'])*\s+)+)([A-Za-z_]\w*)(?=$|[\s;&|)])""")


def nested(top, d):
    """A nested repo (worktree, submodule) is another tree; a pyvenv.cfg marks a virtualenv's installed packages."""
    return any(os.path.exists(os.path.join(top, d, m)) for m in (".git", "pyvenv.cfg"))


def walk(root):
    for top, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not nested(top, d))
        for f in sorted(files):
            yield os.path.relpath(os.path.join(top, f), root).replace(os.sep, "/")


def budget_of(path, budgets):
    return next((n for g, n in budgets.items() if fnmatch.fnmatch(path, g)), None)


def functions(tree, prefix=""):
    """(qualname, node) for every def, nested ones included."""
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + node.name
            if not isinstance(node, ast.ClassDef):
                yield name, node
            yield from functions(node, name + ".")
        else:
            yield from functions(node, prefix)


def own_lines(node):
    inner = set()
    for child in ast.walk(node):
        if child is not node and isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            inner.update(range(child.lineno, child.end_lineno + 1))
    return [n for n in range(node.lineno, node.end_lineno + 1) if n not in inner]


def check(path, text, cfg, out):
    lines = text.splitlines()
    budget, pin, n = budget_of(path, cfg["budgets"]), cfg["pins"].get(path), len(lines)
    if pin is not None and budget is not None and min(n, pin) <= budget:  # a pin only holds a file over its budget
        out.append("FAIL %s: %d lines, pinned at %d, budget %d (drop its pin)" % (path, n, pin, budget))
    elif pin is not None and n != pin:  # pins stay exact, so a shrink locks in at once
        out.append("FAIL %s: %d lines, pinned at %d (%s)" % (path, n, pin, "a pinned file may only shrink" if n > pin else "lower its pin"))
    elif pin is None and budget is not None and n > budget:
        out.append("FAIL %s: %d lines, budget %d (split it)" % (path, n, budget))
    long_n, long_pin = sum(len(l) > cfg["line_chars"] for l in lines), cfg["long_lines"].get(path, 0)
    if long_n != long_pin:
        out.append("FAIL %s: %d line(s) over %d characters, pinned at %d (%s)"
                   % (path, long_n, cfg["line_chars"], long_pin, "shorten them" if long_n > long_pin else "lower its pin"))
    if path.endswith(".py"):
        return check_py(path, text, lines, cfg, out)
    check_sh(path, lines, out)
    return set()


def check_py(path, text, lines, cfg, out):
    """Check every function's size; return the module.qualname keys seen."""
    try:
        tree = ast.parse(text, path)
    except (SyntaxError, ValueError) as err:
        out.append("FAIL %s: does not parse with Python %d.%d: %s" % (path, sys.version_info[0], sys.version_info[1], err))
        return set()
    module, keys = Path(path).stem, set()
    for name, node in functions(tree):
        own, key = own_lines(node), module + "." + name
        keys.add(key)
        if len(own) <= cfg["function_lines"]:
            if key in cfg["functions"]:
                out.append("FAIL %s:%d: %s is %d lines now: take it off the functions list" % (path, node.lineno, key, len(own)))
            continue
        what = "%s:%d: %s is %d lines, budget %d" % (path, node.lineno, key, len(own), cfg["function_lines"])
        if key not in cfg["functions"]:
            out.append("FAIL " + what + " (split it, or list it with a shortcut: comment)")
        elif not any(re.search(r"#.*\bshortcut:", lines[n - 1]) for n in own):
            out.append("FAIL " + what + ", listed but with no shortcut: comment in its body")
    return keys


def check_sh(path, lines, out):
    defined = {m.group(1) for m in map(FUNC_DEF.match, lines) if m}
    for n, line in enumerate(lines, 1):
        if line.lstrip().startswith("#"):
            continue
        for m in ASSIGN_CALL.finditer(line):
            if m.group(2) not in defined:
                continue
            names = "=… ".join(a.split("=", 1)[0] for a in m.group(1).split() if "=" in a) + "=…"
            before = line[:m.start(1)]
            kind = "ADVISORY" if before.count("(") > before.count(")") else "FAIL"
            out.append("%s %s:%d: %s %s keeps the variable set after the function in some shells; use ( export %s; %s )"
                       % (kind, path, n, names, m.group(2), names, m.group(2)))


def settings(specs):
    try:
        whole = json.loads((specs / "spec-kit.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        whole = {}
    raw = whole.get("hygiene", {}) if isinstance(whole, dict) else None
    if not isinstance(raw, dict):
        raise ValueError("hygiene must be an object")
    cfg = {"budgets": {}, "pins": {}, "function_lines": 80, "functions": [], "line_chars": 160, "long_lines": {}}
    unknown = set(raw) - set(cfg)
    if unknown:
        raise ValueError("unknown hygiene key(s): " + ", ".join(sorted(unknown)))
    for key, default in cfg.items():
        value = raw.get(key, default)
        if type(value) is not type(default) or (isinstance(value, dict) and not all(type(v) is int for v in value.values())):
            raise ValueError("hygiene.%s must be %s" % (key, type(default).__name__ + (" of int" if isinstance(default, dict) else "")))
        cfg[key] = value
    return cfg


def main(argv):
    if "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0
    specs = Path(__file__).resolve().parents[2]
    if argv[:1] == ["--specs"] and len(argv) == 2:
        specs = Path(argv[1]).resolve()
    elif argv:
        print("usage: hygiene.py [--specs DIR] | --help", file=sys.stderr)
        return 2
    try:
        cfg = settings(specs)
    except (ValueError, OSError) as err:
        print("hygiene: %s/spec-kit.json: %s" % (specs, err), file=sys.stderr)
        return 2
    root, out, seen, keys = specs.parent, [], set(), set()
    for path in walk(str(root)):
        if not (path.endswith((".py", ".sh")) or budget_of(path, cfg["budgets"]) is not None):
            continue
        seen.add(path)
        keys |= check(path, (root / path).read_text(encoding="utf-8", errors="replace"), cfg, out)
    n = len(seen)
    if not n:
        out.append("FAIL no files to check under %s" % root)
    for path in sorted((set(cfg["pins"]) | set(cfg["long_lines"])) - seen):
        out.append("FAIL %s: pinned, but not a checked file: drop its pin" % path)
    for key in sorted(set(cfg["functions"]) - keys):  # renamed or deleted: a stale exception would cover a newcomer
        out.append("FAIL %s: on the functions list, but no such function: take it off" % key)
    for line in out:
        print(line)
    fails = sum(l.startswith("FAIL") for l in out)
    print("hygiene: %d file(s), %d FAIL, %d ADVISORY" % (n, fails, sum(l.startswith("ADVISORY") for l in out)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
