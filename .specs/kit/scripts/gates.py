#!/usr/bin/env python3
"""Run the project's gates in order and print a summary block for the PR description. Python 3.8+, stdlib only.

Usage: python3 .specs/kit/scripts/gates.py [--specs DIR] [--file PATH] [--head SHA --base REF] [--scope REF] | --help
       default DIR = the .specs/ this script is installed in; default PATH = DIR/steering/spec-rules.md

--head SHA --base REF gates an exact commit, never the working tree. The caller fetches REF first (no network call
        here). Both must resolve to commits, and --head needs --base: else exit 2, nothing run. `git merge-tree
        --write-tree REF SHA` runs first: a conflict prints `gates: <sha> conflicts with <REF>: rebase first. Nothing
        run` and exits 2. Otherwise a detached worktree of SHA is added under `<git common dir>/specter/heads/` (`gates-<sha7>-*`), the table at
        DIR and PATH's place in that copy (the head's own table) runs there with the copy as root, and the copy is
        removed and `git worktree prune` run on every exit: green, red, an exception, SIGTERM or Ctrl-C (not SIGKILL).
TERM, Ctrl-C or HUP (either mode) sends TERM to every running row's process tree; gates.py exits 128+N once the
        rows end, and a second one kills them. Rows stay in gates.py's process group, so a group kill reaches them too.

It executes, with `sh -c` from the project root, every command in that Gates table and nothing else: whoever can edit
the table decides what runs. Treat the table like code, and read it before running gates.py on a branch you didn't write.

Reads the first table whose header has a Gate and a Command column (a # column is optional and joins the label).
Each row's Command cell holds exactly one `code span`: that is the command, with \\| read as |. Commands run with
`sh -c` from the folder holding .specs/, in table order (lanes aside, below). Each prints `<< <label>: exit <rc> in <n>s` on
stderr when it ends.
Exit 0: all green; stdout gets a `### Gates` block: one line per gate (`pass (<last meaningful output line>)`), then
        `tree changed during gates` when a gate changed git status or the diff against HEAD, then
        `started at: <sha>[+dirty]`, taken before the first row, then `commit: <sha>[+dirty]`, taken after the gates ran
        (`none` outside git), then `verdict: ready (N passed)`.
        ready.py refuses a block whose gates changed the tree: the commit is not what they checked. Stdin is closed.
        With GATES_PASS_OUTPUT set (the factory's gate container sets it), each row's output, cut to its last PASS_MAX
        characters and indented two spaces, goes to stderr under `== <label>: output ==` before the block: the record of what
        a green run ran (#770).
Exit 1: a gate failed; gates not yet started don't run. stdout gets the same block with `FAIL (exit N)` and `not run` rows and
        `verdict: not ready (F failed, R not run)`; the failing output and `GATE FAILED: <gate> (exit N)` go to stderr.
Opt-in parallel lanes: `"gates_parallel": ["G3", "G6"]` in <specs>/spec-kit.json (ids = the first word of the gate's label)
        runs those rows together, as one step after every other row (which run first, in table order, so a cheap red row
        stops the run before the slow ones start); the block keeps table order. A failure outside the group leaves the rest
        and the group `not run`; one in the group lets the rest of the group finish. A row outside the group may not read a
        lane's output. A lane that
        yields no result counts as FAIL. List only gates that share no writable path (temp dirs, caches, ports). Default:
        every row runs in order.
--head also writes an empty marker `<git common dir>/specter/green/<tree>-<merge base>-<Gates table blob>` after a full
        default run: no --file, every row exit 0, the copy unchanged, none of the `gates_partial_env` variables set
        (spec-kit.json, the invoking checkout's list and the head's together). The pre-push
        hook skips a tree it names.
--scope REF (either mode) runs only the rows the changed paths can affect: the paths of `git diff` from the merge base of
        REF and HEAD (or REF itself when there is none) to the tree, plus untracked files, from the repo top. A row whose
        optional `Runs on` cell holds no code span always runs; one with globs runs when a glob matches a path (tiers.py's
        `hit`). Every row runs when there is no changed path, REF is not a commit, git fails, a path matches no glob of any
        row, or a path is the table file or a kit `gates.py`, `tiers.py` or `spec_lint.py`. The scope is fixed before the
        first row; other rows print `skipped (out of scope)`, a `- scope:` line goes above `started at`, a green verdict
        reads `ready (K passed, S out of scope)` when it skipped any. A scoped run never writes the green marker.
Exit 2: no file, no table, a row without exactly one code span, an empty or repeated gate label, or a template placeholder (`<...>`) left in. Nothing
        runs: commands are never guessed.
"""
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PASS_MAX = 200_000  # a passing row's output kept under GATES_PASS_OUTPUT: a build's test counts, never the 10 MB gate cap
sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__: the kit folder is a trust path, so a .pyc there trips the trust check


def evidence(output):
    """The line a passing gate is quoted by: the last one with a letter or digit once a leading `[INFO]`-style tag is dropped
    (so never a blank, `[INFO] ----` or `=====`), and not one scan_text.py flags (a test library's notice to agents often ends
    the output). If every such line is flagged, or there is none, `exit 0` (v100 section 29b): no flagged text is quoted."""
    lines = [l.strip() for l in output.splitlines() if re.search(r"[A-Za-z0-9]", re.sub(r"^\s*\[\w+\]", "", l))]
    try:
        clean = [l for l in lines if not sibling("scan_text").scan(l, [])]
    except Exception:  # noqa: BLE001 - no scanner here: the PR text screen still runs on the line
        clean = lines
    return (clean or ["exit 0"])[-1]


def sibling(name):
    """A kit script beside this one, by path: gates.py also runs with -I, which has no script directory on sys.path."""
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def split_row(line):
    """The cells of one table row, trimmed, with \\| read as |."""
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def gate_rows(text, globs=False):
    """[(label, command)] from the first Gate/Command table, or None when there is none; with globs, [(label, command,
    globs)], the globs being the code spans of an optional `Runs on` cell (() without one). Raises ValueError on a row
    whose Command cell doesn't hold exactly one code span, or whose label is empty or already used."""
    head, rows = None, []
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            if rows:
                break
            head = None
            continue
        cells = split_row(line)
        if head is None:
            head = [c.lower() for c in cells]
            if not ("gate" in head and "command" in head):
                head = False
            continue
        if not head or set("".join(cells)) <= set("-: "):
            continue
        get = lambda name: cells[head.index(name)] if name in head and head.index(name) < len(cells) else ""
        label = " ".join(x for x in (get("#"), get("gate")) if x)
        spans = re.findall(r"`([^`]+)`", get("command"))
        if len(spans) != 1:
            raise ValueError("gate '" + label + "' needs exactly one `command` in its Command cell, found " + str(len(spans)))
        if re.fullmatch(r"<[^<>]*>", spans[0].strip()):
            raise ValueError("gate '" + label + "' still holds the template placeholder " + spans[0])
        if not label or label in [r[0] for r in rows]:
            raise ValueError("gate label '" + label + "' is " + ("already used by an earlier row" if label else "empty") + ": each row needs its own")
        rows.append((label, spans[0]) + ((tuple(re.findall(r"`([^`]+)`", get("runs on"))),) if globs else ()))
    return rows or None


def table(specs):
    """steering/spec-rules.md's Gates rows ([] without a table) and why this script would refuse them (None if it would not)."""
    rules = Path(specs) / "steering" / "spec-rules.md"
    try:
        return (gate_rows(rules.read_text()) or [] if rules.is_file() else []), None
    except ValueError as e:
        return [], str(e) + "; write a | inside a command as \\|"

def tree(root):
    """git status plus the diff against HEAD: what a run must leave as it found.
    shortcut: an untracked file's content is not compared, only its name; add it if a gate edits untracked files."""
    run = lambda *a: subprocess.run(["git", "-C", str(root)] + list(a), capture_output=True).stdout
    return run("rev-parse", "HEAD") + run("status", "--porcelain") + run("diff", "HEAD")


def commit(root):
    sha = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    if sha.returncode:
        return "none"
    dirty = subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
    return sha.stdout.strip() + ("+dirty" if dirty else "")


def changed(root, ref):
    """(paths, merge base) of the tree at root against REF, every path from the repo top; (None, why) when git fails."""
    top = git(root, "rev-parse", "--show-toplevel")
    sha = git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{commit}")
    if top.returncode or sha.returncode:
        return None, ref + " is not a commit here"
    top, sha = top.stdout.strip(), sha.stdout.strip()  # only the 40-hex sha from here on, never REF
    mb = git(top, "merge-base", sha, "HEAD")
    if mb.returncode not in (0, 1):
        return None, "git merge-base failed"
    base = mb.stdout.strip() or sha  # no merge base: a shallow export holding the base and the head
    diff = git(top, "diff", "--no-renames", "--no-relative", "--ignore-submodules=none", "--name-only", "-z", base, "--")
    new = git(top, "ls-files", "--others", "--exclude-standard", "--full-name", "-z")
    if diff.returncode or new.returncode:
        return None, "git diff failed"
    return sorted({p for p in (diff.stdout + new.stdout).split("\0") if p}), base


RULES = tuple("/kit/scripts/" + n for n in ("gates.py", "tiers.py", "spec_lint.py"))


def scope(rows, paths, rules):
    """(labels, why) for rows [(label, command, globs)] and the changed paths: the always rows plus each row a path hits,
    why None; or every label and why: no path, tiers.py not loading, a rules change (the table file `rules`, a path
    from the top or None, or a kit script that reads it), or a path no glob claims."""
    every = [r[0] for r in rows]
    if not paths:
        return every, "no changed path"
    try:
        tiers = sibling("tiers")
    except Exception as err:  # noqa: BLE001 - no matcher: every row, never a skipped one
        return every, "tiers.py did not load: " + str(err)
    hit, key = tiers.hit, tiers.key  # folded as hit folds: KIT/Scripts/Gates.py is gates.py on APFS
    for p in paths:
        if (rules and key(p) == key(rules)) or key("/" + p).endswith(tuple(key(r) for r in RULES)):
            return every, "rules change " + p
    claimed = [g for r in rows for g in r[2]]
    for p in paths:
        if not hit(p, claimed):
            return every, "unclaimed path " + p
    return [l for l, _, g in rows if not g or any(hit(p, g) for p in paths)], None


def scope_line(rows, root, rules, ref):
    """(labels to run, the `- scope:` line) for --scope REF, taken before the first row runs; every label on any error."""
    try:
        paths, base = changed(root, ref)
        if paths is None:
            labels, why = [r[0] for r in rows], base
        else:
            top = Path(git(root, "rev-parse", "--show-toplevel").stdout.strip()).resolve()
            rel = rules.relative_to(top).as_posix() if top in rules.parents else None
            labels, why = scope(rows, paths, rel)
    except Exception as err:  # noqa: BLE001 - undecodable git output and the like: every row
        labels, why = [r[0] for r in rows], "scope failed: " + str(err)
    if why:
        return labels, "- scope: every row (" + why + ")"
    return labels, "- scope: %d changed paths since %s; %d of %d rows" % (len(paths), base[:7], len(labels), len(rows))


LIVE, STOPPING = set(), []  # the rows running now; the signals stop() got. stop() takes no lock: set add, discard and
# list() are atomic under the GIL, and a lock held by the main thread it interrupts would deadlock it


def execute(root, label, cmd):
    sys.stderr.write(">> " + label + ": " + cmd + "\n")  # one write a line: lanes print from threads
    t0 = time.monotonic()
    # stdin closed: a gate that prompts fails instead of hanging. shortcut: no timeout, add one if a gate can hang
    p = None
    try:  # shortcut: a stop that lands inside Popen itself leaves that one row unsignalled; close it if it ever bites
        p = subprocess.Popen(["sh", "-c", cmd], cwd=str(root), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        LIVE.add(p)
        if STOPPING:  # stop() ran between this row's start and its registration
            signal_rows([p], signal.SIGTERM)
        out = p.communicate()[0]
    except BaseException:  # a stop: drain and wait, so the row's own TERM trap (a container's removal) finishes first
        if p is not None:
            if p not in LIVE:  # stop() ran before the registration, so it did not reach this row
                signal_rows([p], signal.SIGTERM)
            p.communicate()
        raise
    finally:
        LIVE.discard(p)
    sys.stderr.write("<< %s: exit %d in %ds\n" % (label, p.returncode, round(time.monotonic() - t0)))  # what to work on next (#338)
    return subprocess.CompletedProcess(cmd, p.returncode, stdout=out)


def signal_rows(rows, sig):
    """Send sig to each row's shell and every process below it, from one `ps` snapshot: the shell runs its own trap (a
    container's removal) and its children stop too. Not the process group: the caller of gates.py may share it."""
    try:
        ps = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True).stdout
    except OSError:  # no ps (a slim container): the shells still get it, and a group kill still reaches the rest
        ps = ""
    kids = {}
    for line in ps.splitlines():
        pair = line.split()
        if len(pair) == 2 and all(x.isdigit() for x in pair):
            kids.setdefault(int(pair[1]), []).append(int(pair[0]))
    tree = [p.pid for p in rows]
    for pid in tree:  # grows while it walks: breadth first down the snapshot
        tree += kids.get(pid, [])
    for pid in tree:
        try:
            os.kill(pid, sig)
        except OSError:  # gone already
            pass


def lane(root, label, cmd):
    """execute() for a parallel lane: a lane that cannot even start is a FAIL, never a missing (green) row."""
    try:
        return execute(root, label, cmd)
    except Exception as err:  # noqa: BLE001
        return subprocess.CompletedProcess(cmd, 1, stdout="gates: lane did not run: " + str(err) + "\n")


def listed(specs, key, example):
    """The strings spec-kit.json lists under `key` (none when the file is absent); ValueError when it is not a list of
    strings."""
    try:
        ids = json.loads((specs / "spec-kit.json").read_text()).get(key, [])
    except (OSError, ValueError, AttributeError):
        return set()
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        raise ValueError(key + " must be a list of strings such as " + example)
    return set(ids)


def parallel_ids(specs):
    """The gate ids spec-kit.json lists under gates_parallel."""
    return listed(specs, "gates_parallel", '["G3", "G6"]')


USAGE = "usage: gates.py [--specs DIR] [--file PATH] [--head SHA --base REF] [--scope REF] | --help"


def refuse(msg):
    print("gates: " + msg + ". Nothing run", file=sys.stderr)
    return 2


def git(top, *args):
    return subprocess.run(["git", "-C", str(top)] + list(args), stdin=subprocess.DEVNULL, capture_output=True, text=True)


def stop(signum, frame):
    """TERM, Ctrl-C or HUP: send TERM to every running row's process tree (TERM, as a shell's background jobs ignore INT),
    then exit, so the copy's `finally` runs once the rows end. A second one kills the rows, for a row that ignores TERM."""
    sig = signal.SIGKILL if STOPPING else signal.SIGTERM
    STOPPING.append(signum)
    signal_rows(list(LIVE), sig)
    raise SystemExit(128 + signum)


def main(argv):
    if "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0
    specs = Path(__file__).resolve().parents[2]
    rules, head, base, ref = None, None, None, None
    for flag in ("--specs", "--file", "--head", "--base", "--scope"):
        if flag in argv:
            i = argv.index(flag)
            if i + 1 >= len(argv):
                return refuse(USAGE)
            value, argv = argv[i + 1], argv[:i] + argv[i + 2:]
            if flag == "--scope":
                ref = value
            elif flag == "--head" or flag == "--base":
                head, base = (value, base) if flag == "--head" else (head, value)
            else:
                specs, rules = (Path(value).resolve(), rules) if flag == "--specs" else (specs, Path(value).resolve())
    if argv:
        return refuse("unknown argument(s) " + " ".join(argv) + "; " + USAGE)
    full = rules is None and ref is None  # only the project's whole table makes a run the one a marker may vouch for
    rules = rules or specs / "steering" / "spec-rules.md"
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):  # a signal the caller ignores (nohup) stays ignored
        if signal.getsignal(s) is not signal.SIG_IGN:
            signal.signal(s, stop)
    if head is None and base is None:
        return gate_table(specs, rules, specs.parent, ref)
    if head is None or base is None:
        return refuse("--head and --base go together; " + USAGE)
    top = git(specs, "rev-parse", "--show-toplevel")
    if top.returncode:
        return refuse(str(specs) + " is not in a git repository: --head needs one")
    top = Path(top.stdout.strip()).resolve()
    shas = [git(top, "rev-parse", "--verify", "--quiet", "--end-of-options", x + "^{commit}") for x in (head, base)]
    for name, x, r in zip(("--head", "--base"), (head, base), shas):
        if r.returncode:
            return refuse(name + " " + x + " is not a commit here (fetch it first)")
    sha, base_sha = (r.stdout.strip() for r in shas)
    if ref is not None:  # resolved here: HEAD or @{u} inside the copy would name the copy's own
        r = git(top, "rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{commit}")
        ref = ref if r.returncode else r.stdout.strip()
    merge = git(top, "merge-tree", "--write-tree", base_sha, sha)
    if merge.returncode == 1:
        return refuse(sha + " conflicts with " + base + ": rebase first")
    if merge.returncode:
        return refuse("git merge-tree " + base + " " + sha + " failed: " + (merge.stderr.strip() or str(merge.returncode)))
    try:  # the table's place in the copy; a table outside the repository is not the head's own
        where = [p.relative_to(top) for p in (specs, rules, specs.parent)]
    except ValueError:
        return refuse("--head needs the project (the folder holding --specs) and --file inside " + str(top))
    copy = None
    try:
        common = git(top, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if common.returncode:
            return refuse("git rev-parse --git-common-dir failed: " + common.stderr.strip())
        heads = Path(common.stdout.strip()) / "specter" / "heads"  # beside the clone: a Docker VM shares $HOME, not $TMPDIR (#765)
        heads.mkdir(parents=True, exist_ok=True)
        copy = Path(tempfile.mkdtemp(prefix="gates-" + sha[:7] + "-", dir=str(heads))).resolve()
        add = git(top, "worktree", "add", "--detach", str(copy), sha)
        if add.returncode:
            return refuse("git worktree add failed: " + add.stderr.strip())
        before = tree(copy / where[2])
        rc = gate_table(*[copy / p for p in where] + [ref])
        if rc == 0 and full and tree(copy / where[2]) == before:  # a row that changed the tree did not test the tree it names
            mark_green(top, sha, base_sha, where[1], (specs, copy / where[0]))
        return rc
    finally:
        for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):  # a second stop must not cut the cleanup short
            signal.signal(s, signal.SIG_IGN)
        if copy:
            git(top, "worktree", "remove", "--force", "--force", str(copy))  # twice: a stopped `add` leaves it locked
            shutil.rmtree(str(copy), ignore_errors=True)
        git(top, "worktree", "prune")


def mark_green(top, sha, base_sha, rules, specs_dirs):
    """Write the empty marker .githooks/pre-push looks for: `<tree>-<merge base>-<Gates table blob>` of a head that passed a
    full default run, so a tree is gated once. Nothing is written when a variable gates_partial_env lists is set (that run
    gated less than the table says) or when any git lookup fails: the hook then runs the gates."""
    try:
        # the union of the invoking checkout's list and the head's, so a head cannot narrow its own
        if any(v in os.environ for d in specs_dirs for v in listed(d, "gates_partial_env", '["GUARDS"]')):
            return
    except ValueError:
        return
    name = [git(top, *a) for a in (("rev-parse", sha + "^{tree}"), ("merge-base", sha, base_sha), ("rev-parse", sha + ":" + rules.as_posix()))]
    common = git(top, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common.returncode or any(r.returncode or not r.stdout.strip() for r in name):
        return
    try:
        green = Path(common.stdout.strip()) / "specter" / "green"
        green.mkdir(parents=True, exist_ok=True)
        (green / "-".join(r.stdout.strip() for r in name)).touch()
    except OSError:  # no marker, so the hook gates again: slower, never wrong
        pass


def gate_table(specs, rules, root, ref=None):
    """Run the Gates table at `rules` from `root` and print the block; the exit code. With ref, only the --scope rows."""
    try:
        table = gate_rows(rules.read_text(), globs=True)
    except OSError:
        return refuse("no " + str(rules))
    except ValueError as err:
        return refuse(str(rules) + ": " + str(err))
    if not table:
        return refuse("no Gates table (| # | Gate | Command |) in " + str(rules) + "; add one, see .specs/kit/templates/steering/spec-rules.md")
    try:
        par = parallel_ids(specs)
    except ValueError as err:
        return refuse(str(specs / "spec-kit.json") + ": " + str(err))
    summary, failed, nfail = [], 0, 0
    if not root.is_dir():
        return refuse("no project folder " + str(root))
    pairs = [r[:2] for r in table]
    labels, line = scope_line(table, root, rules, ref) if ref is not None else ([l for l, _ in pairs], "")
    before, started = tree(root), commit(root)
    rows, out = [r for r in pairs if r[0] in labels], len(pairs) - len(labels)
    group = [r for r in rows if r[0].split()[0] in par]
    runs = {}
    for label, cmd in [r for r in rows if r not in group]:  # the rows outside the lanes first: the lanes hold the slow ones (#658)
        runs[label] = execute(root, label, cmd)
        if runs[label].returncode:
            break
    if group and not any(r.returncode for r in runs.values()):  # then the whole group at once
        with ThreadPoolExecutor(len(group)) as pool:
            runs.update(zip([l for l, _ in group], pool.map(lambda r: lane(root, *r), group)))
    for label, _ in pairs:  # the block keeps table order
        run = runs.get(label)
        if label not in labels:
            summary.append("- " + label + ": skipped (out of scope)")
            continue
        if run is None:
            summary.append("- " + label + ": not run")
            continue
        if run.returncode:
            sys.stderr.write(run.stdout)
            print("GATE FAILED: " + label + " (exit " + str(run.returncode) + ")", file=sys.stderr)
            failed, nfail = failed or run.returncode, nfail + 1
            summary.append("- " + label + ": FAIL (exit " + str(run.returncode) + ")")
            continue
        summary.append("- " + label + ": pass (" + evidence(run.stdout) + ")")
    skipped = sum(l.endswith(": not run") for l in summary)  # a gate's output sits inside "pass (...)", so it can't end so
    passed = "ready (%d passed%s)" % (len(summary) - out, ", %d out of scope" % out if out else "")
    verdict = "not ready (%d failed, %d not run)" % (nfail, skipped) if failed else passed
    if not failed and os.environ.get("GATES_PASS_OUTPUT"):  # red keeps only the failing output: the fix round and escalation read it
        for label in [l for l, _ in pairs if l in runs]:
            o = runs[label].stdout
            body = "".join("  " + l for l in o[-PASS_MAX:].splitlines(True))  # indented: no row line reads as a Gates block or verdict
            sys.stderr.write("== %s: output%s ==\n%s\n" % (label, " (its last %d characters)" % PASS_MAX if len(o) > PASS_MAX else "", body))
    moved = "\n- tree changed during gates" if tree(root) != before else ""
    print("### Gates\n" + "\n".join(summary) + moved + ("\n" + line if line else "") + "\n- started at: " + started
          + "\n- commit: " + commit(root) + "\n- verdict: " + verdict)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
