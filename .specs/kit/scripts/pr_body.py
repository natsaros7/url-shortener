#!/usr/bin/env python3
"""Check a PR body before the merge: the summary-first parts, no placeholder, evidence, and a clean Review gated at the
head; print a body skeleton; and fill its Gates and Review region. Python 3.8+, stdlib and the gh CLI.

Usage: python3 .specs/kit/scripts/pr_body.py check [FILE | - | --pr N --repo OWNER/NAME]
       python3 .specs/kit/scripts/pr_body.py skeleton
       python3 .specs/kit/scripts/pr_body.py fill --pr N --repo OWNER/NAME --gates FILE --review FILE
       check: FILE, else stdin; --pr reads the body and the head with one REST read (gh api repos/OWNER/NAME/pulls/N).

skeleton prints a base built from the labels check reads (PARTS), a before and after table, `### Evidence` and an empty
marker pair, every slot a `<...>` placeholder: unfilled, it fails the check.

fill reads the body and the head with that one REST read, then refuses (exit 1, nothing written) when the review file
(read as the check reads a body) has no single `- reviewed at:` line holding a 7 to 40 hex sha, no single `- gates at <sha>: rc <n>
(run by <who>)` line with the sha at the head, visible text above its `### Review` line, or a `### Gates` line or a second
Review heading; when the gate file has no `### Gates` block (the last one, through its `- verdict:` line) or its
`- commit:` is not a 7 to 40 hex prefix of the head (`+dirty` is not); when either file or the body ends inside an open
fence or HTML comment, or either file holds a fill marker line; or when the body's markers are not absent or one ordered
pair, or its base holds a `### Gates` line or a Review heading. Otherwise the region becomes: the opening marker, the gate
block, a blank line, the review file (a `### Review` heading added when it has none), the closing marker. It replaces the
old region in place, or is appended after a blank line; the base is kept as written, with line ends read as LF. The body
is written with REST (gh api -X PATCH ... --input -) and the body GitHub returns must be the one sent.
Exit 0 written, 1 refused, 2 bad input, a gh failure, a mismatch, or a reply that cannot be read (written, not verified).

Scopes. One `<!-- pr_body:fill -->` / `<!-- /pr_body:fill -->` pair, each a whole line outside fences, splits the body into
the base (the author's text) and the region (the Gates block and the review). With no marker the whole body is both. Any
other marker count, or a `### Gates` line or a Review heading in the base of a pair, is `part: fill markers unpaired` and
nothing else is read. HTML comments and fenced code count for nothing, as in ready.visible; an opener ready.walk calls
ambiguous (an unclosed `<!--` not at a line start, `<?`, `<!X`, CDATA, a fence in a run of tag lines) is one finding,
`html: line N: ...`, and nothing else is read.
The base:
  part         "In one line", "For you" or "For users", a before and after table, "See it in action", "Not in this PR".
               A label is bold or a heading at 0 to 3 spaces, optionally in a list item, any case; it needs text after it
               on its line or on a later line before the next label or heading. `...`, `…` and `n/a` are no text.
  placeholder  `(filling)`, TBD, TODO, "comes with task N", or a `<...>` whose text starts with a letter, holds a space
               and no `=`, does not end in `/` and whose first word is no HTML tag; inline code is not read.
  evidence     an Evidence heading or bold label with text, or an image or link in "See it in action". A line saying
               "Evidence block" or "Evidence section" with no Evidence heading fails on its line.
The Review scope, `### Review` to the closing marker or the end of the body: one `### Review` line; one `VERDICT: CLEAN`
line and no other verdict line (gates.py's `verdict: ready (N passed)`, `ready (N passed, S out of scope)` or `not ready (F failed, R not run)` is
none); no heading (ATX or setext), list item or bold lead starting with BLOCKER or BLOCKERS, behind any markup, a [tag] or a checkbox, unless it
says only none or 0 (a heading: its section, up to the next heading of the same or a higher level, is that one line), or
unless it is a list item or bold lead whose words after an optional id (holding a digit or #) and (...) start with
fixed, closed or resolved, and that names no other BLOCKER after that word (a closed blocker, trusted as VERDICT: CLEAN
is; a heading is never closed); no
table row whose first cell is blocker or blockers; no list item or table row naming a must-fix item; one `- gates at
<sha>: rc 0 (run by <who>)` line, nothing after it and no other gates line in any bullet form, whose sha and the Gates
block's `- commit:` are a prefix of each other. Given the head (--pr, or check(body, head)), the Gates commit and the
gates line's sha must each be a 7 to 40 hex prefix of it, and one `- reviewed at:` line must hold a 7 to 40 hex sha.
Whether the reviewed sha reaches the head (itself, or through clean merges of the base only) is provenance.py's to prove,
and merge_bar.py runs it before this check: run alone, check does not catch a stale review.
The body is untrusted: it is parsed, never run. One `pr_body: <rule>: <detail>` line per finding.
Exit 0 clean, 1 a finding, 2 bad input or a gh failure.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__ (guarded path)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gates  # noqa: E402
from _lib import REPO, Fail, pr_facts, run  # noqa: E402
import ready  # noqa: E402
import tiers  # noqa: E402

OPEN, CLOSE = "<!-- pr_body:fill -->", "<!-- /pr_body:fill -->"
MARKS = {OPEN: "\0open", CLOSE: "\0close"}
PROBE = "pr_body: end of the file"  # a last line lines() keeps only when no fence or comment is left open, nor ambiguous
LEAD = re.compile(r"\s*(?:(?:[-*+>]|\d+[.)])\s*)+")  # ready.check_review's list and quote lead
HEADING = re.compile(r" {0,3}(#{1,6})(?:\s|$)")
LABEL = re.compile(r" {0,3}(?:[-*+]\s+)?(?:\*\*|__|#{1,6}\s+)(in one line|for you|for users|see it in action|not in this pr)", re.I)
PARTS = (("In one line", "in one line"), ("For you", "for you", "for users"), ("See it in action", "see it in action"),
         ("Not in this PR", "not in this pr"))
EVIDENCE = re.compile(r" {0,3}(?:#{2,4}\s+|(?:[-*+]\s+)?\*\*)Evidence\b", re.I)
WORDS = re.compile(r"(?i:\(filling\)|comes with task \d+)|\bTBD\b|\bTODO\b")
TAGS = {"details", "summary", "img", "a", "br", "sub", "sup", "kbd"}
SEP = re.compile(r"\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?")
CODE = ready.CODE
NONE = re.compile(r"\W*(?:none|0)\W*", re.I)
VERDICT = re.compile(r"\W*VERDICT\W*:\W*(CLEAN|BLOCKED)\b", re.I)
ANY_VERDICT = re.compile(r"\W*VERDICT\b[\W_]*(?::|(?:CLEAN|BLOCKED)\b)", re.I)  # a colon (any value), or CLEAN or BLOCKED
# gates.py's verdict line as it prints it, quoted or wrapped anywhere (N, F and R stand for its counts in prose)
GATES_VERDICT = re.compile(r"\W*verdict: (?:ready \(\w+ passed(?:, \w+ out of scope)?\)|not ready \(\w+ failed, \w+ not run\))")
GATES_LINE = re.compile(r"- gates at ([0-9a-f]{7,40}): rc (\d+) \(run by [^)]+\)\s*")
REVIEW_HEADING = re.compile(r" {0,3}#{1,6}\s+[\W_]*Review[\W_]*(?:\(.*\))?\s*$", re.I)  # with markup or (round N)
SETEXT = re.compile(r" {0,3}(=+|-+)\s*")
# a closed blocker's words after BLOCKER(S): an optional id holding a digit or #, an optional (...), then fixed, closed or
# resolved as a whole word (design Q1 c); "not fixed", "unresolved" or "partially-fixed" stay open
CLOSED = re.compile(r"[\s*_]*(?:[\w#./-]*[\d#][\w#./-]*)?[\s*_]*(?:\([^()]*\))?[\s*_]*[:,.\-\u2013\u2014]?[\s*_]*"
                    r"(?<![\w-])(?:fixed|closed|resolved)(?![\w-])", re.I)


def lines(text):
    """ready.walk with the fill markers: a marker on its own line becomes "\\0open" or "\\0close" (a NUL in the body
    reads as U+FFFD, so the body cannot forge one)."""
    return ready.walk(text, MARKS)


def split(rows):
    """(base, region, None), or (None, None, why) when the markers are not absent or one ordered pair."""
    at = [i for i, (_, l) in enumerate(rows) if l in MARKS.values()]
    if not at:
        return rows, rows, None
    if [rows[i][1] for i in at] != ["\0open", "\0close"]:
        return None, None, "%d marker line(s), not one opening then one closing" % len(at)
    a, b = at
    base = rows[:a] + rows[b:]  # the closing marker stays as a stop: a label's text never runs across the cut
    return (None, None, stray(base)) if stray(base) else (base, rows[a + 1:b], None)


def stray(rows):
    """Why rows (a base) hold a `### Gates` line or a Review heading, or ""."""
    at = [n for n, l in rows if l.strip() == "### Gates" or REVIEW_HEADING.match(l)]
    return "a ### Gates or Review heading at line %d is outside the region" % at[0] if at else ""


def gates_lines(rows):
    """[(line number, line)] of the gates lines: a list or quote lead, then `gates at` and a sha."""
    return [(n, l) for n, l in rows if LEAD.match(l) and re.match(r"[\W_]*gates at\s+[0-9a-f]{7}", l[LEAD.match(l).end():], re.I)]


def has_text(s):
    return s.strip().strip("*_`: ").strip().lower() not in ("", "...", "…", "n/a")


def after(rows, i, rest):
    """The text lines of a label at rows[i]: the rest of its line, then lines up to the next label, heading or the cut."""
    out = [rest] if has_text(rest) else []
    for _, l in rows[i + 1:]:
        if HEADING.match(l) or LABEL.match(l) or l in MARKS.values():
            break
        if has_text(l):
            out.append(l)
    return out


def labelled(rows, keys):
    """[text lines] of every occurrence of a label in keys."""
    return [after(rows, i, l[m.end():]) for i, (_, l) in enumerate(rows) for m in [LABEL.match(l)] if m and m.group(1).lower() in keys]


def is_sep(line):
    return "|" in line and bool(SEP.fullmatch(line.strip()))


def table(base):
    """None for a before (or today) and after table with a body row; else "missing" or "is empty"."""
    found = False
    for k in range(len(base) - 1):
        cells = gates.split_row(base[k][1]) if "|" in base[k][1] else []
        b = [j for j, c in enumerate(cells) if re.search(r"\b(?:before|today)\b", c, re.I)]
        a = [j for j, c in enumerate(cells) if re.search(r"\bafter\b", c, re.I)]
        if any(x != y for x in b for y in a) and is_sep(base[k + 1][1]):
            found = True
            if k + 2 < len(base) and "|" in base[k + 2][1] and base[k + 2][1].strip("| \t"):
                return None
    return "is empty" if found else "missing"


def base_rules(base):
    out = []
    for name, *keys in PARTS:
        seen = labelled(base, keys)
        if not seen or not any(seen):
            out.append("part: %s %s" % (name, "is empty" if seen else "missing"))
    why = table(base)
    if why:
        out.append("part: before and after table " + why)
    for n, l in base:
        l = CODE.sub("", l)
        m = WORDS.search(l) or next((p for p in tiers.PLACEHOLDER.finditer(l) if template(p.group()[1:-1])), None)
        if m:
            out.append("placeholder: line %d: %s" % (n, m.group()))
    heads = [(n, after(base, i, l[m.end():])) for i, (n, l) in enumerate(base) for m in [EVIDENCE.match(l)] if m]
    link = any(re.search(r"!\[|\]\(|https://", x) for t in labelled(base, ("see it in action",)) for x in t)
    if not link and not any(t for _, t in heads):
        out.append("evidence: " + ("the Evidence heading at line %d is empty" % heads[0][0] if heads
                                   else "no Evidence section with text and no image or link in See it in action"))
    if not heads:
        out += ["evidence: line %d cites an Evidence block or section, but there is no Evidence heading" % n
                for n, l in base if re.search(r"\bEvidence (?:block|section)", CODE.sub("", l), re.I)]
    return out


def template(inner):
    """True for the inside of a <...> that is a template placeholder: a space, no `=`, and not an HTML tag."""
    words = inner.lstrip("/").split()
    # a space at either end is prose (x < 5 and y > 3); a trailing / closes a tag (<hr />)
    return " " in inner.strip() and "=" not in inner and inner.strip()[:1].isalpha() and not inner.endswith("/") and \
        (not words or words[0].lower() not in TAGS)


def table_rows(scope):
    """{line number: row} for every line of a table block after its separator row; list and quote leads dropped."""
    rows, on = {}, False
    for n, l in scope:
        m = LEAD.match(l)
        s = l[m.end():] if m else l
        if on and "|" in s:
            rows[n] = s
        else:
            on = is_sep(s)
    return rows


def level(rows, i):
    """The heading level of rows[i]: ATX, or setext (1 for =, 2 for -) when the next line underlines it; 0 for none."""
    h = HEADING.match(rows[i][1])
    u = i + 1 < len(rows) and rows[i][1].strip() and SETEXT.fullmatch(rows[i + 1][1])
    return len(h.group(1)) if h else (1 if u.group(1)[0] == "=" else 2) if u else 0


def blocker(scope, i):
    """True when scope[i] is a heading, list item or bold lead starting with BLOCKER(S), behind any markup, a [tag] or a
    checkbox, that says more than none or 0 and, unless a heading, is not closed (CLOSED, no BLOCKER after it). Only a heading at the line start
    owns a section; a quoted or listed one is read by its line alone."""
    l, lv = scope[i][1], level(scope, i)
    h = HEADING.match(l)
    lead = h or LEAD.match(l) or re.match(r"\s*(?:\*\*|__)", l) or (re.match(r"\s*", l) if lv else None)
    m = lead and re.match(r"(?:[\W_]|\[[ xX]\])*BLOCKERS?\b(.*)", l[lead.end():], re.I)
    if not m:
        return False
    said = [m.group(1)] if re.search(r"\w", m.group(1)) else []
    if not lv:
        c = CLOSED.match(m.group(1))  # closed, and naming no second blocker after the closing word
        return not (said and NONE.fullmatch(said[0]) or c and not re.search(r"BLOCKERS?\b", m.group(1)[c.end():], re.I))
    for j in range(i + (1 if h else 2), len(scope)):
        if 0 < level(scope, j) <= lv:
            break
        said += [scope[j][1]] if scope[j][1].strip() else []
    return not (len(said) == 1 and NONE.fullmatch(said[0].strip()))


def review_rules(region, head):
    at = [i for i, (_, l) in enumerate(region) if l.strip() == "### Review"]
    if len(at) != 1:
        return ["review: needs exactly one ### Review line, found %d" % len(at)]
    scope, out = region[at[0] + 1:], []
    verdicts = [l for _, l in scope if ANY_VERDICT.match(l) and not GATES_VERDICT.match(l)]
    if len(verdicts) != 1:
        out.append("review: needs exactly one VERDICT: CLEAN or BLOCKED line, found %d" % len(verdicts))
    else:
        v = VERDICT.match(verdicts[0])
        if not v or v.group(1).upper() != "CLEAN":
            out.append("review: VERDICT is %s, not CLEAN" % (v.group(1).upper() if v else "'%s'" % verdicts[0].strip()[:40]))
    rows = table_rows(scope)
    for i, (n, l) in enumerate(scope):
        why = ("is a blocker row" if n in rows and re.sub(r"[\W_]", "", gates.split_row(rows[n])[0]).lower() in ("blocker", "blockers")
               else "names a blocker" if blocker(scope, i)
               else "lists a must-fix item" if (n in rows or LEAD.match(l)) and re.search(r"must[- ]fix", l, re.I) else None)
        if why:
            out.append("review: line %d %s: %s" % (n, why, l.strip()[:80]))
    commits = [x[len("- commit: "):].strip() for b in ready.block("\n".join(l for _, l in region), "Gates") for x in b
               if x.startswith("- commit: ")]
    loose = gates_lines(scope)
    sha = None
    if len(loose) != 1:
        out.append("review: needs exactly one `- gates at <sha>: rc <n> (run by <who>)` line, found %d" % len(loose))
    elif not GATES_LINE.fullmatch(loose[0][1]):
        out.append("review: line %d is not `- gates at <sha>: rc <n> (run by <who>)`: %s" % (loose[0][0], loose[0][1][:80]))
    else:
        sha, rc = GATES_LINE.fullmatch(loose[0][1]).groups()
        if rc != "0":
            out.append("review: gates line rc %s, not 0" % rc)
        if len(commits) != 1:
            out.append("review: needs one ### Gates `- commit:` to tie the gates line to, found %d" % len(commits))
        elif not (commits[0].startswith(sha) or sha.startswith(commits[0])):
            out.append("review: gates line sha %s does not agree with the Gates commit %s" % (sha, commits[0]))
    if head:
        rev = [m.group(1) for _, l in scope for m in [re.match(r"- reviewed at: *(\S*)", l)] if m]
        if len(rev) != 1 or not re.fullmatch(r"[0-9a-f]{7,40}", rev[0]):  # its relation to the head is provenance's
            out.append("review: needs one - reviewed at: line holding a 7 to 40 hex sha, found %s" % (", ".join(rev) or "none"))
        for what, v in (("Gates commit", commits), ("gates line sha", [sha] if sha else [])):
            if len(v) == 1 and not (re.fullmatch(r"[0-9a-f]{7,40}", v[0]) and head.startswith(v[0])):
                out.append("review: %s %s is not a prefix of the head %s" % (what, v[0], head[:12]))
            elif len(v) != 1 and what != "gates line sha":  # a missing gates line is reported above
                out.append("review: needs one %s line to match the head, found %d" % (what, len(v)))
    return out


def check(body, head=None):
    """["<rule>: <detail>"] for a PR body; head (a full sha) also binds the Gates, gates line and reviewed-at shas to it."""
    rows = lines(body)
    if rows and rows[-1][1] == ready.AMBIGUOUS:  # nothing past it is read, so nothing past it can pass
        return ["html: line %d: a comment opener GitHub may hide; close it on its line or quote it in a code span" % rows[-1][0]]
    base, region, why = split(rows)
    if why:
        return ["part: fill markers unpaired (%s)" % why]
    return base_rules(base) + review_rules(region, head)


def skeleton():
    """A base for a PR body: the labels from PARTS, so they read as check reads them; each slot a placeholder check flags."""
    say = {"In one line": "the change a user will see, in one plain sentence", "For you": "what the maintainer can now do, or must decide",
           "See it in action": "the command and its real output, or a screenshot link", "Not in this PR": "what a reader might expect that is left out"}
    part = ["%s**%s:** <%s>" % ("- " if name == "For you" else "", name, say[name]) for name, *_ in PARTS]
    rows = ["| Area | Before | After |", "|---|---|---|", "| <the area> | <how it works today> | <how it works after this PR> |"]
    return "\n\n".join(part[:2] + ["\n".join(rows)] + part[2:] + ["### Evidence\n<the transcripts, screenshots and repro commands>",
                                                                  OPEN + "\n" + CLOSE]) + "\n"


def at_head(sha, head):
    return bool(re.fullmatch(r"[0-9a-f]{7,40}", sha or "")) and head.startswith(sha)


def fill_body(body, head, gate_text, review_text):
    """(the body with its region rebuilt from the two files, []), or (None, [why]) to refuse before any write."""
    why = []
    for name, text in (("gate file", gate_text), ("review file", review_text)):
        if any(l in MARKS.values() for _, l in lines(text)):
            why.append("the %s holds a fill marker line" % name)
        if not any(l == PROBE for _, l in lines(text + "\n" + PROBE)):
            why.append("the %s ends inside an open fence or HTML comment, or holds a comment opener GitHub may hide" % name)
    g = gate_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    start = max((i for i, l in enumerate(g) if l.strip() == "### Gates"), default=None)
    end = next((j for j in range(start + 1, len(g)) if g[j].startswith("- verdict:")), None) if start is not None else None
    block = g[start:end + 1] if end is not None else []
    commits = [l[len("- commit: "):].strip() for l in block if l.startswith("- commit: ")]
    if not block:
        why.append("the gate file has no ### Gates block through a - verdict: line")
    elif len(commits) != 1 or not at_head(commits[0], head):
        why.append("the gate block's - commit: %s is not the head %s" % (", ".join(commits) or "(none)", head[:12]))
    rl = lines(review_text)  # read as the check reads the body it lands in
    at = [i for i, (_, l) in enumerate(rl) if l.strip() == "### Review"]
    has = bool(at)
    if at and any(l.strip() for _, l in rl[:at[0]]):  # the check's Review scope starts at ### Review: nothing above it is read
        why.append("the review file has text before its ### Review line")
    if len([l for _, l in rl if l.strip() == "### Gates" or REVIEW_HEADING.match(l)]) + (0 if has else 1) > 1:
        why.append("the review file holds a ### Gates or a second Review heading")
    rev = [m.group(1) for _, l in rl for m in [re.match(r"- reviewed at: *(\S*)", l)] if m]
    if len(rev) != 1 or not re.fullmatch(r"[0-9a-f]{7,40}", rev[0]):  # provenance proves it reaches the head
        why.append("the review needs exactly one - reviewed at: line holding a 7 to 40 hex sha, found %s" % (", ".join(rev) or "none"))
    gl = gates_lines(rl)
    m = len(gl) == 1 and GATES_LINE.fullmatch(gl[0][1])
    if not m or not at_head(m.group(1), head):
        why.append("the review needs exactly one `- gates at <sha>: rc <n> (run by <who>)` line at the head %s, found %d"
                   % (head[:12], len(gl)))
    if not any(l == PROBE for _, l in lines(body + "\n" + PROBE)):  # it would hide the region and stack one per refill
        why.append("the body ends inside an open fence or HTML comment")
    rows = lines(body)
    err = split(rows)[2] if any(l in MARKS.values() for _, l in rows) else stray(rows)
    if err:
        why.append("the body: " + err)
    if why:
        return None, why
    raw = body.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    region = [OPEN] + block + [""] + ([] if has else ["### Review"]) + review_text.replace("\r\n", "\n").rstrip("\n").split("\n") + [CLOSE]
    at = [n for n, l in rows if l in MARKS.values()]
    new = raw[:at[0] - 1] + region + raw[at[1]:] if at else "\n".join(raw).rstrip("\n").split("\n") + [""] + region + [""]
    return "\n".join(new), []


class Unverified(Exception):
    """The PATCH succeeded but its reply cannot be read: the body is written, not verified."""


def write(repo, pr, body):
    """PATCH the body over REST (JSON on stdin: no argv size limit); the body GitHub stored."""
    r = run(["gh", "api", "-X", "PATCH", "repos/%s/pulls/%d" % (repo, pr), "--input", "-"], stdin=json.dumps({"body": body}))[1]
    try:
        return json.loads(r)["body"]
    except (ValueError, KeyError, TypeError) as e:
        raise Unverified("written, reply unreadable (%s)" % e)


def fill(a):
    """The fill command: exit 0 written, 1 refused, 2 bad input or a gh failure."""
    try:
        gate_text, review_text = [Path(f).read_bytes().decode("utf-8") for f in (a.gates, a.review)]
        body, head = read(a)
        new, why = fill_body(body, head, gate_text, review_text)
        if why:
            print("\n".join("pr_body: fill refused: " + w for w in why))
            return 1
        stored = write(a.repo, a.pr, new)
    except Unverified as e:
        print("pr_body: fill: %s; read the PR before a refill" % e, file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError, AttributeError, Fail) as e:
        print("pr_body: fill failed: %s" % e, file=sys.stderr)
        return 2
    if stored != new:
        print("pr_body: fill: GitHub returned a body other than the one sent; read the PR before a refill", file=sys.stderr)
        return 2
    print("pr_body: filled #%d at %s" % (a.pr, head[:12]))
    return 0


def read(a):
    """(body, head or None) from --pr, FILE or stdin; ValueError, OSError or Fail on bad input."""
    if a.pr is None:
        return (sys.stdin.buffer.read() if a.file in (None, "-") else Path(a.file).read_bytes()).decode("utf-8"), None
    f = pr_facts(a.repo, a.pr)
    return f["body"], f["sha"]


def main(argv=None):
    p = argparse.ArgumentParser(prog="pr_body.py", description="Check a PR body's parts, evidence and Review block.")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="check a body from FILE, stdin (-) or a PR")
    c.add_argument("file", nargs="?")
    c.add_argument("--pr", type=int)
    c.add_argument("--repo")
    sub.add_parser("skeleton", help="print a body skeleton with the labels check reads, every slot a placeholder")
    f = sub.add_parser("fill", help="rebuild a PR body's Gates and Review region from a gate file and a review file")
    for name in ("--repo", "--gates", "--review"):
        f.add_argument(name, required=True)
    f.add_argument("--pr", type=int, required=True)
    a = p.parse_args(argv)
    if a.cmd == "skeleton":
        sys.stdout.write(skeleton())
        return 0
    if a.cmd == "fill":
        if a.pr <= 0 or not REPO.fullmatch(a.repo):
            f.error("--pr wants a positive number, --repo OWNER/NAME")
        return fill(a)
    if a.pr is not None and (a.file or a.pr <= 0 or not REPO.fullmatch(a.repo or "")) or a.pr is None and a.repo:
        c.error("give FILE, -, or --pr N (positive) with --repo OWNER/NAME")
    try:
        body, head = read(a)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, Fail) as e:  # UnicodeDecodeError is a ValueError
        print("pr_body: cannot read the body: %s" % e, file=sys.stderr)
        return 2
    found = check(body, head)
    print("\n".join("pr_body: " + f for f in found) or "pr_body: clean")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
