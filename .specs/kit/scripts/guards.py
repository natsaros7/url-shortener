#!/usr/bin/env python3
"""Guard mutations: every protection marked as a guard has a test that turns red without it. Python 3.8+, stdlib only.

Usage: python3 .specs/kit/scripts/guards.py [--specs DIR] [--base REF | --all | --only "PATH:LINE ..."] [--list] | --help
       default DIR = the .specs/ this script is installed in; the project is the folder holding it. Default REF: origin/HEAD
       when it resolves (the default branch, whatever its name), else origin/main.

A guard is a line of a *.py or *.sh file that ends in a marker: the comment `guard:` followed by its case selector, one or
more NAME=value pairs, e.g. `if under_tier:  # guard: ORCH_SELFTEST_ONLY=o5`. The first NAME picks the test command
from the `guards` key of DIR/spec-kit.json, {NAME: command}; the pairs are set in its environment, so it runs that case
alone. For each guard, in a scratch copy of the project (no .git, no nested repo), the marked protection is removed
(Python: the whole statement becomes `pass`, and an `if`/`elif` test becomes `False and (...)`; shell: the line becomes
`:`, and an `if`/`elif`/`while` gets `false && `), so the branch never runs while the normal path stays intact. Then the
command runs with `sh -c` from the copy and must exit non-zero. Each selector also runs once with nothing removed: a
case that is already red proves nothing, and its mutated runs are killed. A mutated run longer than max(60 s, 10 x that
baseline) from its own start has its process group killed and counts as red. Up to GUARDS_JOBS runs go at once (a whole
number from 1; default 1), each worker in a scratch copy of its own, and every baseline starts before any
mutation. Set it above 1 only when no guards command shares state outside the copy (a fixed port, a lock, a database
or cache): a mutated run that fails on such state alone counts as biting. TERM, Ctrl-C or HUP kills every run's process
group and removes the copies. The project itself is never written, and a marked file that is a symlink is refused.
Selection: by default only guards whose marker line changed against the merge base of REF (git diff, working tree
included); --all takes every guard; --only takes the PATH:LINE keys given (for a copy without .git); --list prints the
selected keys and runs nothing.
Exit 0: every selected guard bites. Exit 1: a guard whose case stays green, a case red with nothing removed, or a
mutation that does not parse. Exit 2: bad settings, a selector with no command, a marker not on a statement or in a
symlink, an unknown --only key, or no git for the default selection.
"""
import ast
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__: the kit folder is a trust path, so a .pyc there trips the trust check
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hygiene import nested, walk  # noqa: E402  the same tree hygiene.py reads: no .git, target, node_modules, nested repos

MARK = re.compile(r"#\s*guard:\s*((?:[A-Za-z_]\w*=\S+\s*)+)$")
FLOOR_S = 60  # the shortest mutation timeout; 34d lowers it to test the kill
USAGE = "usage: guards.py [--specs DIR] [--base REF | --all | --only \"PATH:LINE ...\"] [--list] | --help"


class Bad(Exception):
    """Exit 2."""


def guards(root):
    """[(key, path, line, {NAME: value})] for every marker in the project, in path order."""
    out = []
    for path in walk(str(root)):
        if path.endswith((".py", ".sh")):
            for n, text in enumerate((root / path).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                m = MARK.search(text)
                if m and (root / path).is_symlink():  # the scratch copy keeps symlinks: a write would land in the real file
                    raise Bad("%s: a marked file is a symlink; mark the file it points to" % path)
                if m:
                    out.append(("%s:%d" % (path, n), path, n, dict(p.split("=", 1) for p in m.group(1).split())))
    return out


def default_base(root):
    """origin/HEAD when it resolves (a clone's, or the gate export's: the default branch, whatever its name), else origin/main."""
    r = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "-q", "origin/HEAD"], capture_output=True, text=True)
    return "origin/HEAD" if r.returncode == 0 else "origin/main"


def changed(root, base):
    """{(path, line)} the working tree adds or changes against the merge base of base."""
    git = lambda *a: subprocess.run(["git", "-C", str(root)] + list(a), capture_output=True, text=True, errors="surrogateescape")
    mb = git("merge-base", base, "HEAD")
    if mb.returncode:
        raise Bad("no merge base with %s (%s): pass --all, or --only with keys" % (base, mb.stderr.strip() or "not a git repo"))
    lines, path = set(), None
    # shortcut: a name with ", \\ or a control character stays quoted by git and is not read; upgrade if a guarded file needs one
    pinned = ("-c", "core.quotePath=false", "diff", "--src-prefix=a/", "--dst-prefix=b/")
    for l in git(*pinned, "-U0", "--no-color", "--no-ext-diff", mb.stdout.strip()).stdout.splitlines():
        if l.startswith("+++ "):
            path = l[6:].rstrip("\t") if l.startswith("+++ b/") else None  # git ends a path that holds a space with a tab
        m = re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", l)
        if m and path:
            start = int(m.group(1))
            lines |= {(path, n) for n in range(start, start + int(m.group(2) or 1))}
    return lines


def mutate(text, path, n):
    """The file text with the guard at line n removed (an if's branch made dead); Bad when n starts no statement."""
    lines = text.splitlines(keepends=True)
    if path.endswith(".sh"):
        # shortcut: one line at a time, so a guard on a `\`-continued line breaks the next; mark the last line of a command
        line, indent = lines[n - 1], re.match(r"\s*", lines[n - 1]).group(0)
        kw = re.match(r"\s*(if|elif|while)\s", line)
        lines[n - 1] = line[:kw.end()] + "false && " + line[kw.end():] if kw else indent + ":\n"
        return "".join(lines)
    stmt = next((s for s in ast.walk(ast.parse(text)) if isinstance(s, ast.stmt) and s.lineno == n), None)
    if stmt is None:
        raise Bad("%s:%d: the guard marker is not on the first line of a statement" % (path, n))
    if isinstance(stmt, ast.If):  # col offsets count UTF-8 bytes; the closing paren first, in case both are on one line
        t = stmt.test
        for ln, col, s in ((t.end_lineno, t.end_col_offset, b")"), (t.lineno, t.col_offset, b"False and (")):
            b = lines[ln - 1].encode("utf-8")
            lines[ln - 1] = (b[:col] + s + b[col:]).decode("utf-8")
        return "".join(lines)
    indent = re.match(r"\s*", lines[n - 1]).group(0)
    return "".join(lines[:n - 1] + [indent + "pass\n"] + ["\n"] * (stmt.end_lineno - n) + lines[stmt.end_lineno:])


def parses(path, text):
    if path.endswith(".py"):
        try:
            ast.parse(text)
            return True
        except SyntaxError:
            return False
    return subprocess.run(["sh", "-n"], input=text, text=True, capture_output=True).returncode == 0


LIVE, STOP = set(), threading.Event()  # the runs going now, killed on a stop; after a stop no run starts


def start(cmd, cwd, sel):
    """(process, start time) of cmd in its own process group, with the whole environment, as gates.py gives a gate, plus
    the selector."""
    p = subprocess.Popen(["sh", "-c", cmd], cwd=str(cwd), env={**os.environ, **sel}, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    LIVE.add(p)
    if STOP.is_set():  # a stop between Popen and the add: the queued runs the pool still starts die at once
        os.killpg(p.pid, signal.SIGKILL)
    return p, time.monotonic()


def stop(signum, frame):
    """TERM, Ctrl-C or HUP: kill every run's process group, then exit through check()'s cleanup of the copies."""
    STOP.set()
    for p in list(LIVE):
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:  # gone already
            pass
    raise SystemExit(128 + signum)


def finish(p, t0, limit=None):
    """(exit code, seconds); the code is None when the run passed `limit` seconds from t0 and its process group was killed.
    shortcut: the unmutated run has no limit, as gates.py has none"""
    try:
        rc = p.wait(timeout=None if limit is None else max(0.0, t0 + limit - time.monotonic()))
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        rc = None
    LIVE.discard(p)
    return rc, time.monotonic() - t0


def run(cmd, cwd, sel, timeout=None):
    return finish(*start(cmd, cwd, sel), timeout)


def jobs():
    """GUARDS_JOBS when it is a whole number from 1, else 1: runs at once are safe only when every guards command keeps its
    state inside the copy, which the project says by setting it (specter's tests/gates.sh passes the CPUs)."""
    v = os.environ.get("GUARDS_JOBS", "")
    return int(v) if v.isdigit() and int(v) > 0 else 1


def settings(specs):
    try:
        whole = json.loads((specs / "spec-kit.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        whole = {}
    cmds = whole.get("guards", {}) if isinstance(whole, dict) else None
    if not isinstance(cmds, dict) or not all(isinstance(v, str) and v.strip() for v in cmds.values()):
        raise Bad("%s/spec-kit.json: guards must be an object of NAME: command" % specs)
    return cmds


def check(root, picked, cmds, n=1):
    """Run the picked guards, n at once, each worker in a scratch copy of its own; return the result lines in pick order.
    Every selector's run with nothing removed is queued before any mutation, so a mutation never waits on a run that has
    not started. A mutated run starts at once; its limit, max(FLOOR_S, 10 x that run's seconds), counts from its own
    start, and a red unmutated run kills it: the case proves nothing."""
    made, free, lock, red, work = [], queue.Queue(), threading.Lock(), {}, []
    skip = lambda top, names: [n for n in names if n in (".git", "__pycache__") or nested(top, n)]

    def copy():  # a free scratch copy, or a new one: at most n exist, one per worker
        try:
            return free.get_nowait()
        except queue.Empty:
            with lock:
                made.append(tmp / ("tree%d" % len(made)))
                c = made[-1]
            shutil.copytree(str(root), str(c), symlinks=True, ignore=skip)
            return c

    def baseline(sid):  # red[sid] = [done, (exit code, seconds), why it could not run]; done is set either way
        try:
            c = copy()
            red[sid][1] = run(cmds[sid[0][0]], c, dict(sid))
            free.put(c)
        except Exception as err:  # noqa: BLE001 - its guards report it (known), none passes
            red[sid][2] = str(err)
        finally:
            red[sid][0].set()

    def known(sid):
        red[sid][0].wait()
        if red[sid][1] is None:
            raise Bad("%s: the run with nothing removed did not run: %s" % (" ".join("%s=%s" % kv for kv in sid), red[sid][2]))
        return red[sid][1]

    def guard(key, path, sel, text, mutated):
        sid, label = tuple(sel.items()), "%s %s" % (key, " ".join("%s=%s" % kv for kv in sel.items()))
        if not parses(path, mutated):
            return ("FAIL %s: red with nothing removed, so it proves nothing" % label if known(sid)[0] != 0
                    else "FAIL %s: the mutated file does not parse" % label)
        c = copy()
        try:
            (c / path).write_text(mutated, encoding="utf-8")
            p, t0, b = start(cmds[sid[0][0]], c, sel) + (None,)
            try:
                b = known(sid)
            finally:
                if b is None or b[0] != 0:  # no verdict, or the case is red anyway: this run proves nothing
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait()
                    LIVE.discard(p)
            if b[0] != 0:
                return "FAIL %s: red with nothing removed, so it proves nothing" % label
            rc, _ = finish(p, t0, max(FLOOR_S, 10 * b[1]))
        finally:
            (c / path).write_text(text, encoding="utf-8")
            free.put(c)
        return ("%s: bites (timeout)" % label if rc is None else "%s: bites (exit %d)" % (label, rc) if rc
                else "FAIL %s: still green with the line removed" % label)

    for key, path, line, sel in picked:  # every mutation is made, and refused, before anything runs
        text = (root / path).read_text(encoding="utf-8")
        work.append((key, path, sel, text, mutate(text, path, line)))
        red.setdefault(tuple(sel.items()), [threading.Event(), None, "stopped"])
    tmp = Path(tempfile.mkdtemp(prefix="guards-"))
    try:
        with ThreadPoolExecutor(n) as pool:
            for sid in red:
                pool.submit(baseline, sid)
            futures = [pool.submit(guard, *w) for w in work]
            # Short sleeps, not an untimed wait: Python runs stop() in this thread only, so a TERM the kernel hands a worker
            # thread is seen when this one wakes (#907)
            while not all(f.done() for f in futures):
                time.sleep(0.1)
            return [f.result() for f in futures]
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)


def main(argv):
    if "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0
    opts, flags, specs = {}, {"--all": False, "--list": False}, Path(__file__).resolve().parents[2]
    while argv:
        a = argv.pop(0)
        if a in flags:
            flags[a] = True
        elif a in ("--specs", "--base", "--only") and argv:
            opts[a] = argv.pop(0)
        else:
            print(USAGE, file=sys.stderr)
            return 2
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        if signal.getsignal(s) is not signal.SIG_IGN:
            signal.signal(s, stop)
    specs = Path(opts.get("--specs", specs)).resolve()
    root = specs.parent
    try:
        cmds, found = settings(specs), guards(root)
        for key, _, _, sel in found:
            if next(iter(sel)) not in cmds:
                raise Bad("%s: no guards command for %s in spec-kit.json" % (key, next(iter(sel))))
        if "--only" in opts:
            keys = opts["--only"].split()
            unknown = set(keys) - {g[0] for g in found}
            if unknown:
                raise Bad("--only: no guard at " + " ".join(sorted(unknown)))
            picked = [g for g in found if g[0] in keys]
        elif flags["--all"]:
            picked = found
        else:
            # shortcut: a change to the case's test alone does not select its guard; run --all when a test changes
            lines = changed(root, opts.get("--base") or default_base(root))
            picked = [g for g in found if (g[1], g[2]) in lines]
        if flags["--list"]:
            print("\n".join(g[0] for g in picked)) if picked else None
            return 0
        out = check(root, picked, cmds, jobs())
    except Bad as err:
        print("guards: %s" % err, file=sys.stderr)
        return 2
    fails = sum(l.startswith("FAIL") for l in out)
    print("\n".join(out + ["guards: %d run, %d FAIL" % (len(picked), fails)]))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
