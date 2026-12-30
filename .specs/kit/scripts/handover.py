#!/usr/bin/env python3
"""One command before a task PR is handed over. Python 3.8+, stdlib, git and the gh CLI.

Usage: python3 .specs/kit/scripts/handover.py --pr N --repo OWNER/NAME --task FEATURE/N [--shots DIR] [--specs .specs]
Run on the task branch after its last commit. In order, each step skipped when already done:
  1 a dirty tree (git status --porcelain) exits 2: what is handed over is a commit, never a work tree
  2 task N's line in FEATURE/tasks.md is ticked (exactly one line must match), committed on its own and pushed to the
    upstream; no upstream exits 2 and prints the command that sets one
  3 each PNG, JPEG or GIF in --shots lands on the `evidence` branch at <pr>/<name> (no force; a rejected push fetches
    and redoes once), and a link to it goes under the body's `### Evidence` heading, once
  4 hygiene.py --specs: a red run exits 1
  5 pr_body.check(body) with no head; findings other than review: ones exit 1; else `handover: ready at <sha>`, exit 0
It never touches the fill region, never marks the PR ready and never merges. Exit 0 ready, 1 a finding, 2 bad input or a failure.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__ (guarded path)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pr_body  # noqa: E402
from _lib import REPO, Fail, git, pr_facts  # noqa: E402
import spec_graph  # noqa: E402

IMAGES = {".png", ".jpg", ".jpeg", ".gif"}


class Stop(Exception):
    def __init__(self, rc, msg):
        super().__init__(msg)
        self.rc, self.msg = rc, msg


def upstream():
    """(remote, merge ref) of the current branch; exit 2 with the command that sets one when it has none."""
    _, branch = git("rev-parse", "--abbrev-ref", "HEAD")
    if branch == "HEAD":
        raise Stop(2, "HEAD is detached; check out the task branch")
    rc, remote = git("config", "branch.%s.remote" % branch, ok=(0, 1))
    rc2, merge = git("config", "branch.%s.merge" % branch, ok=(0, 1))
    if rc or rc2:
        raise Stop(2, "no upstream; set one: git push -u origin %s" % branch)
    return remote, merge


def remote_repo(remote):
    """owner/name of a remote's URL (https or ssh, with or without .git); None for a path, `.` or no URL."""
    rc, url = git("config", "remote.%s.url" % remote, ok=(0, 1))
    m = None if rc or url.startswith(("/", ".")) else re.search(r"(?:^|[/:])([^/:]+/[^/:]+?)(?:\.git)?/?$", url)
    return m.group(1) if m else None


def tick(specs, feature, n, remote, merge):
    """Tick task n in FEATURE/tasks.md and push exactly HEAD to the upstream ref; True when a commit was made."""
    path = Path(specs) / "features" / feature / "tasks.md"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        raise Stop(2, "cannot read %s: %s" % (path, e))
    rows = text.split("\n")
    hits = [i for i, l in enumerate(rows) if (m := spec_graph.NUM.match(l)) and int(m.group(2)) == n]
    if len(hits) != 1:
        raise Stop(2, "%s needs exactly one line for task %d, found %d" % (path, n, len(hits)))
    made = spec_graph.NUM.match(rows[hits[0]]).group(1) == " "
    if made:
        rows[hits[0]] = rows[hits[0]].replace("[ ]", "[x]", 1)
        path.write_text("\n".join(rows), encoding="utf-8")
        try:
            git("commit", "--only", str(path), "-m", "docs(specs): tick %s task %d" % (feature, n))
        except Fail:
            path.write_text(text, encoding="utf-8")  # a failed commit must not leave the tree dirty for the rerun
            raise
    # No timeout: the user's pre-push hook may run the full gates here (SPECTER_SKIP_GATES=1 skips them, so no --no-verify).
    # A push of HEAD to the exact ref, never push.default: a no-op when up to date, so a rerun after a failed push pushes.
    git("push", remote, "HEAD:" + merge, timeout=None)
    return made


def shot_files(shots):
    """The images in --shots; exit 2 for a missing dir or a symlink (its target's bytes would reach the public branch)."""
    if not shots:
        return []
    d = Path(shots)
    if not d.is_dir():
        raise Stop(2, "--shots %s is not a directory" % shots)
    found = [p for p in sorted(d.iterdir()) if p.suffix.lower() in IMAGES]
    bad = [p.name for p in found if p.is_symlink() or not p.is_file()]
    if bad:
        raise Stop(2, "not a regular file (symlinks leak their target): " + ", ".join(bad))
    return found


def evidence(pr, files, remote, full):
    """Add each image to the evidence branch of `remote` (the PR's head repo `full`) at <pr>/<name>; the link lines for them."""
    ev = "refs/remotes/%s/evidence" % remote
    for attempt in (0, 1):
        git("fetch", "-q", remote, "+refs/heads/evidence:" + ev, ok=(0, 1, 128))
        has, parent = git("rev-parse", "--verify", "-q", ev, ok=(0, 1))
        has = not has  # True when the branch exists
        todo = []
        for p in files:
            _, blob = git("hash-object", "-w", "--no-filters", str(p))
            if not has or git("rev-parse", "-q", "--verify", "%s:%d/%s" % (ev, pr, p.name), ok=(0, 1, 128))[1] != blob:
                todo.append((blob, p.name))
        if not todo:
            break
        with tempfile.TemporaryDirectory() as d:
            env = {"GIT_INDEX_FILE": os.path.join(d, "index")}
            if has:
                git("read-tree", ev, env=env)
            for blob, name in todo:
                git("update-index", "--add", "--cacheinfo", "100644,%s,%d/%s" % (blob, pr, name), env=env)
            _, tree = git("write-tree", env=env)
        _, commit = git("commit-tree", tree, *(["-p", parent] if has else []), "-m", "evidence for #%d" % pr)
        if git("push", "--no-verify", remote, "%s:refs/heads/evidence" % commit, ok=(0, 1), timeout=None)[0] == 0:  # --no-verify: it carries no code
            break
        if attempt:
            raise Stop(2, "the evidence push was rejected twice; fetch %s evidence and rerun" % remote)
    # github.com, not raw.githubusercontent.com: only github.com gets the reader's login, which a private repo's image needs
    return ["![%s](https://github.com/%s/blob/evidence/%d/%s?raw=true)" % (p.name, full, pr, p.name) for p in files]


def add_links(body, links):
    """body with each missing link under `### Evidence` (the heading added above the opening fill marker); None if no change."""
    new = [l for l in links if l not in body]
    if not new:
        return None
    # shortcut: LF bodies and a `### Evidence` heading only; CRLF, `##` and a heading in a fence are not read, use pr_body.lines
    # shortcut: file names are not URL-quoted; a name with a space or bracket gives a broken link, the check still passes
    rows = body.split("\n")
    end = rows.index(pr_body.OPEN) if pr_body.OPEN in rows else len(rows)
    at = next((i for i in range(end) if re.fullmatch(r"### Evidence\s*", rows[i])), None)
    if at is None:
        return "\n".join(rows[:end] + ["### Evidence"] + new + [""] + rows[end:])
    return "\n".join(rows[:at + 1] + new + rows[at + 1:])


def handover(a):
    feature, _, n = a.task.rpartition("/")
    if not feature or not n.isdigit() or a.pr <= 0 or not REPO.fullmatch(a.repo):
        raise Stop(2, "--task wants FEATURE/N, --pr a positive number, --repo OWNER/NAME")
    if git("status", "--porcelain")[1]:
        raise Stop(2, "the work tree is not clean; commit or stash first (a handover is a commit)")
    files = shot_files(a.shots)  # every argument is judged before anything is written
    remote, merge = upstream()
    try:
        f = pr_facts(a.repo, a.pr)
        ref, full = f["ref"], f["repo"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, Fail) as e:
        raise Stop(2, "reading the PR failed: %s" % e)
    mine = remote_repo(remote)
    if not full or not mine or mine.lower() != full.lower():
        raise Stop(2, "remote %s is %s, but PR #%d's head is in %s" % (remote, mine or "not a GitHub URL", a.pr, full or "a deleted fork"))
    if merge != "refs/heads/" + ref:
        raise Stop(2, "this branch pushes to %s, but PR #%d is on refs/heads/%s" % (merge, a.pr, ref))
    tick(a.specs, feature, int(n), remote, merge)
    links = evidence(a.pr, files, remote, full)
    try:
        body = pr_facts(a.repo, a.pr)["body"]
        new = add_links(body, links)
        if new is not None:
            body = pr_body.write(a.repo, a.pr, new)  # the stored body is judged below, not the one sent
    except (OSError, ValueError, KeyError, TypeError, AttributeError, Fail, pr_body.Unverified) as e:
        raise Stop(2, "reading or writing the PR body failed: %s" % e)
    hy = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve().parent / "hygiene.py"), "--specs", a.specs],
                        capture_output=True, text=True)
    if hy.returncode:
        raise Stop(1, ("hygiene.py exited %d:\n" % hy.returncode + hy.stdout + hy.stderr).rstrip())
    found = [f for f in pr_body.check(body) if not f.startswith("review:")]
    if found:
        raise Stop(1, "\n".join("handover: " + f for f in found))
    head = git("rev-parse", "HEAD")[1]
    for tries in (2, 1, 0):  # a gh reply right after the push can still show the old head
        try:
            sha = pr_facts(a.repo, a.pr)["sha"]
        except (OSError, ValueError, KeyError, TypeError, AttributeError, Fail) as e:
            raise Stop(2, "reading the PR failed: %s" % e)
        if sha == head or not tries:
            break
        time.sleep(1)
    if sha != head:
        raise Stop(2, "PR #%d is at %s, not at local HEAD %s; push or fetch, then rerun" % (a.pr, sha[:12], head[:12]))
    return "handover: ready at " + head


def main(argv=None):
    p = argparse.ArgumentParser(prog="handover.py", description="Tick, push, evidence, hygiene and the body check in one command.")
    p.add_argument("--pr", type=int, required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--task", required=True, help="FEATURE/N")
    p.add_argument("--shots")
    p.add_argument("--specs", default=".specs")
    a = p.parse_args(argv)
    try:
        print(handover(a))
    except Stop as e:
        print(e.msg, file=sys.stderr if e.rc == 2 else sys.stdout)
        return e.rc
    except Fail as e:  # a git failure: exit 2
        print(e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
