#!/usr/bin/env python3
"""The merge bar: merge a task PR only when provenance holds at its head and its body passes pr_body.check, then
retarget the PRs stacked on its branch, delete the branch where that is safe, and audit the landing. Python 3.8+, stdlib,
git and the gh CLI.

Usage: python3 .specs/kit/scripts/merge_bar.py PR --repo OWNER/NAME [--specs DIR] [--config FILE] [--skip-track]
       python3 .specs/kit/scripts/merge_bar.py --audit --repo OWNER/NAME [--config FILE] [--skip-track]
       run it in a clone of the base, never the PR's own checkout; DIR = the .specs/ that provenance.py reads (default:
       .specs under the working directory's repo root); FILE = track.py's --config. Precondition: the repo allows merge
       commits (merge_method=merge is fixed; a 405 says so). A trusted kit copy kept outside the project scans
       .specs/kit/ of each worktree only from a folder named .specs/kit/scripts; from any other it scans kit/.

1. One REST read of the PR (state, draft, base, head ref, sha and repo, body) and one of the repo (its default branch).
   Refused: a PR that is not open (its state printed), a draft, a base that is the default branch.
2. git fetch origin pull/PR/head and the base into refs/remotes/origin/<base>: the base as fetched before the merge.
3. provenance.py --scoped as a child process (a task PR's scoped Gates block covering its diff passes; the base is never
   the default branch here, step 1), its exit code read from the process: non-zero refuses, before the body is read.
   The 40-hex sha after --match-head-commit in its output must be the REST head.
4. pr_body.check(body, head) on the REST body: any finding refuses.
5. A REST re-read right before the merge: a state, draft, base, head or body other than step 1's refuses. Then the REST
   merge on that sha (PUT .../pulls/PR/merge, merge_method=merge, sha=head): GitHub refuses it if the head moved.
6. A REST re-read of the PR: cleanup runs only when it reads merged, at that head, into the base step 1 read.
7. Cleanup. Kept, with the reason printed: a head that is the default branch (a back-merge); a head in another repo (a
   fork, or a deleted one); a branch that a registered worktree of this clone has checked out, or any branch while a
   worktree sits detached at the merged head; a branch another open PR uses as its head (a DELETE would close it); a
   protected branch, or one whose remote tip is not the merged head (a push after the merge), both from one REST read
   of the branch (a 404 there is no keep, so the retargets still run). A PR the head or base list returns is counted or
   retargeted only when its head (ref and repo) or base really is the branch; any other is printed and skipped. Otherwise
   each open PR based on the branch is retargeted to the merged PR's base first (REST PATCH; a failed retarget keeps
   the branch), then the remote branch is deleted (REST DELETE; one GitHub already deleted counts) with its
   remote-tracking ref, then the local one, only when its tip is the merged head and no other local branch unmerged
   into the fetched base contains it (a stacked branch still needs it for git rebase --onto: the audit lists it once
   nothing keeps it). Branch names are URL-encoded in REST paths.
8. The landing audit below; a finding of this landing (a worktree on the merged branch or at its head) or a step that could
   not run makes the exit code 3; any other finding prints as "audit (not this landing)" and leaves the code alone.

The landing audit (--audit alone, and after every merge), read-only. Findings:
- track.py --audit [--config FILE] exiting 1 (its lines printed) or anything else but 0 ("track: could not run");
  --skip-track prints "track: skipped" for a project without a board.
- A registered worktree (not the main one) on a branch whose HEAD is the head sha of a merged PR from that branch (one REST read each;
  a reused branch with new commits is no finding).
- A __pycache__ folder under the kit folder this script runs from, as a path from a repo root read from the script's
  own path (.specs/kit/ when installed, else kit/), in any registered worktree of the working directory's repo: a .pyc
  there trips the trust check. Elsewhere __pycache__ is no finding.
- A local branch whose upstream is [gone], checked out in no worktree, whose tip some origin/ ref holds (unpushed
  commits are never flagged), and kept by no other local branch: one that has the tip on its first-parent chain (a
  stacked branch builds on it; a base takes it through a merge's second parent) and that no origin/ ref holds besides
  its own upstream and its same-named origin/ ref (its own push is no merge). Delete it. No REST call.
A refusal writes nothing to GitHub: no ready flip, no PATCH, no DELETE; the bar makes no GraphQL write. A closed stdout
(a caller piping into head) loses the output, never the rest of the landing.
Exit 0 merged and cleaned; 1 refused, nothing merged; 2 a bad argument or a tool failure before the merge call;
3 merged, or possibly merged, with a merge-call error, a re-read that does not confirm the merge at the head into the
checked base, a cleanup failure, an unexpected error or Ctrl-C at or after the merge call, or an audit finding of this
landing or an audit step that could not run. Never retry an exit 3: clear what it printed; "audit (not this landing)"
lines go to their owner and do not stop the line. --audit alone: exit 0 clean, 1 a
finding, 2 a bad argument or a git or gh failure.
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__ (guarded path)
HERE = Path(__file__).resolve().parent
# the kit folder as a path from a repo root, read from this script's own path with no git call (G3 runs a copy without
# .git): .specs/kit when installed, else the folder's own name (kit/ in the kit's source); the cwd only picks the repo
KIT = Path(".specs/kit") if HERE.parent.parent.name == ".specs" else Path(HERE.parent.name)
LANDED = []  # [ref, head sha] once this run has confirmed its merge: the audit tells this landing's leftovers from the rest
sys.path.insert(0, str(HERE))
import pr_body  # noqa: E402
from _lib import REPO, Fail, gh_json, git, pr_facts, run  # noqa: E402

# shortcut: per_page=100 and one page; a branch with more than 100 open PRs based on it keeps unlisted ones on GitHub's
# own retarget, and a PR opened between the list call and the DELETE gets it too; upgrade if either is ever seen
LIST = "repos/%s/pulls?state=open&%s=%s&per_page=100"
PINNED = ("state", "draft", "base", "sha", "body")  # what the check judged: a change before the PUT refuses
# shortcut: a local branch pushed without an upstream never reads [gone], so the audit misses it; upgrade if leaks show


def emit(text):
    """Write to stdout; a closed pipe sends the rest to /dev/null, so lost output never stops a landing halfway."""
    try:
        sys.stdout.write(text)
        sys.stdout.flush()
    except OSError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


def say(msg):
    emit("merge_bar: " + msg + "\n")


def provenance_head(repo, pr, specs):
    """(exit code, the head sha its PASS names or None); its output is printed as it is."""
    cmd = [sys.executable, "-I", str(HERE / "provenance.py"), str(pr), "--repo", repo, "--specs", str(specs), "--scoped"]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail("provenance.py failed: %s" % e)
    emit(p.stdout + p.stderr)
    shas = re.findall(r"--match-head-commit ([0-9a-f]{40})\b", p.stdout)
    return p.returncode, shas[0] if len(shas) == 1 else None


def worktrees():
    """[{path, head, branch}] of the clone's registered worktrees; branch is the full ref, None when detached."""
    out = []
    for w in git("worktree", "list", "--porcelain")[1].split("\n\n"):
        kv = dict((l.split(" ", 1) + [""])[:2] for l in w.splitlines())
        if "worktree" in kv:
            out.append({"path": kv["worktree"], "head": kv.get("HEAD"), "branch": kv.get("branch")})
    return out


def track_findings(repo, config):
    """track.py --audit as a child process: its lines printed, a finding when it exits anything but 0."""
    cmd = [sys.executable, "-I", str(HERE / "track.py"), "--audit", "--repo", repo] + (["--config", config] if config else [])
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        return ["track: could not run (%s)" % e]
    emit(p.stdout)
    if p.returncode == 0:
        return []
    last = (p.stderr.strip().splitlines() or [""])[-1]
    return ["track: %s" % ("mismatches, listed above" if p.returncode == 1 else "could not run (exit %d) %s" % (p.returncode, last))]


def audit(repo, config, skip_track, landing=None):
    """(mine, stuck, rest) of the landing audit; Fail (or a gh output error) when the audit itself cannot run.
    mine: a worktree on the merged branch or at the merged head (`landing` = (ref, head)); stuck: a step that could not
    run; rest: every other finding, someone else's leftover."""
    mine, stuck, rest = [], [], []
    for f in [] if skip_track else track_findings(repo, config):
        (stuck if f.startswith("track: could not run") else rest).append(f)
    if skip_track:
        say("track: skipped")
    wts = worktrees()
    for i, w in enumerate(wts):
        if w["branch"] and i:  # the first row is the main worktree: the clone the bar runs in is no leftover
            who = quote(repo.split("/")[0] + ":" + w["branch"][len("refs/heads/"):], safe="")
            for p in gh_json("repos/%s/pulls?state=closed&head=%s&per_page=100" % (repo, who)):
                if p["merged_at"] and p["head"]["sha"] == w["head"]:
                    ours = landing and (w["branch"] == "refs/heads/" + landing[0] or w["head"] == landing[1])
                    (mine if ours else rest).append("the worktree %s is at #%d's merged head: remove it" % (w["path"], int(p["number"])))
        rest += ["%s: a __pycache__ in the kit folder (the trust check trips on a .pyc there)" % os.path.join(d, "__pycache__")
                 for d, dirs, _ in os.walk(str(Path(w["path"]) / KIT)) if "__pycache__" in dirs]
    return mine, stuck, rest + gone_branches({w["branch"] for w in wts})


def origin_holders(ref):
    return set(git("for-each-ref", "--contains", ref, "--format=%(refname)", "refs/remotes/origin/")[1].splitlines())


def first_parent(tip, ref):
    """True when tip is on ref's first-parent chain; the walk stops at what tip's parents reach, so it stays short."""
    return tip in git("rev-list", "--first-parent", ref, "--not", tip + "^@")[1].split()


def gone_branches(used):
    """A local branch whose upstream is [gone], in no worktree, whose tip an origin/ ref holds (unpushed commits are never
    flagged), and that no other local branch keeps: one with the tip on its first-parent chain (a base that merged it,
    even pulled past the merge, holds it only through a second parent) that no origin/ ref holds besides its own push
    (its upstream and its same-named origin/ ref), i.e. a stacked branch not yet merged into its base."""
    rows = [(l.split("\t") + ["", ""])[:3] for l in
            git("for-each-ref", "--format=%(refname)%09%(upstream:track)%09%(upstream)", "refs/heads/")[1].splitlines()]
    up = {ref: upstream for ref, _, upstream in rows}
    found = []
    for ref, track, _ in rows:
        if track != "[gone]" or ref in used or not origin_holders(ref):
            continue
        tip = git("rev-parse", ref)[1]
        keep = [y for y in git("for-each-ref", "--contains", ref, "--format=%(refname)", "refs/heads/")[1].splitlines()
                if y != ref and not origin_holders(y) - {up.get(y), "refs/remotes/origin/" + y[len("refs/heads/"):]}
                and first_parent(tip, y)]
        if not keep:
            found.append("the local branch %s: its upstream is gone and nothing keeps it: delete it" % ref[len("refs/heads/"):])
    return found


def audited(repo, config, skip_track, landing=None):
    """The audit's exit code: 0 clean, 1 a finding, 2 the audit could not run. After a merge (`landing` given) only this
    landing's findings and a step that could not run count; the rest print as someone else's and leave the code alone."""
    try:
        mine, stuck, rest = audit(repo, config, skip_track, landing)
    except (Fail, ValueError, KeyError, TypeError, AttributeError) as e:
        say("audit failed: %s" % e)
        return 2
    emit("".join("merge_bar: audit: %s\n" % f for f in mine + stuck))
    emit("".join("merge_bar: audit%s: %s\n" % (" (not this landing)" if landing else "", f) for f in rest))
    found = mine + stuck + ([] if landing else rest)
    say("audit clean" if not found else "audit: %d finding(s)" % len(found))
    return 1 if found else 0


def merge(repo, pr, specs):
    specs = specs or Path(git("rev-parse", "--show-toplevel")[1]) / ".specs"  # never the kit's own folder (#421)
    f = pr_facts(repo, pr)
    if f["state"] != "open":
        say("refused #%d: %s" % (pr, "already merged" if f["merged"] else "it is %s, nothing merged" % f["state"]))
        return 1
    if f["draft"]:
        say("refused #%d: a draft is its author's 'not done'; mark it ready first" % pr)
        return 1
    try:
        default = gh_json("repos/%s" % repo)["default_branch"]
    except (KeyError, TypeError) as e:
        raise Fail("unexpected gh output for %s: no %s" % (repo, e))
    head, base = f["sha"], f["base"]
    if base == default:
        say("refused #%d: its base %s is the default branch; that merge is the maintainer's" % (pr, base))
        return 1
    git("fetch", "--quiet", "origin", "pull/%d/head" % pr, "+refs/heads/%s:refs/remotes/origin/%s" % (base, base))
    base_sha = git("rev-parse", "--verify", "refs/remotes/origin/%s^{commit}" % base)[1]
    rc, at = provenance_head(repo, pr, specs)
    if rc != 0:
        say("refused #%d: provenance.py exited %d, nothing merged" % (pr, rc))
        return 1
    if at != head:
        say("refused #%d: provenance's head %s is not the REST head %s" % (pr, at, head))
        return 1
    found = pr_body.check(f["body"], head)
    if found:
        emit("".join("pr_body: %s\n" % x for x in found))
        say("refused #%d: the PR body has %d finding(s), nothing merged" % (pr, len(found)))
        return 1
    g = pr_facts(repo, pr)
    moved = [k for k in PINNED if g[k] != f[k]]
    if moved:
        say("refused #%d: its %s changed since the check; nothing merged" % (pr, ", ".join(moved)))
        return 1
    try:
        return land(repo, pr, f, base_sha, default)
    except (Exception, KeyboardInterrupt) as e:  # past the merge call, a traceback's 1 (or Ctrl-C's 130) misleads
        return unexpected(pr, e)


def unexpected(pr, e):
    say("#%d may be merged: unexpected %s: %s; read it, clear it, never retry" % (pr, type(e).__name__, e))
    return 3


def land(repo, pr, f, base_sha, default):
    """The merge call, the re-read and the cleanup: exit 0, 1 (GitHub refused and the PR reads unmerged) or 3."""
    head, base, code = f["sha"], f["base"], 0
    try:
        run(["gh", "api", "-X", "PUT", "repos/%s/pulls/%d/merge" % (repo, pr), "-f", "merge_method=merge", "-f", "sha=" + head])
    except Fail as e:
        say("the merge call failed: %s" % e)
        if "Merge commits are not allowed" in str(e):
            say("hint: the repo must allow merge commits (merge_method=merge)")
        code = 3
    try:
        g = pr_facts(repo, pr)
    except Fail as e:
        say("#%d may be merged: the re-read failed (%s); read it before anything else, no cleanup" % (pr, e))
        return 3
    if not g["merged"]:
        say(("refused #%d: GitHub did not merge it, not merged, no cleanup" if code else
             "the merge call succeeded but #%d reads not merged; read it, no cleanup") % pr)
        return 1 if code else 3
    if g["sha"] != head or g["base"] != base:
        say("merged #%d, but at %s into %s where the bar checked %s into %s; no cleanup" % (pr, g["sha"], g["base"], head, base))
        return 3
    say("merged #%d at %s into %s" % (pr, head, base))
    LANDED[:] = [f["ref"], head]
    try:
        ok = cleanup(repo, f, base_sha, default)
    except (Fail, ValueError, KeyError, TypeError) as e:
        say("cleanup failed: %s" % e)
        ok = False
    return 3 if code or not ok else 0


def listed(repo, by, value, mine):
    """The numbers of the open PRs GitHub lists for by=value that mine(PR) confirms; any other is printed and skipped,
    so a filter GitHub ignored never retargets or keeps for a PR off the branch."""
    out = []
    for p in gh_json(LIST % (repo, by, value)):
        if mine(p):
            out.append(int(p["number"]))
        else:
            say("skipped #%s from the %s= list: it is not on the branch" % (p.get("number"), by))
    return out


def cleanup(repo, f, base_sha, default):
    """False when a call failed; True when every step ran or a branch was kept on purpose (the reason printed)."""
    ref, head, base = f["ref"], f["sha"], f["base"]
    if ref == default:
        say("kept %s: it is the default branch" % ref)
        return True
    if (f["repo"] or "").lower() != repo.lower():
        say("kept %s: the head is in another repo (a fork) or its repo is gone" % ref)
        return True
    for w in worktrees():
        if w["branch"] == "refs/heads/" + ref or (w["branch"] is None and w["head"] == head):
            say("kept %s: the worktree %s is on it or detached at the merged head" % (ref, w["path"]))
            return True
    enc = quote(ref, safe="")
    users = listed(repo, "head", quote(repo.split("/")[0] + ":" + ref, safe=""),
                   lambda p: p["head"]["ref"] == ref and ((p["head"]["repo"] or {}).get("full_name") or "").lower() == repo.lower())
    if users:
        say("kept %s: %s still use(s) it as the head" % (ref, ", ".join("#%d" % m for m in users)))
        return True
    try:
        b = gh_json("repos/%s/branches/%s" % (repo, enc))
        protected, tip = b["protected"] is True, b["commit"]["sha"]
    except Fail as e:
        if "HTTP 404" not in str(e):
            raise
        protected, tip = False, head  # gone already, or a path the branches API reads otherwise: the retargets still run
        say("the protected read of %s found no branch; retargeting anyway" % ref)
    if protected:
        say("kept %s: it is a protected branch" % ref)
        return True
    # shortcut: a push between this read and the DELETE is still lost (REST takes no expected sha); upgrade to a lease
    # delete (git push --force-with-lease=<ref>:<head>) if a lost push is ever seen
    if tip != head:
        say("kept %s: its remote tip %s is not the merged head %s; someone pushed after the merge" % (ref, str(tip)[:12], head[:12]))
        return True
    for m in listed(repo, "base", enc, lambda p: p["base"]["ref"] == ref):
        try:
            run(["gh", "api", "-X", "PATCH", "repos/%s/pulls/%d" % (repo, m), "-f", "base=" + base])
        except Fail as e:
            say("kept %s: retargeting #%d to %s failed: %s" % (ref, m, base, e))
            return False
        say("retargeted #%d from %s to %s" % (m, ref, base))
    try:
        run(["gh", "api", "-X", "DELETE", "repos/%s/git/refs/heads/%s" % (repo, enc)])
        say("deleted the remote branch %s" % ref)
    except Fail as e:
        if "Reference does not exist" not in str(e):  # GitHub's answer for a branch it auto-deleted on the merge
            raise
        say("the remote branch %s was already deleted" % ref)
    git("update-ref", "-d", "refs/remotes/origin/" + ref)  # as git push --delete does: a kept local branch reads [gone]
    rc, tip = git("rev-parse", "--verify", "--quiet", "refs/heads/" + ref, ok=(0, 1))
    if rc:
        return True
    if tip != head:
        say("kept the local %s: its tip %s is not the merged head (unpushed work)" % (ref, tip[:12]))
        return True
    others = [r[len("refs/heads/"):] for r in git("for-each-ref", "--contains", head, "--no-merged", base_sha,
                                                  "--format=%(refname)", "refs/heads/")[1].splitlines() if r != "refs/heads/" + ref]
    if others:
        say("kept the local %s: %s contain(s) it, unmerged into %s; delete it once rebased" % (ref, ", ".join(others), base))
        return True
    git("branch", "-D", "--", ref)
    say("deleted the local branch %s" % ref)
    return True


def main(argv=None):
    p = argparse.ArgumentParser(prog="merge_bar.py", description="Merge a task PR at the bar, clean up its branch, audit the landing.")
    p.add_argument("pr", type=int, nargs="?")
    p.add_argument("--audit", action="store_true")
    p.add_argument("--repo", required=True)
    p.add_argument("--specs", type=Path)
    p.add_argument("--config")
    p.add_argument("--skip-track", action="store_true")
    a = p.parse_args(argv)
    LANDED[:] = []
    if (a.pr is None) != a.audit or (a.pr is not None and a.pr <= 0) or not REPO.fullmatch(a.repo):
        p.error("give PR (a positive number) or --audit, and --repo OWNER/NAME")
    if a.audit:
        return audited(a.repo, a.config, a.skip_track)
    try:
        rc = merge(a.repo, a.pr, a.specs)
    except Fail as e:  # every Fail after the merge call is caught in land(): this one is before it
        say("%s; nothing merged" % e)
        return 2
    if rc not in (0, 3):
        return rc
    try:
        return 3 if audited(a.repo, a.config, a.skip_track, LANDED or None) else rc
    except (Exception, KeyboardInterrupt) as e:  # after a merge: exit 3, as in merge()
        return unexpected(a.pr, e)


if __name__ == "__main__":
    sys.exit(main())
