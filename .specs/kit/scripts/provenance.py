#!/usr/bin/env python3
"""Check a PR's provenance: the PR body agrees with git that the head it merges is the head that was reviewed and
gated. Python 3.8+, stdlib, git 2.38+ and the gh CLI.

Usage: python3 .specs/kit/scripts/provenance.py PR [--repo OWNER/NAME] [--specs DIR] [--scoped]
       run it in a clone that has the PR's commits (git fetch origin pull/<PR>/head) and its base (git fetch origin
       <base>); DIR = the .specs/ this script is installed in. A PASS prints the full head SHA: merge exactly that
       head with `gh pr merge PR --match-head-commit <sha>`, so a push after the check makes the merge fail.

It reads body, headRefOid, baseRefName and baseRefOid with `gh pr view`. The gate claim is the body's `### Gates`
block (gates.py's output), judged by ready.py's check_gates against the Gates table of steering/spec-rules.md at
baseRefOid: every table row `pass`, `- commit:` the head and not dirty, `- verdict: ready (N passed)`, no tree change.
A failed, `not run` or missing row fails, so a run of some of the gates fails too. The review claim is the
`- reviewed at: <sha>` item of the `### Review` block (ready.py's check_review); nothing else counts. HTML comments and
fenced code count for nothing, as in ready.py. Run it from a trusted copy of the base, never the PR's own checkout.
--scoped (the merge bar passes it, only for a PR into a branch other than the default one) also takes gates.py's scoped
block: S = gates.scope of the paths changed from `git merge-base baseRefOid head` to the head under the Gates table at
baseRefOid (never the head's); a row in S must still pass, one outside it may read `skipped (out of scope)`. No merge
base, or any git failure, is exit 2. The PASS line names `scoped: <k> of <m> rows`.
Without --scoped (a PR into the default branch), a scoped block passes only for a docs-only diff: baseRefOid's
spec-kit.json lists `gates_docs_rows` and every row S holds is one of them (#656). Any doubt needs every row, as above.
The PASS line then names `docs only: <k> of <m> rows`.
It passes when the gates hold at the head, and the reviewed SHA is the head too or every commit after it is a clean
merge of the base: the walk along first parents from the head reaches the reviewed commit through merge commits only,
each with a second parent in baseRefOid and a tree that is exactly what `git merge-tree` makes of its two parents (no
conflict, no extra edit). The reviewed commits are then unchanged byte for byte, which is what `git range-diff` would
show for this shape, so none is run. Gates must still pass at the head: a merge can break what both sides passed alone.

What a PASS proves: the PR body's claims agree with git. Given the SHAs the body names, the head holds the reviewed
commit unchanged plus only clean merges of the base, and the gates block was written for the head. That catches drift:
a fix pushed after the review, a merge of the base that was not re-gated. It does not prove that a review or a gate run
happened: whoever writes the body writes the SHAs.
The PR body is untrusted: it is parsed, never run, and its SHAs are resolved by git. git merge-tree writes tree objects
into the clone's object store; nothing else is written.
Exit 0: provenance holds. Exit 1: it does not, reason on stdout. Exit 2: bad argument, a gh or git failure, or a SHA
this clone does not have.
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__ (guarded path)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gates  # noqa: E402
from _lib import REPO, Fail, git, run  # noqa: E402
import ready  # noqa: E402
import tiers  # noqa: E402

# shortcut: the SHAs are self-reported in the PR body. Slice 2 takes the reviewed SHA from a GitHub review's commit_id
# posted by the approver identity, and the gate SHA from a commit status the scripted line (Gates & tools) posts on the head.


def commit(rev, what, fetch="pull/<PR>/head"):
    rc, out = git("rev-parse", "--verify", "--quiet", "--end-of-options", rev + "^{commit}", ok=(0, 1))
    if rc:
        raise Fail("%s %s is not a commit in this clone (fetch it: git fetch origin %s)" % (what, rev, fetch))
    return out


def reviewed_sha(text):
    """(sha, note) from the Review block's `- reviewed at:` item; (None, why) without one."""
    r = ready.check_review(text, None)
    bad = [p for p in r["problems"] if p.startswith("review reviewed at")]
    if bad:
        return None, bad[0]
    if r["reviewed_at"]:
        return r["reviewed_at"], ""
    return None, "no `- reviewed at: <sha>` item in the ### Review block"


def docs_need(specs, rows, base_oid, head, rel):
    """The rows a docs-only diff needs, when the base's spec-kit.json lists gates_docs_rows and every row the diff needs
    (scoped_need, the base's table) is one of them; else None, so every row must pass. Any doubt is None."""
    try:
        docs = json.loads(tiers.profile_at(specs.parent, base_oid, specs.name + "/spec-kit.json") or "{}").get("gates_docs_rows")
        need = ready.scoped_need(specs.parent, rows, base_oid, head, rel) if docs else None
    except (ValueError, AttributeError):  # bad JSON, not an object, no merge base, a git failure
        return None
    if isinstance(docs, list) and need is not None and all(l.split()[0] in docs for l in need):
        return need
    return None


def check(pr, repo, specs, scoped=False):
    """(True, why) or (False, why)."""
    _, out = run(["gh", "pr", "view", str(pr), "--json", "body,headRefOid,baseRefName,baseRefOid", *repo])
    try:
        v = json.loads(out)
        body, head, base, base_oid = v["body"] or "", v["headRefOid"], v["baseRefName"], v["baseRefOid"]
    except (ValueError, KeyError, TypeError) as e:
        raise Fail("unexpected gh output: %s" % e)
    text = ready.visible(body)
    head = commit(head, "the head")
    base_oid = commit(base_oid, "the base %s at" % base, base)
    s = lambda x: x[:10]
    rel = specs.name + "/steering/spec-rules.md"
    try:
        rows = gates.gate_rows(tiers.profile_at(specs.parent, base_oid, rel) or "", globs=True)
    except ValueError as e:
        raise Fail("%s at %s: %s" % (rel, s(base_oid), e))
    if not rows:
        raise Fail("no Gates table in %s at the base %s" % (rel, s(base_oid)))
    need, how = None, "scoped"
    if scoped:  # the base's table and globs: a head that narrows a row's globs cannot narrow its own check
        try:
            need = ready.scoped_need(specs.parent, rows, base_oid, head, rel)
        except ValueError as e:  # no merge base or a git failure: exit 2, refused
            raise Fail(str(e))
    else:
        need, how = docs_need(specs, rows, base_oid, head, rel), "docs only"
    g = ready.check_gates(text, [r[0] for r in rows], head, True, need=need)
    if not g["ok"]:
        return False, "the ### Gates block does not hold at the head %s: %s" % (s(head), "; ".join(g["problems"]))
    sha, note = reviewed_sha(text)
    if sha is None:
        return False, note
    reviewed = commit(sha, "the reviewed SHA")
    merge = ("; %s: %d of %d rows" % (how, len(need), len(rows)) if need is not None else "") + (
        "; merge it with: gh pr merge %d --match-head-commit %s" % (pr, head))
    if reviewed == head:
        return True, "reviewed and gated at the head %s%s%s" % (head, note, merge)
    if git("merge-base", "--is-ancestor", reviewed, head, ok=(0, 1))[0]:
        return False, "the head %s does not contain the reviewed commit %s: review it again" % (s(head), s(reviewed))
    chain = git("rev-list", "--first-parent", "%s..%s" % (reviewed, head))[1].split()
    for c in chain:
        parents = git("rev-list", "--parents", "-n", "1", c)[1].split()[1:]
        if len(parents) != 2:
            return False, "%s after the review is not a merge: it was never reviewed" % s(c)
        if git("merge-base", "--is-ancestor", parents[1], base_oid, ok=(0, 1))[0]:
            return False, "%s merges %s, which is not in %s at %s (gh's baseRefOid; if %s moved, update the PR)" % (
                s(c), s(parents[1]), base, s(base_oid), base)
        rc, tree = git("merge-tree", "--write-tree", parents[0], parents[1], ok=(0, 1))
        if rc:
            return False, "%s resolves a conflict: review the resolution" % s(c)
        if tree.splitlines()[0] != git("rev-parse", c + "^{tree}")[1]:
            return False, "%s changes more than a clean merge would: review it" % s(c)
    if git("rev-parse", chain[-1] + "^1")[1] != reviewed:
        return False, "the head reaches the reviewed commit %s only through a merged branch" % s(reviewed)
    return True, "reviewed at %s, then only %d clean merge(s) of %s up to the head %s%s%s" % (
        s(reviewed), len(chain), base, head, note, merge)


def main(argv=None):
    p = argparse.ArgumentParser(prog="provenance.py", description="Check that a PR's head is the reviewed and gated head.")
    p.add_argument("pr", type=int)
    p.add_argument("--repo")
    p.add_argument("--specs", type=Path, default=Path(__file__).resolve().parents[2])
    p.add_argument("--scoped", action="store_true")
    a = p.parse_args(argv)
    if a.pr <= 0 or (a.repo is not None and not REPO.fullmatch(a.repo)):
        p.error("PR wants a positive number, --repo OWNER/NAME")
    try:
        good, why = check(a.pr, ["-R", a.repo] if a.repo else [], a.specs.resolve(), a.scoped)
    except Fail as e:
        print("provenance: %s" % e, file=sys.stderr)
        return 2
    except IndexError as e:  # git printed nothing where a line was due: a tool error, not a verdict
        print("provenance: unexpected git output (%s)" % e, file=sys.stderr)
        return 2
    print("provenance: %s #%d: %s" % ("PASS" if good else "FAIL", a.pr, why))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
