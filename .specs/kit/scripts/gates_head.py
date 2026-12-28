"""gates.py --head SHA --base REF (see gates.py's usage): the head's copy beside the clone, the reaping of copies a killed run
left, and the green marker the pre-push hook reads. Split out of gates.py for its line budget (#804); gates.py's main loads it
through sibling() and passes itself as `g`, so a stop's signal reaches the rows this run started. Python 3.8+, stdlib only."""
import fcntl
import os
import shutil
import signal
import sys
import tempfile
import time
from pathlib import Path

STALE = 60  # seconds: a younger copy may belong to a run that has not locked it yet


def run(g, specs, rules, head, base, ref, full):
    """The --head run: gate commit `head` as it is, in a detached worktree under <git common dir>/specter/heads/, once `git merge-tree`
    shows it merges onto `base` without conflict (base also names the green marker); the exit code gate_table returns, or 2 when refused."""
    top = g.git(specs, "rev-parse", "--show-toplevel")
    if top.returncode:
        return g.refuse(str(specs) + " is not in a git repository: --head needs one")
    top = Path(top.stdout.strip()).resolve()
    shas = [g.git(top, "rev-parse", "--verify", "--quiet", "--end-of-options", x + "^{commit}") for x in (head, base)]
    for name, x, r in zip(("--head", "--base"), (head, base), shas):
        if r.returncode:
            return g.refuse(name + " " + x + " is not a commit here (fetch it first)")
    sha, base_sha = (r.stdout.strip() for r in shas)
    if ref is not None:  # resolved here: HEAD or @{u} inside the copy would name the copy's own
        r = g.git(top, "rev-parse", "--verify", "--quiet", "--end-of-options", ref + "^{commit}")
        ref = ref if r.returncode else r.stdout.strip()
    merge = g.git(top, "merge-tree", "--write-tree", base_sha, sha)
    if merge.returncode == 1:
        return g.refuse(sha + " conflicts with " + base + ": rebase first")
    if merge.returncode:
        return g.refuse("git merge-tree " + base + " " + sha + " failed: " + (merge.stderr.strip() or str(merge.returncode)))
    try:  # the table's place in the copy; a table outside the repository is not the head's own
        where = [p.relative_to(top) for p in (specs, rules, specs.parent)]
    except ValueError:
        return g.refuse("--head needs the project (the folder holding --specs) and --file inside " + str(top))
    copy = None
    try:
        common = g.git(top, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if common.returncode:
            return g.refuse("git rev-parse --git-common-dir failed: " + common.stderr.strip())
        heads = Path(common.stdout.strip()) / "specter" / "heads"  # beside the clone: a Docker VM shares $HOME, not $TMPDIR (#765)
        heads.mkdir(parents=True, exist_ok=True)
        reap(g, top, heads)
        copy = Path(tempfile.mkdtemp(prefix="gates-" + sha[:7] + "-", dir=str(heads))).resolve()
        lock(copy)
        add = g.git(top, "worktree", "add", "--detach", str(copy), sha)
        if add.returncode:
            return g.refuse("git worktree add failed: " + add.stderr.strip())
        before = g.tree(copy / where[2])
        rc = g.gate_table(*[copy / p for p in where] + [ref], trusted=specs)
        # a scoped run vouches when it ran every row or the docs rows, its scope taken against the marker's base (#656)
        vouch = full and g.VOUCHES[0] and ref in (None, base_sha)
        if rc == 0 and vouch and g.tree(copy / where[2]) == before:  # a row that changed the tree did not test the tree it names
            mark_green(g, top, sha, base_sha, where[1], (specs, copy / where[0]))
        return rc
    finally:
        for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):  # a second stop must not cut the cleanup short
            signal.signal(s, signal.SIG_IGN)
        if copy:
            g.git(top, "worktree", "remove", "--force", "--force", str(copy))  # twice: a stopped `add` leaves it locked
            shutil.rmtree(str(copy), ignore_errors=True)
        g.git(top, "worktree", "prune")


def lock(copy):
    """Hold an exclusive flock on the copy while this run lives: what reap() reads; the OS frees it on any exit, SIGKILL too.
    No flock on a folder (NFS): run unlocked, reap() keeps what it cannot lock, and the descriptor is closed (#804)."""
    try:
        fd = os.open(str(copy), os.O_RDONLY)
    except OSError:
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
    except OSError:
        os.close(fd)


def reap(g, top, heads):
    """Remove the copies of --head runs that are gone (#774): a SIGKILL skips the cleanup, so a full checkout and its build
    output stay in .git and registered. A live run holds a flock on its copy; an unlocked copy under STALE seconds old is
    kept, since its run may sit between creating and locking it. Any lock error keeps the copy."""
    for d in heads.glob("gates-*"):
        try:
            if d.is_symlink() or not d.is_dir() or time.time() - d.stat().st_mtime < STALE:  # a link is never followed
                continue
            fd = os.open(str(d), os.O_RDONLY)
        except OSError:
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            continue
        g.git(top, "worktree", "remove", "--force", "--force", str(d))
        shutil.rmtree(str(d), ignore_errors=True)
        os.close(fd)
        print("gates: removed the copy of a --head run that is gone: " + d.name, file=sys.stderr)


def mark_green(g, top, sha, base_sha, rules, specs_dirs):
    """Write the empty marker .githooks/pre-push looks for: `<tree>-<merge base>-<Gates table blob>` of a head that passed a
    full default run, so a tree is gated once. Nothing is written when a variable gates_partial_env lists is set (that run
    gated less than the table says) or when any git lookup fails: the hook then runs the gates."""
    try:
        # the union of the invoking checkout's list and the head's, so a head cannot narrow its own
        if any(v in os.environ for d in specs_dirs for v in g.listed(d, "gates_partial_env", '["GUARDS"]')):
            return
    except ValueError:
        return
    name = [g.git(top, *a) for a in (("rev-parse", sha + "^{tree}"), ("merge-base", sha, base_sha), ("rev-parse", sha + ":" + rules.as_posix()))]
    common = g.git(top, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common.returncode or any(r.returncode or not r.stdout.strip() for r in name):
        return
    try:
        green = Path(common.stdout.strip()) / "specter" / "green"
        green.mkdir(parents=True, exist_ok=True)
        (green / "-".join(r.stdout.strip() for r in name)).touch()
    except OSError:  # no marker, so the hook gates again: slower, never wrong
        pass
