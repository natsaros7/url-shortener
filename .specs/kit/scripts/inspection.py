#!/usr/bin/env python3
"""The inspection manager's tool (v270): a review's depth and brief from the risk label, a re-review scoped to the fix, the
review's gates line filled from the gate file, a review's advisories, and a story's follow-up issue assembled from its
merged PRs. Python 3.8+, stdlib, git and (follow-up only) the gh CLI.

Usage: python3 .specs/kit/scripts/inspection.py brief --specs DIR --range BASE...HEAD --feature F --out OUT
                                                       [--since PREV --prev FILE] [--who WHO]
       python3 .specs/kit/scripts/inspection.py gates-line --review FILE --gates FILE
       python3 .specs/kit/scripts/inspection.py follow-up --repo OWNER/NAME --integration BRANCH --feature F
                                                       --requirements FILE [--pr N,N] [--json]
       Run brief from a trusted copy of the kit at the base: it labels with that copy's tiers.py and fills that copy's
       review-loop prompt, so a change cannot pick its own depth or brief. DIR is the .specs/ of the repo holding the range.

brief labels the range with tiers.classify (the code `tiers.py --range` runs) and prints `depth: deep, adversarial` (the
label's reviewer is deep) or `depth: standard`, then `- why: <tier> (<up to 5 files at that tier>)`, then the files it
wrote into OUT: review.patch (the merge base to HEAD, --no-renames --no-ext-diff --no-textconv --text --no-color, so a
.gitattributes in the change cannot hide its own code) and brief.md (the Inspector prompt of kit/docs/review-loop.md with
the patch, the feature and the base filled, then the depth line, then the Review block to write: `- rules: <base>`,
`- reviewed at: <HEAD>` and `- gates at <HEAD7>: rc PENDING (run by <WHO>)`, WHO by default `the session`). A range
tiers.py refuses exits 2 with its message. With --since PREV --prev FILE (a re-review after a fix round): PREV must be an
ancestor of HEAD and FILE's one `- reviewed at:` must name PREV, else exit 1 with one line and nothing written; fix.patch
holds PREV..HEAD, and brief.md gains a scope part: FILE's open blockers, the lines pr_body.py's review check reports
(blocker rows, must-fix items, a BLOCKER heading with its section or item), and its advisories, each quoted in a fence
(they are the old review's, not this one's), and the ask (closed or open per blocker, the fix diff for new defects, a
defect outside the fix still a blocker with a Fix cell that starts `(outside the fix)`). A FILE whose one verdict line
(as the bar reads it) is not CLEAN, with no open blocker that reader finds, exits 1.

gates-line rewrites the review file's one `- gates at <sha>: rc <PENDING or n> (run by <who>)` line to rc 0 when the gate
file's last ### Gates block says `- verdict: ready (...)` with no `- tree changed during gates` line, else rc 1, keeping
<who>, when the block's one `- commit:` (not +dirty) and the line's sha are prefixes of each other. A verdict line
gates.py does not write, or any other case, exits 1 and leaves the file as it was. Only that line changes: the file keeps
its line endings and mode, and a symlink keeps pointing at it (the new file goes through a temporary file in the target's
folder and a rename). pr_body.py reads the result; it is not changed.

advisories(text): the table rows of severity advisory, as `Location: Evidence; Fix`, and the list items under an
`### Advisories` heading (not one that says none), in document order; never Notes, never Blockers.

follow-up reads the PRs merged into BRANCH with one paged REST list (`gh api --paginate`, so an App token works; one JSON
array per page or one merged array both read), in merge order; with --pr, only those PRs, each merged into BRANCH or
exit 2 (a story whose task PRs go straight to the default branch). From each body's fill region (the whole body when it has
no markers, or broken ones) it takes the advisories, drops a repeat (the same text with whitespace folded; the first PR
keeps it) and tags each `[#N]`; then it adds the top-level bullets of FILE's Out of scope section. It prints the title, a
blank line and the body (--json: {"title", "body", "count"}); with nothing to file, `follow-up: none`. The body is cut at
a line end under 60,000 characters with a last line naming the items cut. It files nothing: `track.py file` does.
Exit 0 done, 1 refused, 2 bad input or a gh failure.
"""
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gates  # noqa: E402
import pr_body  # noqa: E402
import ready  # noqa: E402
import tiers  # noqa: E402

USAGE = ("usage: inspection.py brief --specs DIR --range BASE...HEAD --feature F --out OUT [--since PREV --prev FILE] [--who WHO]"
         " | gates-line --review FILE --gates FILE"
         " | follow-up --repo OWNER/NAME --integration BRANCH --feature F --requirements FILE [--pr N,N] [--json]")
FEATURE = re.compile(r"[a-z0-9][a-z0-9._-]{0,80}")
PRS = re.compile(r"[1-9][0-9]{0,6}(?:,[1-9][0-9]{0,6}){0,99}")  # --pr: up to 100 PR numbers
SCOPE = re.compile(r"#{1,6}\s+Out of scope\b.*", re.I)
SPAN = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")  # a code span: a backtick run, closed by the next run as long
RANGE = re.compile(r"[^.\s][^\s]*?\.\.\.?[^.\s][^\s]*")  # tiers.main's own
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/(?!\.\.?$)[A-Za-z0-9._-]{1,100}")
BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,250}")
CAP = 60000  # a follow-up body's limit, under the platform's 65,536
DIFF = ("diff", "--no-renames", "--no-ext-diff", "--no-textconv", "--text", "--no-color")
WHO = re.compile(r"[^()\r\n]{1,80}")  # it ends the gates line's (run by ...)
FOUND = re.compile(r"review: line (\d+) (?:is a blocker row|names a blocker|lists a must-fix item): ")  # pr_body.review_rules
LINE = re.compile(r"(\s*- gates at ([0-9a-f]{7,40}): rc )(PENDING|\d+)( \(run by [^)]+\)\s*)")
DEEP = 'Depth: deep, adversarial: follow the "On deep: adversarial" section of your card.'
ASK = """1. For each quoted blocker: say `closed` with the evidence (a `path:line` and what changed), or `open` as a blocker row again.
2. Review {fix} for new defects. {review} is context: the rest of the change was reviewed at {prev}.
3. A real defect outside the fix diff is still a blocker; its Fix cell starts `(outside the fix)`."""
SHAPE = """Write the Review block in this shape; replace a `none` with your items, or keep it (the bar reads an empty
blocker heading as an open blocker):
```text
### Review
VERDICT: CLEAN or BLOCKED
- rules: {base}
- reviewed at: {head}
- gates at {head7}: rc PENDING (run by {who})
| Severity | Location | Evidence | Trigger | Consequence | Fix |
|---|---|---|---|---|---|
### Blockers
none
### Advisories
none
### Notes
```"""


class Refused(Exception):
    """exit code, one line."""


def opts(argv, names):
    """{--name: value} for --name value pairs; Refused(2) on an unknown, repeated or valueless argument."""
    out = {}
    for i in range(0, len(argv), 2):
        if argv[i] not in names or argv[i] in out or i + 1 >= len(argv):
            raise Refused(2, USAGE)
        out[argv[i]] = argv[i + 1]
    return out


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True)


def commit(root, rev):
    """The full sha of a commit rev names, or None."""
    r = git(root, "rev-parse", "--verify", "-q", rev + "^{commit}")
    return r.stdout.decode().strip() if r.returncode == 0 else None


def clean(prev):
    """True when a review's one verdict line, as the bar reads it (pr_body.ANY_VERDICT), says CLEAN."""
    said = [l for _, l in pr_body.lines(prev) if pr_body.ANY_VERDICT.match(l) and not pr_body.GATES_VERDICT.match(l)]
    m = len(said) == 1 and pr_body.VERDICT.match(said[0])
    return bool(m) and m.group(1).upper() == "CLEAN"


def bare(cell):
    return re.sub(r"^[\s*_`]+|[\s*_`]+$", "", cell)


def tables(rows):
    """[(n, {header: index}, cells)] for every table row after a separator, with the header row above it."""
    out, head = [], None
    for k, (n, l) in enumerate(rows):
        lead = pr_body.LEAD.match(l)
        s = l[lead.end():] if lead and not l.lstrip().startswith("|") else l
        if pr_body.is_sep(s.strip()) and k:
            head = {bare(c).lower(): i for i, c in enumerate(gates.split_row(rows[k - 1][1]))}
        elif head is not None and "|" in s:
            out.append((n, head, gates.split_row(s)))
        else:
            head = None
    return out


def advisories(text, rows=None):
    """The open items a review asks to file: rows of severity advisory, and the list items under `### Advisories`. rows:
    pr_body.lines rows already read (a fill region), in place of text."""
    rows = pr_body.lines(text) if rows is None else rows
    found = []
    for n, head, cells in tables(rows):
        cell = lambda name: bare(cells[head[name]]) if name in head and head[name] < len(cells) else ""
        if cell("severity").lower() == "advisory":
            found.append((n, cell("location") + (": " + cell("evidence") if cell("evidence") else "") + ("; " + cell("fix") if cell("fix") else "")))
    on, item = 0, None  # item: found's index of the list item a wrapped line may continue
    for k, (n, l) in enumerate(rows):
        lv = pr_body.level(rows, k)
        if lv:
            on = lv if re.fullmatch(r"\s*#{1,6}\s+[\W_]*Advisories[\W_]*", l, re.I) else 0 if lv <= on or not on else on
            item = None
            continue
        lead = pr_body.LEAD.match(l)
        if on and lead and l[lead.end():].strip():
            said = l[lead.end():].strip()
            item = None if pr_body.NONE.fullmatch(said) else len(found)
            found += [] if item is None else [(n, said)]
        elif on and item is not None and l.strip() and l[:1].isspace():
            found[item] = (n, found[item][1] + " " + l.strip())  # a wrapped line continues the item above
    return [t for _, t in sorted(found)]


def open_blockers(text):
    """The lines of a review's open blockers, as the bar reads them: the lines pr_body.review_rules reports as a blocker
    row, a must-fix item or a blocker, with a blocker heading's section."""
    rows = pr_body.lines(text)
    nums = {int(m.group(1)) for m in map(FOUND.match, pr_body.review_rules(rows, None)) if m}
    got = {}
    for k, (n, l) in enumerate(rows):
        if n not in nums:
            continue
        got[n], lv = l, pr_body.level(rows, k)
        if lv:  # a heading: its section, as pr_body.blocker read it (an ATX heading's next line, a setext one's after the rule)
            for j in range(k + (1 if pr_body.HEADING.match(l) else 2), len(rows)):
                if 0 < pr_body.level(rows, j) <= lv:
                    break
                if rows[j][1].strip():
                    got[rows[j][0]] = rows[j][1]
    return [got[n] for n in sorted(got)]


def fenced(lines):
    """lines inside a fence longer than any backtick run they hold, so none can close it."""
    ticks = "`" * max([4] + [len(m) + 1 for l in lines for m in re.findall(r"`+", l)])
    return [ticks + "text"] + lines + [ticks]


def prompt(path, feature, base):
    """The Inspector prompt of the trusted kit's review-loop.md, filled."""
    doc = (HERE.parent / "docs" / "review-loop.md").read_text()
    m = re.search(r"^## Inspector prompt.*?^```text\n(.*?)^```", doc, re.M | re.S)
    if not m:
        raise Refused(2, "kit/docs/review-loop.md holds no Inspector prompt block")
    return (m.group(1).replace("<patch file>", str(path)).replace("<.specs/features/<feature>/>", ".specs/features/%s/" % feature)
            .replace("<feature>", feature).replace("<base>", base))


def brief(argv):
    o = opts(argv, ("--specs", "--range", "--feature", "--out", "--since", "--prev", "--who"))
    if not {"--specs", "--range", "--feature", "--out"} <= set(o) or ("--since" in o) != ("--prev" in o):
        raise Refused(2, USAGE)
    if not FEATURE.fullmatch(o["--feature"]) or not RANGE.fullmatch(o["--range"]) or not WHO.fullmatch(o.get("--who", "the session")):
        raise Refused(2, "--feature must be a feature folder name, --range BASE...HEAD and --who one line without parentheses; " + USAGE)
    specs = Path(o["--specs"]).resolve()
    root, out = specs.parent, Path(o["--out"])
    try:
        c = tiers.classify(root, (specs / "steering" / "autonomy.md").relative_to(root).as_posix(), o["--range"], specs)
    except ValueError as e:
        raise Refused(2, "tiers: " + str(e))
    base, head = c["base"], c["head"]
    prev = None
    if "--since" in o:
        since = commit(root, o["--since"])
        if not since or git(root, "merge-base", "--is-ancestor", since, head).returncode:
            raise Refused(1, "--since %s is not an ancestor of %s" % (o["--since"], head[:12]))
        try:
            prev = Path(o["--prev"]).read_text(errors="replace")
        except OSError as e:
            raise Refused(2, "--prev: %s" % e)
        said = re.findall(r"^- reviewed at: *([0-9a-f]{7,40})\s*$", prev, re.M)
        if len(said) != 1 or commit(root, said[0]) != since:
            raise Refused(1, "--prev %s: its - reviewed at: is not %s (found %s)" % (o["--prev"], since[:12], ", ".join(said) or "none"))
        blockers, recorded = open_blockers(prev), advisories(prev)
        if not blockers and not clean(prev):
            raise Refused(1, "--prev %s is not CLEAN but holds no open blocker the bar reads: quote them by hand" % o["--prev"])
    patches = [("review.patch", base)] + ([("fix.patch", since)] if prev is not None else [])
    diffs = {}
    for name, a in patches:
        r = git(root, *DIFF, a, head)
        if r.returncode:
            raise Refused(2, "git diff %s..%s: %s" % (a[:12], head[:12], r.stderr.decode(errors="replace").strip()))
        diffs[name] = r.stdout
    text = prompt(out.resolve() / "review.patch", o["--feature"], base).rstrip("\n").split("\n")
    text += ["", DEEP if c["reviewer"] == "deep" else "Depth: standard"]
    if prev is not None:
        text += ["", "Scope: a re-review after a fix round. The change was reviewed at %s; %s holds what changed since." % (since, out.resolve() / "fix.patch"),
                 "", "The open blockers of that review, quoted (its findings, not yours):" if blockers else "That review left no open blocker."]
        text += fenced(blockers) if blockers else []
        text += ["", "Already recorded advisories, quoted (do not repeat them):"] + fenced(["- " + a for a in recorded]) if recorded else []
        text += ["", ASK.format(fix=out.resolve() / "fix.patch", review=out.resolve() / "review.patch", prev=since)]
    text += [""] + SHAPE.format(base=base, head=head, head7=head[:7], who=o.get("--who", "the session")).split("\n")
    out.mkdir(parents=True, exist_ok=True)  # after every refusal: a refused brief writes nothing
    for name, data in diffs.items():
        (out / name).write_bytes(data)
    (out / "brief.md").write_text("\n".join(text) + "\n")
    print("depth: deep, adversarial" if c["reviewer"] == "deep" else "depth: standard")
    print("- why: %s (%s)" % (c["tier"], ", ".join(c["top"][:5]) or "no files"))
    for name in list(diffs) + ["brief.md"]:
        print("- wrote: %s" % (out / name))
    return 0


def gates_line(argv):
    o = opts(argv, ("--review", "--gates"))
    if set(o) != {"--review", "--gates"}:
        raise Refused(2, USAGE)
    path = Path(os.path.realpath(o["--review"]))  # a symlink keeps pointing at the file
    try:
        text, gate = path.read_bytes().decode("utf-8"), Path(o["--gates"]).read_text()
    except (OSError, UnicodeDecodeError) as e:
        raise Refused(2, str(e))
    found = pr_body.gates_lines(pr_body.lines(text))  # the lines the bar reads: none in a fence or a comment
    raw = re.split(r"(\r\n|\r|\n)", text)  # lines at even indexes, each line's own ending after it: walk's numbering
    m = len(found) == 1 and LINE.fullmatch(raw[2 * found[0][0] - 2])
    if not m:
        raise Refused(1, "%s holds %d gates lines, not one `- gates at <sha>: rc <PENDING or n> (run by <who>)`" % (path, len(found)))
    g = gate.replace("\r\n", "\n").split("\n")
    start = max((i for i, l in enumerate(g) if l.strip() == "### Gates"), default=None)
    end = next((j for j in range(start + 1, len(g)) if g[j].startswith("- verdict:")), None) if start is not None else None
    if end is None:
        raise Refused(1, "%s has no ### Gates block through a - verdict: line" % o["--gates"])
    block = g[start:end + 1]
    commits = [l[len("- commit: "):].strip() for l in block if l.startswith("- commit: ")]
    sha = m.group(2)
    if len(commits) != 1 or not re.fullmatch(r"[0-9a-f]{7,40}", commits[0]) or not (sha.startswith(commits[0]) or commits[0].startswith(sha)):
        raise Refused(1, "the gate block's - commit: %s does not match the review's gates line at %s" % (", ".join(commits) or "(none)", sha[:12]))
    if not pr_body.GATES_VERDICT.fullmatch(block[-1].rstrip()):
        raise Refused(1, "the gate block's verdict is not one gates.py writes: %s" % block[-1][:80])
    rc = "0" if block[-1].startswith("- verdict: ready (") and "- tree changed during gates" not in block else "1"
    raw[2 * found[0][0] - 2] = m.group(1) + rc + m.group(4)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".gates-line-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write("".join(raw).encode("utf-8"))
        os.chmod(tmp, stat.S_IMODE(path.stat().st_mode))
        os.replace(tmp, str(path))
    except BaseException:
        os.unlink(tmp)
        raise
    print("gates-line: rc %s at %s (%s)" % (rc, sha[:12], path))
    return 0


def pulls(repo, branch):
    """The PRs merged into branch, in merge order, from one paged REST list."""
    q = urllib.parse.urlencode({"state": "closed", "base": branch, "per_page": 100})
    try:
        r = subprocess.run(["gh", "api", "--paginate", "repos/%s/pulls?%s" % (repo, q)], capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refused(2, "gh api: %s" % e)
    if r.returncode:
        raise Refused(2, "gh api failed: %s" % (r.stderr.strip().splitlines() or ["rc %d" % r.returncode])[-1])
    if not r.stdout.strip():
        raise Refused(2, "gh api printed nothing")
    out, at, got = r.stdout, 0, []
    try:
        while out[at:].strip():  # an older gh prints one array per page
            page, at = json.JSONDecoder().raw_decode(out, len(out) - len(out[at:].lstrip()))
            if not isinstance(page, list):
                raise ValueError
            got += page
    except ValueError:
        raise Refused(2, "gh api printed no JSON list")
    ok = [p for p in got if isinstance(p, dict) and isinstance(p.get("number"), int) and isinstance(p.get("merged_at"), str)]
    return sorted(ok, key=lambda p: p["merged_at"])


def out_of_scope(text):
    """The top-level bullets of the Out of scope section as a reader sees it (ready.walk: fences and comments skipped),
    wrapped lines joined, a `None` dropped. One pointer item stands in when the section holds other lines and no bullet,
    or when the walk ends at an ambiguous opener before the section is read."""
    raw = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")  # walk's line numbers
    items, used, spans, on, stop = [], set(), [], False, 0
    for n, l in ready.walk(text):
        if l == ready.AMBIGUOUS:
            stop = n
            break
        if re.match(r"#{1,6}\s", l):
            if on:
                spans[-1] = (spans[-1][0], n)
            on = SCOPE.fullmatch(l) is not None
            if on:
                spans.append((n, len(raw) + 1))
        elif on and re.match(r"[-*+]\s+\S", l):
            items.append(l[1:].strip())
            used.add(n)
        elif on and items and l[:1].isspace() and l.strip():
            items[-1] += " " + l.strip()
            used.add(n)
    items = [t for t in items if not pr_body.NONE.fullmatch(t)]
    if stop and (on or any(SCOPE.fullmatch(x) for x in raw[stop - 1:])):
        return items + ["requirements.md reads as ambiguous HTML from line %d on: read its Out of scope there" % stop]
    said = any(raw[i - 1].strip() and i not in used for a, b in spans for i in range(a + 1, b))
    return items or (["the Out of scope section has no bullet list: read it in requirements.md"] if said else [])


def unblock(t):
    """t with every < outside a code span written &lt;: raw HTML in an item (a comment opener at a block start, an
    unclosed <details> anywhere) would hide what follows it in the issue, and an entity never turns back into a tag. A
    backslash before a backtick makes the spans unsure: then every <."""
    if "\\`" in t:
        return t.replace("<", "&lt;")
    out, at = [], 0
    for m in SPAN.finditer(t):
        out += [t[at:m.start()].replace("<", "&lt;"), m.group(0)]
        at = m.end()
    return "".join(out + [t[at:].replace("<", "&lt;")])


def cut(lines):
    """The body, cut at a line end under CAP characters with a last line naming the items cut."""
    text = "\n".join(lines).rstrip("\n")
    if len(text) < CAP:
        return text
    keep, size = [], 100  # 100: room for the count line
    for l in lines:
        if size + len(l) + 1 >= CAP:
            break
        keep.append(l)
        size += len(l) + 1
    gone = sum(l.startswith("- ") for l in lines[len(keep):])
    return "\n".join(keep + ["", "(%d more items cut at the issue's size limit: the merged PRs hold them)" % gone])


def follow_up(argv):
    as_json = "--json" in argv
    a = opts([x for x in argv if x != "--json"], ("--repo", "--integration", "--feature", "--requirements", "--pr"))
    if len(a) != 4 + ("--pr" in a) or not (REPO.fullmatch(a["--repo"]) and BRANCH.fullmatch(a["--integration"])
                                           and FEATURE.fullmatch(a["--feature"]) and PRS.fullmatch(a.get("--pr", "1"))):
        raise Refused(2, USAGE)
    want = {int(n) for n in a["--pr"].split(",")} if "--pr" in a else None
    try:
        scope = out_of_scope(Path(a["--requirements"]).read_text(encoding="utf-8"))
    except (OSError, UnicodeError) as e:
        raise Refused(2, "requirements: %s" % e)
    prs, seen, parts = pulls(a["--repo"], a["--integration"]), set(), []
    if want is not None:  # a story without an integration branch: its task PRs by number (#650 task 5)
        prs = [p for p in prs if p["number"] in want]
        gone = sorted(want - {p["number"] for p in prs})
        if gone:
            raise Refused(2, "--pr: %s not merged into %s" % (", ".join("#%d" % n for n in gone), a["--integration"]))
    for p in prs:
        rows = pr_body.lines(p.get("body") or "")
        _, region, why = pr_body.split(rows)
        items = []
        for t in advisories("", rows if why else region):
            k = " ".join(t.split())
            if k not in seen:
                seen.add(k)
                items.append("- %s [#%d]" % (unblock(k), p["number"]))
        if items:
            parts += ["## %s (#%d)" % (unblock(" ".join(str(p.get("title")).split())), p["number"]), ""] + items + [""]
    count = len(seen) + len(scope)
    title = "%s follow-ups: what the story left out" % a["--feature"]
    head = "Assembled by `inspection.py follow-up` from the %d merged PR%s into `%s`%s: their open advisories, then the requirements' Out of scope." % (
        len(prs), "" if len(prs) == 1 else "s", a["--integration"], " (--pr %s)" % a["--pr"] if want else "")
    body = cut([head, ""] + parts + (["## Out of scope (requirements.md)", ""] + ["- " + unblock(s) for s in scope] if scope else []))
    if as_json:
        print(json.dumps({"title": title, "body": body, "count": count}))
    else:
        print("%s\n\n%s" % (title, body) if count else "follow-up: none")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    modes = {"brief": brief, "gates-line": gates_line, "follow-up": follow_up}
    try:
        if not argv or argv[0] not in modes:
            raise Refused(2, USAGE)
        return modes[argv[0]](argv[1:])
    except Refused as e:
        print("inspection: " + e.args[1], file=sys.stderr)
        return e.args[0]


if __name__ == "__main__":
    sys.exit(main())
