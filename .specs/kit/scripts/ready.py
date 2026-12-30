#!/usr/bin/env python3
"""Check a PR description's `### Gates` block against the repository and print a `### Readiness` block. Python 3.8+, stdlib only.

Usage: python3 .specs/kit/scripts/ready.py [--specs DIR] [--range A...B [--scoped]] [--pr FILE] [--json] [--auto-merge] | --help
       default DIR = the .specs/ this script is installed in; PR text comes from FILE, else stdin.

Reads only: it runs no command, and never executes or evals anything from the PR text. Base and head are as in
tiers.py: staged mode, a preflight before the commit (base = tiers.py's staged base, head the index; the block's
commit must be HEAD, and `+dirty` while files are staged) or --range, the binding check after the commit (base =
merge-base A B, head B; the block's commit must be B, a prefix of at least 7 hex, and not dirty). Run it from a
trusted copy of the kit (a worktree of the base), never the PR's own.
Gates: the labels come from the Gates table of steering/spec-rules.md at the base, never the working tree, and the
head's table (the index in staged mode) must equal it row for row: a changed table goes to the human. Every label
needs a `- <label>: pass (...)` row; a missing, `not run` or FAIL row, a repeated label, a stale or dirty commit, a
`- tree changed during gates` line, or a verdict other than `ready (N passed)` is not ready. A row whose label is not
in the base's table is a warning, never trusted. The block's Risk tier (tiers.py) is printed.
--scoped (opt-in, with --range, never with --auto-merge: a factory task PR into its integration branch) takes gates.py's
scoped block as provenance.py --scoped does: rows outside scoped_need may read `skipped (out of scope)`.
Exit 0 ready, 1 not ready, 2 bad argument or unreadable input (a bad spec-kit.json included).
Review: both model ids (families = first `-` token, same family is a warning), `rules:` a prefix of the base, an optional
`- reviewed at: <sha>` (the commit the review read, which provenance.py checks at the merge; not a sha is not ready), `- rounds: <n>` (any list item, `-`, `*` or `+`, any case, spaces around the colon; at most 2
fix rounds: more, a value that is not a non-negative integer or a rounds item that does not parse is not ready; a missing line is a warning), one
verdict table (a pipe line naming blocker or advisory outside it is not ready, and so is a line after the block whose
first cell is blocker or advisory; `_`, `*`, backticks around a severity drop); a blocker with file:line, evidence,
trigger and consequence is open and not ready; an empty cell makes it advisory; a Location that is not file:line is not
ready.
Verification: each `- [REQ] <path or URL>: ...` line needs a REQ defined in a requirements.md at the head, and a path
that is a regular file at the head (index in staged mode; no `..`, no absolute path, no symlink); a URL is `declared,
not fetched`. A missing block changes nothing.
Human `none` is reported as `spot` when the tier's evidence is not eligible or, with --range, the base is not the
merged_ref tip (as tiers.py labels it: `base <sha7> is behind <ref>: update the branch`), the change is over the
size cap (files, lines, changed bytes, or a Git LFS pointer) or edits a test other than by adding lines (tiers.small, as the label), the review shares the implementer's model
family, or its `- complexity: trivial|non-trivial` line is missing or not `trivial` (`reviewer: complexity <value or missing>`;
a repeated complexity line is not ready): `- human: none → spot (<why>)`, --json tier.human_why; the exit code is unchanged.
--auto-merge: the one test for a merge without a human. Exit 0 only when the verdict is `ready`, the reported human
is `none` and there is no warning (no human reads one on that path); otherwise exit 1 and `auto-merge: no (<why>)`.
A `Human-Findings:` line (any case, spaces around the colon) in the raw PR text, read before comments and fences are
dropped, or, with --range, in a commit message of base..head, is a warning in every mode: the human writes it at the merge. A
non-required platform job runs it from a trusted worktree of the base with --range <base sha>...<head sha>, the base
the merged_ref tip and the merge base of the two (without
--range, `auto-merge: no`); on exit 0 only, it approves with a non-agent identity and enables auto-merge (review-loop.md
step 5), squashing with the PR text it checked as the body. --range ends are resolved as in tiers.py: a tag or an ambiguous name is exit 2. Without the flag the exit code is as above.
--json: {verdict, gates, tier, review, verification, warnings, auto_merge}.
"""
import json
import posixpath
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__ (guarded path)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gates  # noqa: E402
import scan_text  # noqa: E402
import spec_lint  # noqa: E402
import tiers  # noqa: E402

USAGE = "usage: ready.py [--specs DIR] [--range A...B [--scoped]] [--pr FILE] [--json] [--auto-merge] | --help"
ROW = re.compile(r"- (.+?): (pass \(.*\)|FAIL \(exit -?\d+\)|not run|skipped \(out of scope\))")
CODE = re.compile(r"(`+).+?\1")
COMMENT = re.compile(r"<!--(?:-?>|.*?-->)")  # <!--> and <!---> close where they open (CommonMark)
# what may open an HTML comment or block that GitHub hides, outside a closed `<!--...-->` pair: never emulated, refused
OPENER = re.compile(r"<!--|<\?|<![A-Za-z]|<!\[CDATA\[")
AMBIGUOUS = "\0ambiguous"  # walk's last row at an ambiguous opener (a NUL in the text reads as U+FFFD: never forged)
TAG = re.compile(r"(?:\s*(?:[>*+-]|\d+[.)]))*\s*</?[A-Za-z]")  # a line that starts with a tag, behind any quote or list lead
RAW = re.compile(r"(?:\s*(?:[>*+-]|\d+[.)]))*\s*<(?:script|pre|style|textarea)\b", re.I)
RAW_END = re.compile(r"</(?:script|pre|style|textarea)>", re.I)
BREAKS = dict.fromkeys(map(ord, "\v\f\x1c\x1d\x1e\x85\u2028\u2029"), " ")  # splitlines' breaks besides \n and \r


def human_findings(text):
    """True when any line carries a Human-Findings: trailer. Wider than tiers.findings() (leading or inner spaces, any
    case, every line break splitlines knows, CR included): refusing more is the safe side."""
    return any(re.match(r"\s*Human-Findings\s*:", line, re.I) for line in text.splitlines())


def cut(line, raw):
    """(line without its closed `<!--...-->` pairs, True when an OPENER is left). raw "yes": raw HTML, which reads no
    code span; "maybe": raw HTML or markdown, so pairs that differ with and without code spans are ambiguous too."""
    masked = CODE.sub(lambda c: "\1" * len(c.group()), line)  # a `<!--` in a code span is text in markdown
    pairs = [c.span() for c in COMMENT.finditer(line if raw == "yes" else masked)]
    if raw == "maybe" and pairs != [c.span() for c in COMMENT.finditer(line)]:
        return line, True
    for s, e in reversed(pairs):
        line, masked = line[:s] + line[e:], masked[:s] + masked[e:]
    return line, bool(OPENER.search(line if raw else masked))


def walk(text, marks=None):
    """[(line number, line)] of the text a reader sees, in document order: lines split on \\n only (CR LF and CR read as
    \\n); a fence first, and nothing inside it is a comment. Outside one, a `<!--` at 0 to 3 spaces that does not close
    on its line hides up to the first line holding `-->`, and a comment closed on its line is cut out. GitHub's HTML
    blocks are not emulated: any other `<!--`, a `<?`, `<!X` or `<![CDATA[` (outside a code span, and on a line that
    starts with a tag even inside one), or a fence opened before a blank line ends a run of lines that started with a
    tag (or before `</pre>` and the like), is ambiguous: the walk ends there with the row (line number, AMBIGUOUS). A
    line that is a key of marks, stripped, becomes its value (a NUL in the text reads as U+FFFD, as a browser shows it,
    so the text cannot forge a value or AMBIGUOUS)."""
    out, fence, comment, html, marks = [], None, False, None, marks or {}
    for n, line in enumerate(text.replace("\0", "\ufffd").replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
        m = re.match(r"\s*(`{3,}|~{3,})(.*)", line)
        if html == "blank" and not line.strip(" \t"):  # a blank line ends a run that started with a tag
            html = None
        if comment:
            if "-->" not in line:
                continue
            comment, (line, odd) = False, cut(line.split("-->", 1)[1], "yes")  # the rest of a comment's last line is raw
            if odd:
                return out + [(n, AMBIGUOUS)]
            if line.strip():
                out.append((n, line))
            continue
        if fence:  # closes on its own character, at least as long, with no info string (CommonMark)
            fence = None if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip() else fence
            continue
        if line.strip() in marks:
            out.append((n, marks[line.strip()]))
            continue
        if m and re.match(" {0,3}[`~]", line) and not (m.group(1)[0] == "`" and "`" in m.group(2)):  # 4+ spaces, a tab or ```x``` is code
            if html:  # GitHub may read this fence as raw HTML, where a `<!--` hides
                return out + [(n, AMBIGUOUS)]
            fence = m.group(1)
            continue
        if re.match(r" {0,3}<!--", line) and not COMMENT.match(line.lstrip(" ")):
            comment = True
            continue
        html = html or (RAW_END if RAW.match(line) else "blank" if TAG.match(line) else None)
        line, odd = cut(line, "yes" if re.match(r" {0,3}<!--", line) else "maybe" if html or re.match(r" {0,3}<", line) else None)
        if odd:
            return out + [(n, AMBIGUOUS)]
        out.append((n, line))
        if html is RAW_END and RAW_END.search(line):
            html = None
    return out


def visible(text):
    """The text a reader sees, as walk() reads it, so a hidden block counts for nothing: nothing after an ambiguous opener
    counts (provenance then finds no Gates block and refuses). Every other break splitlines knows
    (U+2028 among them) reads as a space: GitHub breaks lines on \\n and \\r only, and the checks split this text again.
    A final line end ends the last line, as splitlines reads it: no empty line follows."""
    rows = walk(re.sub(r"(?:\r\n|\r|\n)\Z", "", text))
    return "\n".join(line for _, line in rows if line != AMBIGUOUS).translate(BREAKS)


def verdictish(line):
    """True for a line with a pipe and a severity word; a code span quoting a pattern, `foo|bar`, holds no pipe that counts (#931)."""
    bare = re.sub(r"`[^`]*`", lambda m: m[0] if re.search("blocker|advisory", m[0], re.I) else "", line)
    return "|" in bare and bool(re.search("blocker|advisory", line, re.I))


def block(text, heading):
    """The lines of every `### heading` block (up to the first line that is not a `- ` item or blank), as a list."""
    out, cur = [], None
    for line in text.splitlines():
        if line.strip() == "### " + heading:
            cur = []
            out.append(cur)
        elif cur is not None and line.startswith("- "):
            cur.append(line.rstrip())
        elif cur is not None and line.strip():
            cur = None
    return out


def check_gates(text, labels, head, ranged, staged=False, need=None):
    """{ok, passed, total, commit, problems, warnings} for the PR's Gates block against the base's labels. With need (the
    labels a scoped run had to run), a label outside it may read `skipped (out of scope)` and the verdict may name them."""
    blocks, problems, warnings, status, sha = block(text, "Gates"), [], [], {}, None
    if len(blocks) != 1:
        problems.append("needs exactly one ### Gates block, found " + str(len(blocks)))
    for line in blocks[0] if len(blocks) == 1 else []:
        m = ROW.fullmatch(line)
        if m:
            status.setdefault(m.group(1), []).append(m.group(2))
        elif line.startswith("- commit: "):
            sha = line[len("- commit: "):].strip()
        elif re.fullmatch(r"- verdict: ready \(\d+ passed%s\)" % ("" if need is None else r"(?:, \d+ out of scope)?"), line):
            status[" verdict"] = ["ok"]
    for label in labels:
        got = status.get(label)
        if not got:
            problems.append("lane '" + label + "' is missing")
        elif len(got) > 1:
            problems.append("lane '" + label + "' appears " + str(len(got)) + " times")
        elif not got[0].startswith("pass (") and not (need is not None and label not in need and got[0].startswith("skipped")):
            problems.append("lane '" + label + "' is " + got[0].split(" (")[0])
    warnings += ["row '" + k + "' is not in the base's Gates table; ignored" for k in status if k not in labels and k != " verdict"]
    if blocks and " verdict" not in status:
        problems.append("block has no `- verdict: ready (N passed)` line")
    dirty = bool(sha) and sha.endswith("+dirty")
    bare = (sha or "")[:-len("+dirty")] if dirty else (sha or "")
    if not re.fullmatch(r"[0-9a-f]{7,40}", bare) or not (head or "").startswith(bare):
        problems.append("block commit " + (sha or "(none)") + " is not the head " + (head or "?")[:7])
    elif dirty and ranged:
        problems.append("block commit " + sha + " was dirty")
    elif staged and not ranged and not dirty:
        problems.append("block commit " + sha + " is clean but files are staged; it needs +dirty")
    if blocks and "- tree changed during gates" in blocks[0]:
        problems.append("gates changed the tree during the run: the commit is not what they checked (gitignore gate output)")
    passed = sum(1 for k in labels if len(status.get(k, [])) == 1 and status[k][0].startswith("pass ("))
    return {"ok": not problems, "passed": passed, "total": len(labels), "commit": sha, "problems": problems,
            "warnings": warnings}


def scoped_need(root, rows, base, head, rules):
    """The labels a scoped block must pass: gates.scope of merge-base(base, head)..head under rows (the base's table, with
    globs), rules the table file from root. Raises ValueError on no merge base or a git failure (provenance and --scoped)."""
    mb, pre = gates.git(root, "merge-base", base, head), gates.git(root, "rev-parse", "--show-prefix")
    if mb.returncode or pre.returncode or not mb.stdout.strip():
        raise ValueError("no merge base of %s and %s, or git failed" % (base[:10], head[:10]))
    diff = gates.git(root, "diff", "--no-renames", "--no-relative", "--ignore-submodules=none", "--name-only", "-z", mb.stdout.strip(), head)
    if diff.returncode:
        raise ValueError("git diff %s %s failed" % (mb.stdout[:10], head[:10]))
    return gates.scope(rows, [p for p in diff.stdout.split("\0") if p], pre.stdout.strip("\n") + rules)[0]  # from the top


def family(model):
    # shortcut: fixed vendor and bare-name lists; unlisted regions or vendors and new bare names are missed. A miss
    # leaves Human none unbarred; replace with a profile table when a repo mixes providers behind one family name.
    """First `-_.:@` token of a model id once a provider path or prefix (`bedrock/`, `us.anthropic.`, `anthropic:`) is dropped."""
    m = re.sub(r"^(?:(?:us|eu|apac|global)\.)?(?:(?:anthropic|openai|google|meta|mistral|amazon|cohere)[.:])?", "", model.lower().rsplit("/", 1)[-1])
    t = re.split(r"[-_.:@]", m)[0]
    return {"opus": "claude", "sonnet": "claude", "haiku": "claude", "fable": "claude", "o1": "gpt", "o3": "gpt", "o4": "gpt", "codex": "gpt"}.get(t, t)


def check_review(text, base, want="standard"):
    """{implementer, reviewer, same_family, rules, rounds, complexity, blockers, advisories, problems, warnings} for the ### Review block."""
    # shortcut: 106 lines, over hygiene's 80 (missed by the v110 audit); #203 splits it
    r = {"implementer": None, "reviewer": None, "reviewer_tier": None, "same_family": False, "rules": None, "reviewed_at": None, "rounds": None, "complexity": None, "blockers": [], "advisories": [],
         "problems": [], "warnings": []}
    lines, cur, n, after = [], False, 0, []
    for line in text.splitlines():
        if line.strip() == "### Review":
            cur, n = True, n + 1
        elif cur and re.match(r"#{1,3}(\s|$)", line):  # a #### sub-heading or `#2 ...` stays inside the block
            cur = False
        elif cur:
            lines.append(line.rstrip())
        elif n:
            after.append(line)
    if n != 1:
        r["problems"].append("needs exactly one ### Review block, found " + str(n))
        return r
    seen, rows = set(), 0
    for line in lines:
        m = re.fullmatch(r"- (implementer|reviewer|rules|reviewed at): *(\S*)(?: *\((\w+)\))?.*", line)
        if m:
            if m.group(1) in seen:
                r["problems"].append("review " + m.group(1) + " repeated: one line per Review block")
            seen.add(m.group(1))
            r[m.group(1).replace(" ", "_")] = m.group(2) or None
            if m.group(1) == "reviewer":
                r["reviewer_tier"] = (m.group(3) or "").lower() or None
        elif re.match(r"- complexity\b", line, re.I):
            m = re.fullmatch(r"- complexity: *(\S+) *", line, re.I)
            if r["complexity"] is not None or any(x.startswith("review complexity") for x in r["problems"]):
                r["problems"].append("review complexity repeated: one `complexity:` line per Review block")
            elif m:
                r["complexity"] = m.group(1).lower()
            else:
                r["problems"].append("review complexity line unreadable: " + line.strip()[:30])
        elif re.match(r"\s*[-*+]\s*rounds\b", line, re.I):
            m = re.fullmatch(r"\s*[-*+]\s*rounds\s*:(.*)", line, re.I)
            v = m.group(1).strip() if m else None
            if v is None:
                r["problems"].append("review rounds line unreadable: " + line.strip()[:30])
            elif r["rounds"] is not None or any(x.startswith("review rounds") for x in r["problems"]):
                r["problems"].append("review rounds repeated: one `rounds:` line per Review block")
            elif re.fullmatch(r"[0-9]{1,6}", v):
                r["rounds"] = int(v)
            else:
                r["problems"].append("review rounds '" + v[:20] + "' is not a non-negative integer")
        elif line.startswith("|"):
            c = gates.split_row(line) + [""] * 6
            if c[0].lower() == "severity" or set("".join(c)) <= set("-: "):
                continue
            sev = c[0].strip("_*` ").lower()  # markdown emphasis on the severity does not change it
            if sev not in ("blocker", "advisory"):
                r["problems"].append("verdict row has severity '" + c[0] + "', not blocker or advisory")
                continue
            rows += 1
            loc = c[1] if re.fullmatch(r"`?[^\s:#`]+(?::\d+(?:[-\u2013]\d+)?(?::\d+)?|#L\d+(?:-L\d+)?)`?", c[1]) else ""
            if sev == "blocker" and c[1] and not loc:
                r["problems"].append("blocker location unreadable: " + c[1])
                continue
            empty = [n for n, v in (("location", loc), ("evidence", c[2]), ("trigger", c[3]), ("consequence", c[4])) if not v]
            if sev == "blocker" and not empty:
                r["blockers"].append(c[1])
                r["problems"].append("open blocker at " + c[1])
            else:
                r["advisories"].append(c[1])
                if sev == "blocker":
                    r["warnings"].append("blocker at '" + c[1] + "' is advisory (no " + ", no ".join(empty) + ")")
    # any pipe line naming a severity (no \b: `_advisory_` has none) is a verdict row; one outside the table fails closed
    # shortcut: a second row reader beside task.parse_review (#212); v110 task 16 (#184) makes it one kit helper
    every, cols = sum(map(verdictish, lines)), ["severity", "location", "evidence", "trigger", "consequence", "fix"]  # REQ-V060-13: these six
    if not any(l.startswith("|") and [c.lower() for c in gates.split_row(l)] == cols for l in lines):
        r["problems"].append("review has no verdict table")
    if every != rows:
        r["problems"].append("malformed review: %d verdict rows in the block, %d in the table" % (every, rows))
    # the first cell only (list and quote markers dropped), so a trade-off table naming a blocker passes; a
    # `## Review at fix round N` log still counts
    # shortcut: misses a verdict table above `### Review`, `| P1 blocker |` after the block, an unclosed fence in a list
    # item, and a list item's fence opened at 4+ spaces but closed at 3 or fewer: each needs container-block tracking
    # (a first try at the last one opened three new holes) or would flag valid bodies; upgrade if one is seen in a real PR
    lead = r"^\s*(?:(?:[-*+>]|\d+[.)])\s*)+"
    if any("|" in l and gates.split_row(re.sub(lead, "", l))[0].strip("_*` ").lower() in ("blocker", "advisory") for l in after):
        r["problems"].append("verdict row outside the ### Review block")
    for who in ("implementer", "reviewer"):
        if not r[who]:
            r["problems"].append("review has no " + who + " model id")
    if r["implementer"] and r["reviewer"]:
        fam = [family(r[k]) for k in ("implementer", "reviewer")]
        r["same_family"] = fam[0] == fam[1]
        if r["same_family"]:
            r["warnings"].append("reviewer " + r["reviewer"] + " is in the implementer's family '" + fam[0] + "'; it bars Human none")
    # shortcut: warning only; slice 4 makes a reviewer below the label's reviewer blocking.
    if r["reviewer"] and want == "deep" and r["reviewer_tier"] != "deep":
        r["warnings"].append("reviewer tier below the label's reviewer (" + (r["reviewer_tier"] or "none") + " < " + want + ")")
    # shortcut: rounds are declared by the lead, not counted; count them from the frozen patch files if the numbers prove wrong.
    if r["rounds"] is None and not any(x.startswith("review rounds") for x in r["problems"]):
        r["warnings"].append("review has no `rounds: <n>` line (fix rounds per task, at most 2)")
    elif r["rounds"] is not None and r["rounds"] > 2:
        r["problems"].append("fix-round cap: rounds " + str(r["rounds"]) + " > 2; the task goes to the human")
    if "reviewed at" in seen and not re.fullmatch(r"[0-9a-f]{7,40}", r["reviewed_at"] or ""):
        r["problems"].append("review reviewed at " + (r["reviewed_at"] or "(none)")[:20] + " is not a sha")
    rules = r["rules"] or ""
    if not re.fullmatch(r"[0-9a-f]{7,40}", rules) or not (base or "").startswith(rules):
        r["problems"].append("review rules " + (rules or "(none)") + " is not the base " + (base or "?")[:7])
    return r


VLINE = re.compile(r"- \[([^\]\s]+)\] (\S+?):(?: .*)?")


def check_verification(text, root, head, ranged, req_pattern):
    """{lines: [{req, target, status}], problems} for the ### Verification block; reads git at the head, never the tree."""
    v, blocks = {"lines": [], "problems": []}, block(text, "Verification")
    if len(blocks) > 1:
        v["problems"].append("needs at most one ### Verification block, found " + str(len(blocks)))
    ref = head + ":" if ranged else ":"
    listing = ["ls-tree", "-r", "--name-only", "-z", head] if ranged else ["ls-files", "-z"]
    defined_re = re.compile(r"\[(" + req_pattern + r")\]")
    defined = set()
    for f in tiers.gitz(root, *listing) or []:
        if re.fullmatch(r"(?:.*/)?(?:features|domains)/[^/]+/requirements\.md", f):
            defined.update(defined_re.findall(tiers.git(root, "show", ref + f) or ""))
    for line in blocks[0] if len(blocks) == 1 else []:
        m = VLINE.fullmatch(line)
        if not m:
            v["problems"].append("verification line is not `- [REQ] <path or URL>: <what it shows>`: " + line[:60])
            continue
        req, target = m.groups()
        if re.match(r"https?://", target):
            status = "declared, not fetched"
        elif target.startswith("/") or ".." in target.split("/") or "\\" in target:
            status = "path outside the repository"
        else:
            path = posixpath.normpath(target)
            out = tiers.gitz(root, "--literal-pathspecs", "ls-tree" if ranged else "ls-files", "-z", *(["-s"] if not ranged else []), *([head] if ranged else []), "--", path) or []
            ent = [x.split() for x in out if x.partition("\t")[2] == path]  # a directory lists its children, not itself
            status = "ok" if ent and ent[0][0] in ("100644", "100755") else "symlink or not a file" if ent or out or path == "." else "missing at the head"
        v["lines"].append({"req": req, "target": target, "status": status})
        if req not in defined:
            v["problems"].append("verification REQ " + req + " is not defined in any requirements.md")
        if status not in ("ok", "declared, not fetched"):
            v["problems"].append("verification artifact " + target + ": " + status)
    return v


def refuse(msg):
    print("ready: " + msg, file=sys.stderr)
    return 2


def main(argv):
    # shortcut: 114 lines, over hygiene's 80 (missed by the v110 audit); #203 splits it
    if "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0
    specs, pr, rng, as_json = Path(__file__).resolve().parents[2], None, None, "--json" in argv
    auto, scoped = "--auto-merge" in argv, "--scoped" in argv
    argv = [a for a in argv if a not in ("--json", "--auto-merge", "--scoped")]
    for flag in ("--specs", "--pr", "--range"):
        if flag in argv:
            i = argv.index(flag)
            if i + 1 >= len(argv):
                return refuse(USAGE)
            value, argv = argv[i + 1], argv[:i] + argv[i + 2:]
            if flag == "--specs":
                specs = Path(value).resolve()
            elif flag == "--pr":
                pr = value
            elif re.fullmatch(r"[^.\s][^\s]*?\.\.\.?[^.\s][^\s]*", value):
                rng = value
            else:
                return refuse("--range needs A...B; " + USAGE)
    if argv:
        return refuse("unknown or repeated argument(s) " + " ".join(argv) + "; " + USAGE)
    if scoped and (auto or not rng):
        return refuse("--scoped needs --range and no --auto-merge; " + USAGE)
    try:
        text = Path(pr).read_text(encoding="utf-8", errors="replace") if pr else sys.stdin.read()
    except OSError as err:
        return refuse("cannot read " + str(pr) + ": " + err.strerror)
    # raw, before visible(): a trailer in a comment or a fence still lands in the squash body the job writes from this text
    hf = ["PR text carries Human-Findings: the human writes it at the merge"] if human_findings(text) else []
    text = visible(text)
    root, rel = specs.parent, "x"
    try:
        rel = (specs / "steering" / "spec-rules.md").relative_to(root).as_posix()
        change = tiers.classify(root, (specs / "steering" / "autonomy.md").relative_to(root).as_posix(), rng, specs)
        # shortcut: req_id_pattern comes from the working tree's spec-kit.json, not the head; upgrade if a PR can edit it to pass.
        pattern = spec_lint.load_config(specs)["req_id_pattern"]
    except SystemExit as err:
        return refuse(str(err.code))
    except (json.JSONDecodeError, OSError) as err:
        return refuse("cannot read " + str(specs / "spec-kit.json") + ": " + str(err))
    except ValueError as err:
        return refuse(str(err))
    base = change["base"]
    head = change["head"]  # resolved by tiers.end_commit: a tag or ambiguous name never stands in for the head
    try:
        rules = tiers.profile_at(root, base, rel) if base else None
    except ValueError as err:
        return refuse(str(err))
    try:
        rows = gates.gate_rows(rules, globs=True) if rules else None
    except ValueError as err:
        return refuse(rel + " at " + str(base)[:7] + ": " + str(err))
    if not rows or not head:
        return refuse("no Gates table in " + rel + " at the base, or no head commit")
    try:
        need = scoped_need(root, rows, base, head, rel) if scoped else None
    except ValueError as err:
        return refuse(str(err))
    staged = not rng and subprocess.run(["git", "-C", str(root), "diff", *tiers.SUBS, "--cached", "--quiet"]).returncode == 1
    g = check_gates(text, [r[0] for r in rows], head, bool(rng), staged, need)
    # gates.py runs the head's table in order, so any edit (a row added before a base row, a duplicate label, a changed
    # command) changes what ran. Equal rows or not ready.
    # shortcut: equal commands do not mean equal scripts: a PR that edits a script a gate calls still passes; setup
    # puts gate scripts in the last tier; upgrade by comparing the files a command names.
    try:
        hrules = tiers.profile_at(root, head if rng else "", rel)
        hrows = gates.gate_rows(hrules, globs=True) if hrules else None
    except ValueError:
        hrows = None
    if hrows != rows:
        g["problems"].append("Gates table changed in this change: goes to the human")
    g["ok"] = not g["problems"]
    review = check_review(text, base, change["reviewer"])
    verification = check_verification(text, root, head, bool(rng), pattern)
    problems = g["problems"] + review["problems"] + verification["problems"]
    warnings = g["warnings"] + review["warnings"] + hf
    if rng:  # a merge or rebase puts these messages on the merged chain, where tiers.py --evidence reads them
        # one record per commit, sha on its own line: gitz drops empty tokens, so a sha/body pair split could shift
        log = tiers.gitz(root, "log", "-z", "--format=%H%n%B", base + ".." + head)
        if log is None:
            warnings.append("cannot read the commit messages of " + base[:7] + ".." + head[:7])
        warnings += ["commit " + c[:7] + " carries Human-Findings: the human writes it at the merge"
                     for c in log or [] if human_findings(c)]
    verdict = "not ready" if problems else "ready"
    tier = {k: change[k] for k in ("tier", "reviewer", "human")}
    # none needs earned evidence, as in the label, and a reviewer of another family (REQ-V060-09, -13); exit code unchanged
    why = []
    if tier["human"] == "none":
        prof = specs / "steering" / "autonomy.md"
        why = [w for w in (tiers.earned(root, prof.relative_to(root).as_posix(), specs, prof, tier["tier"], base, head, not rng)
                           if change["why"] is None else None,
                           "same family" if review["same_family"] else None,
                           "reviewer: complexity " + (review["complexity"] or "missing") if review["complexity"] != "trivial" else None,
                           *(tiers.small(root, prof.relative_to(root).as_posix(), tier["tier"], base, head, not rng) if change["why"] is None else [])) if w]
    tier["human_why"] = "; ".join(why) or None
    tier["human"] = "spot" if tier["human_why"] else tier["human"]
    # the one merge-without-a-human test: a ready verdict and a reported human of none (a platform check runs it)
    # the staged index is not what merges: only a range names the commits the platform would merge
    no_merge = ([] if rng else ["needs --range base...head"]) + (["verdict not ready"] if problems else []) + (
        ["human " + tier["human"] + (": " + tier["human_why"] if tier["human_why"] else "")] if tier["human"] != "none" else [])
    no_merge = no_merge or warnings  # no human reads a warning on the none path: each one is a no
    if as_json:
        print(json.dumps({"verdict": verdict, "gates": g, "tier": tier, "review": review,
                          "verification": verification, "warnings": warnings, "auto_merge": not no_merge}))
    else:
        out = ["### Readiness", "- gates: %d/%d pass at %s" % (g["passed"], g["total"], head[:7]),
               "- tier: %s (reviewer: %s, human: %s)" % (tier["tier"], tier["reviewer"], tier["human"])]
        if tier["human_why"]:
            out.append("- human: none → spot (" + tier["human_why"] + ")")
        out.append("- verdict: " + verdict)
        out += ["- verification: %s %s: %s" % (ln["req"], ln["target"], ln["status"]) for ln in verification["lines"]]
        out += ["- not ready: " + p for p in problems] + ["- warning: " + w for w in warnings]
        if auto:
            out.append("auto-merge: " + ("no (" + "; ".join(no_merge) + ")" if no_merge else "yes"))
        for line in out:  # the one text sink: targets and row labels come from the untrusted PR body
            print(scan_text.UNSAFE.sub("?", line))
    return 1 if problems or auto and no_merge else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
