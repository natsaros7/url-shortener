#!/usr/bin/env python3
"""The bar into the default branch in one command (#656): bring the PR up to date by a clean merge of its base, gate that
merge, fill and check the PR body, run provenance, and print the merge line only while the base tip is still an ancestor
of the gated head, so GitHub's merge makes the tree that was gated. Python 3.8+, stdlib, git and the gh CLI.

Usage: python3 .specs/kit/scripts/main_bar.py PR --repo OWNER/NAME --review FILE [--specs DIR] [--out DIR] [--rounds N]
       run it in a clone of the base (its kit scripts and Gates table are the trusted ones), never the PR's own checkout.
       FILE = the review block, with one `- reviewed at:` line and one `- gates at <sha>: rc <n> (run by <who>)` line;
       DIR = the .specs/ that gates.py and provenance.py read (default: the .specs/ this script is installed in);
       --out: where <PR>-gates.md and <PR>-review.md go (default: a new temporary folder); --rounds: at most N rounds (3).

Each round:
1. One REST read of the PR: refused unless it is open and its head is in OWNER/NAME. git fetch of the base and the head.
2. The base tip an ancestor of the head: M is the head. Else M is a new commit holding the tree `git merge-tree
   --write-tree` makes of the base tip and the head, parents the head then the base tip, pushed to the PR's branch
   as a fast-forward, never forced. A conflict or a push the remote rejects is refused, the branch unchanged.
3. gates.py --specs DIR --head M --base origin/<base> --scope origin/<base>, its stdout into <out>/<PR>-gates.md.
   Then a fresh fetch of the base: a tip no longer in M's history starts the next round (the base moved meanwhile).
4. The review file into <out>/<PR>-review.md, its `- gates at` line (refused unless it reads rc 0) now naming M and
   `run by main_bar.py`.
5. Once the PR's REST head is M (up to 60 s): pr_body.py fill, pr_body.py check, a fetch of the base, provenance.py
   <PR>. Provenance carries the review to M only across clean merges of the base; a hand edit or a resolved conflict
   needs a new review.
6. A last fetch of the base: its tip still in M's history prints provenance's PASS line (it names the merge command)
   and exits 0; GitHub's merge then makes the gated tree. The line pins the head, not the base: merge right away, since
   a base that moves after the print lands a merge nobody gated. Else the next round starts at step 1.
A pre-push hook that gates the checked-out commit refuses the push of M (its message is printed): this command gates M
itself before any merge line, so run it with such a hook skipped (specter's: SPECTER_SKIP_GATES=1).
Each tool runs as a child process: the first that fails ends the run with its output. Nothing after it runs.
Exit 0: ready, the merge line printed. 1: refused, a red gate or a failed check (the reason above), or out of rounds.
2: a bad argument, a git or gh failure, or a tool that exited 2."""
import argparse
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__ (guarded path)
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _lib import REPO, Fail, git, pr_facts  # noqa: E402

GATES_AT = re.compile(r"- gates at [0-9a-f]{7,40}: rc (\d+) \(run by [^)]+\)\s*")


class Refused(Exception):
    pass


def tool(name, *args):
    """A sibling kit script's stdout; its stderr streams through. Refused on exit 1, Fail on any other non-zero exit."""
    r = subprocess.run([sys.executable, str(HERE / name), *map(str, args)], stdout=subprocess.PIPE,
                       stdin=subprocess.DEVNULL, text=True)
    if r.returncode:
        raise (Refused if r.returncode == 1 else Fail)("%s exited %d:\n%s" % (name, r.returncode, r.stdout.strip()))
    return r.stdout


def review_for(text, m):
    """The review text with its one `- gates at` line now naming m and this run; Refused unless there is exactly one, and
    it read rc 0 (a review of a red head is not carried to a green one)."""
    lines = text.split("\n")
    at = [i for i, l in enumerate(lines) if GATES_AT.fullmatch(l)]
    if len(at) != 1:
        raise Refused("the review file needs exactly one `- gates at <sha>: rc <n> (run by <who>)` line, found %d" % len(at))
    if GATES_AT.fullmatch(lines[at[0]]).group(1) != "0":
        raise Refused("the review's gates line reads %r: review the head again once it is green" % lines[at[0]].strip())
    lines[at[0]] = "- gates at %s: rc 0 (run by main_bar.py)" % m[:12]
    return "\n".join(lines)


def fetch(*refs):
    git("fetch", "-q", "origin", *["+refs/heads/%s:refs/remotes/origin/%s" % (r, r) for r in refs])


def tip(ref):
    return git("rev-parse", "--verify", "refs/remotes/origin/%s^{commit}" % ref)[1]


def behind(base_sha, head):
    """True when the base tip is not in the head's history."""
    return git("merge-base", "--is-ancestor", base_sha, head, ok=(0, 1))[0] == 1


def bring_up(a, f):
    """Step 2: the head to gate (the PR's own, or a pushed merge of the base into it)."""
    # shortcut: origin is taken to be --repo (its branch tip must equal the REST head); check the remote's URL if a bar
    # ever runs in a clone whose origin is a fork
    b, h = tip(f["base"]), tip(f["ref"])
    if h != f["sha"]:
        raise Refused("the PR head moved during the read (%s, then %s): run again" % (f["sha"][:12], h[:12]))
    if not behind(b, h):
        print("main_bar: #%d: %s is already in %s; gating %s" % (a.pr, f["base"], f["ref"], h[:12]))
        return h
    rc, out = git("merge-tree", "--write-tree", b, h, ok=(0, 1))
    if not rc and not out:
        raise Fail("git merge-tree printed no tree")
    if rc:
        raise Refused("%s conflicts with %s at %s: merge it on the branch by hand, then review the result"
                      % (h[:12], f["base"], b[:12]))
    m = git("commit-tree", out.splitlines()[0], "-p", h, "-p", b, "-m", "Merge %s into %s" % (f["base"], f["ref"]))[1]
    r = subprocess.run(["git", "push", "-q", "origin", "%s:refs/heads/%s" % (m, f["ref"])], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)  # never forced: a branch that moved since the fetch is rejected
    if r.returncode:  # a pre-push hook that gates the checked-out commit refuses this too (specter: SPECTER_SKIP_GATES=1)
        raise Refused("the push of %s to %s was refused: %s" % (m[:12], f["ref"], r.stderr.strip()[-400:]))
    print("main_bar: #%d: merged %s (%s) into %s as %s, pushed" % (a.pr, f["base"], b[:12], f["ref"], m[:12]))
    return m


def moved(n, base, m):
    """Fetch the base: True (and say so) when its tip is no longer in m's history, so the round starts again."""
    fetch(base)
    b = tip(base)
    if behind(b, m):
        print("main_bar: round %d: %s moved to %s; merging it again" % (n, base, b[:12]))
        return True
    return False


def wait_head(a, h, m):
    """Wait until GitHub reports m as the head (h, the head before the push, while it lags); another head is refused."""
    for _ in range(30):
        sha = pr_facts(a.repo, a.pr)["sha"]
        if sha == m:
            return
        if sha != h:
            raise Refused("#%d's head is now %s, not %s: someone pushed; run again" % (a.pr, sha[:12], m[:12]))
        time.sleep(2)
    raise Fail("GitHub still does not report %s as the head of #%d" % (m[:12], a.pr))


def bar(a, review):
    out = Path(a.out or tempfile.mkdtemp(prefix="main_bar-"))
    out.mkdir(parents=True, exist_ok=True)
    gates_file, review_file = out / ("%d-gates.md" % a.pr), out / ("%d-review.md" % a.pr)
    review_for(review, "0" * 40)  # refuse a review file with no gates line before anything is pushed
    for n in range(1, a.rounds + 1):
        f = pr_facts(a.repo, a.pr)
        if f["state"] != "open":
            raise Refused("#%d is %s, not open" % (a.pr, f["state"]))
        if f["repo"] != a.repo:
            raise Refused("#%d's head is in %s, not %s: this command pushes only to %s" % (a.pr, f["repo"], a.repo, a.repo))
        fetch(f["base"], f["ref"])
        h, m = f["sha"], bring_up(a, f)
        gates_file.write_text(tool("gates.py", "--specs", a.specs, "--head", m, "--base", "origin/" + f["base"],
                                   "--scope", "origin/" + f["base"]))
        print("main_bar: gates at %s: rc 0 (%s)" % (m[:12], gates_file))
        if moved(n, f["base"], m):
            continue
        review_file.write_text(review_for(review, m))
        wait_head(a, h, m)
        for args in (("fill", "--repo", a.repo, "--pr", a.pr, "--gates", gates_file, "--review", review_file),
                     ("check", "--repo", a.repo, "--pr", a.pr)):
            print(tool("pr_body.py", *args).strip())
        fetch(f["base"])  # provenance needs gh's baseRefOid in this clone
        try:
            passed = tool("provenance.py", a.pr, "--repo", a.repo, "--specs", a.specs).strip()
        except Fail:  # the base moved between the fetch and gh's read: provenance cannot find gh's baseRefOid here
            if moved(n, f["base"], m):
                continue
            raise
        if not moved(n, f["base"], m):
            print(passed)
            return 0
    raise Refused("%s kept moving: %d round(s) spent, no merge line" % (a.repo, a.rounds))


def main(argv=None):
    p = argparse.ArgumentParser(prog="main_bar.py", description="The bar into the default branch, in one command.")
    p.add_argument("pr", type=int)
    p.add_argument("--repo", required=True)
    p.add_argument("--review", type=Path, required=True)
    p.add_argument("--specs", type=Path, default=HERE.parents[1])
    p.add_argument("--out", type=Path)
    p.add_argument("--rounds", type=int, default=3)
    a = p.parse_args(argv)
    if a.pr < 1 or a.rounds < 1 or not REPO.fullmatch(a.repo):
        p.error("PR and --rounds must be 1 or more, --repo OWNER/NAME")
    try:
        return bar(a, a.review.read_bytes().decode("utf-8"))
    except Refused as e:
        print("main_bar: refused: %s" % e)
        return 1
    except (Fail, OSError, ValueError) as e:
        print("main_bar: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
