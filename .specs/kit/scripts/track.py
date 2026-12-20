#!/usr/bin/env python3
"""Move an issue's status label and its GitHub Project board column in one call, file an issue onto the board, or audit the
two. Python 3.8+, stdlib and the gh CLI. Every gh call is `gh api`: REST where REST can do it, a few batched GraphQL calls
for the board (the GraphQL budget is shared with every agent).

Usage: python3 .specs/kit/scripts/track.py [BOARD] [--repo OWNER/NAME] [--dry-run] ISSUE STATUS
       python3 .specs/kit/scripts/track.py [BOARD] [--repo OWNER/NAME] --audit
       python3 .specs/kit/scripts/track.py [--repo OWNER/NAME] --stale DURATION
       python3 .specs/kit/scripts/track.py [--repo OWNER/NAME] --status [--since ISO]
       python3 .specs/kit/scripts/track.py file [BOARD] [--repo OWNER/NAME] [--dry-run]
              (--title T --body-file F [--label L ...] | --batch FILE.json) [STATUS]
       BOARD = --owner LOGIN --project N, else the "queue" key of --config FILE (default ~/.specter-run/config.json):
       {"queue": {"owner": "<login>", "project": <number>}}
       STATUS = backlog, progress, review, waiting, blocked or done; --repo defaults to gh's current repo

A move takes an issue or a pull request number (both are boarded and labelled alike) and sets the board's Status column to
the one option whose name contains STATUS (case-insensitive), adding the item to the board first when it is missing, and sets
the label in LABELS (done and backlog have none), removing the other LABELS (a project's own `status: ` labels stay). The
four LABELS must exist in the repo: a move checks the repo's labels before any write, and when one is missing it changes
nothing and prints the `gh label create` lines to run. A move costs one GraphQL read and one or two mutations.

`file` creates the issue (REST), boards it, sets its column and its status label, and prints `#N: filed, column C, label
L`; STATUS defaults to backlog. --batch takes a JSON list of {"title", "body", "labels", "status"} and files them all in
one run with three GraphQL calls plus two per 50 issues. If boarding fails after issues were created, the message names
them: run `track.py N STATUS` for each.

--audit is read-only. It prints one line per mismatch among the repo's issues: open and not on the board; a column that
disagrees with the status label (no label means Backlog); closed but not in Done, or still carrying a LABELS label;
Blocked while every blocker is closed. Blockers are GitHub's own blocked-by links when the issue has any; else the #n on
a line that says "blocked by" (not "not blocked by"), in the body or a comment (best effort, the first 100 comments):
another repo's owner/name#n is skipped, and a number that is not an issue here counts as closed, marked "(unknown)". Other
repos' items are ignored, and so is a closed issue that is not on the board. It reads the board and issues in 100-issue
GraphQL pages and the blocked candidates 25 per call, then compares in memory.

--stale DURATION (`45m`, `2h`, `1d`) and --status are read-only, REST only, no board (an App token works). --stale lists the
open `status: in progress` issues whose own update and every open PR naming them (`#N` in title or body) are older than
DURATION, and every open PR that is not a draft, not labelled `specter:escalated` and older than DURATION: number, title,
quiet time, next action (re-brief: no PR; ping; merge at the bar: the PR's mergeable_state is clean). --status prints
`Merged since`, `In flight` (in-progress issues and open PRs, `(stale)` past 45m), `Waiting on you` (open items labelled
`specter:escalated` or `status: waiting on maintainer`, with the `- next:` line of the newest bot comment that has one) and
`Milestones`; --since is an ISO date or time, default 24 h ago. Exit 2 on a gh failure.

A run first reads `gh api rate_limit`; with fewer than 100 GraphQL points left it exits 2 and says so (a failed read of
the limit does not stop the run). --dry-run runs the reads and prints the writes as `gh api` commands.
Exit 0: moved or filed, or no mismatch. Exit 1: mismatches. Exit 2: bad argument or config, or a gh failure, message on stderr.
"""
import argparse
import json
import os
import re
import shlex
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__ (guarded path)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _lib import REPO, Fail, run  # noqa: E402

STATUSES = ("backlog", "progress", "review", "waiting", "blocked", "done")
LABELS = {"progress": "status: in progress", "review": "status: in review", "waiting": "status: waiting on maintainer",
          "blocked": "status: blocked"}
OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")  # a GitHub login: also never an option to gh
BLOCKED = re.compile(r"^(?!.*\bnot blocked by\b).*\bblocked by\b.*$", re.I | re.M)
REF = re.compile(r"(?<![\w/.-])#(\d+)")  # owner/name#5 is another repo's issue
GQL_MIN = 100  # GraphQL points a run needs left; an audit of 262 issues costs about 10
PAGE, BLOCKER_CHUNK, BOARD_CHUNK = 100, 25, 50  # issues per page, blocked issues per read, board writes per mutation
PROJECT = 'projectV2(number:$n){id field(name:"Status"){... on ProjectV2SingleSelectField{id options{id name}}}}'
OWNER_Q = "repositoryOwner(login:$o){... on User{%s} ... on Organization{%s}}" % (PROJECT, PROJECT)
# shortcut: 50 labels and 20 project items per issue are read, any past them are missed; page them if an issue ever carries more
ITEM = ('id number url labels(first:50){nodes{name}} projectItems(first:20){nodes{id project{id} '
        'fieldValueByName(name:"Status"){... on ProjectV2ItemFieldSingleSelectValue{name}}}}')
ISSUE = ITEM + " state"  # a pull request's state is another enum, so a read that takes both types leaves it out


def gh(*args, dry=False):
    """Run `gh api ...`; its JSON output parsed (None when empty). dry: print the command instead (writes only)."""
    cmd = ["gh", *map(str, args)]
    if dry:
        print(shlex.join(cmd))
        return None
    out = run(cmd)[1]
    try:
        return json.loads(out) if out else None
    except ValueError:
        raise Fail("%s printed no JSON" % shlex.join(cmd[:4]))


def gql(query, dry=False, **v):
    """The `data` of one GraphQL call (None when dry); str variables go as strings, ints as ints."""
    vars_ = [x for k, val in v.items() for x in ("-F" if isinstance(val, int) else "-f", "%s=%s" % (k, val))]
    d = gh("api", "graphql", "-f", "query=" + query, *vars_, dry=dry)
    return None if dry else d["data"]


def preflight():
    try:
        left = gh("api", "rate_limit")["resources"]["graphql"]["remaining"]
    except (Fail, KeyError, TypeError):
        return  # shortcut: a failed read of the limit does not stop the run, the GraphQL call fails loudly itself
    if left < GQL_MIN:
        raise Fail("only %d GraphQL points left (want %d): wait for the reset (gh api rate_limit)" % (left, GQL_MIN))


def target(a):
    """(owner, project) from the flags, else from the config's queue key."""
    owner, project = a.owner, a.project
    if owner is None or project is None:
        try:
            with open(os.path.expanduser(a.config)) as f:
                q = json.load(f).get("queue")
        except (OSError, ValueError, AttributeError):
            q = None
        q = q if isinstance(q, dict) else {}
        owner = q.get("owner") if owner is None else owner
        project = q.get("project") if project is None else project
    if not (isinstance(owner, str) and OWNER.fullmatch(owner) and type(project) is int and project > 0):
        raise Fail('no board: pass --owner and --project, or add "queue": {"owner": "<login>", "project": <number>} to ' + a.config)
    return owner, project


def slug(a):
    return a.repo or gh("api", "repos/{owner}/{repo}")["full_name"]  # REST; gh fills the placeholders from the clone


def board_of(d, project):
    """(project id, Status field id, {option name: id}) from an OWNER_Q answer."""
    pj = (d.get("repositoryOwner") or {}).get("projectV2")
    if not pj:
        raise Fail("project %d not found for that owner" % project)
    status = pj.get("field") or {}
    if not status.get("options"):
        raise Fail("project %d has no Status field with options" % project)
    return pj["id"], status["id"], {o["name"]: o["id"] for o in status["options"]}


def item_of(node, pid):
    """(item id, column) of an issue node on project pid, else None; other projects' items are ignored."""
    for it in node["projectItems"]["nodes"]:
        if it["project"]["id"] == pid:
            return it["id"], (it.get("fieldValueByName") or {}).get("name") or "No status"
    return None


def column(options, status):
    hits = [n for n in options if status in n.lower()]
    if len(hits) != 1:
        raise Fail("want one Status option containing %r, found %d: %s" % (status, len(hits), ", ".join(options)))
    return hits[0]


def check_labels(repo):
    """Once per run: the repo has the LABELS, else nothing is written and the create lines are printed."""
    names, page = set(), 1
    while True:
        got = gh("api", "repos/%s/labels?per_page=100&page=%d" % (repo, page)) or []
        names |= {l["name"] for l in got}
        if len(got) < 100:
            break
        page += 1
    missing = [l for l in LABELS.values() if l not in names]
    if missing:  # the column write would land and the label write fail: check first, change nothing
        creates = (shlex.join(["gh", "label", "create", l, "-R", repo]) for l in missing)
        raise Fail("the repo lacks status labels; nothing changed. Create them:\n" + "\n".join(creates))


def edit_labels(repo, n, add, remove, dry):
    base = "repos/%s/issues/%d/labels" % (repo, n)
    if add:
        gh("api", "-X", "POST", base, *[x for l in add for x in ("-f", "labels[]=" + l)], dry=dry)
    for l in remove:
        gh("api", "-X", "DELETE", base + "/" + quote(l, safe=""), dry=dry)


def chunks(xs, n):
    return [xs[i:i + n] for i in range(0, len(xs), n)]


def add_items(pid, nodes, dry):
    """Item ids for issue node ids, added to the board in aliased mutations of BOARD_CHUNK."""
    ids = []
    for part in chunks(nodes, BOARD_CHUNK):
        m = " ".join("a%d: addProjectV2ItemById(input:{projectId:%s,contentId:%s}){item{id}}" % (i, json.dumps(pid), json.dumps(c)) for i, c in enumerate(part))
        d = gql("mutation{%s}" % m, dry=dry)
        ids += [d["a%d" % i]["item"]["id"] for i in range(len(part))] if d else ["<new item id>"] * len(part)
    return ids


def set_columns(pid, fid, pairs, dry):
    """Set the Status column of [(item id, option id)] in aliased mutations of BOARD_CHUNK."""
    for part in chunks(pairs, BOARD_CHUNK):
        gql("mutation{%s}" % " ".join(
            "s%d: updateProjectV2ItemFieldValue(input:{projectId:%s,itemId:%s,fieldId:%s,value:{singleSelectOptionId:%s}}){projectV2Item{id}}"
            % ((i, json.dumps(pid)) + tuple(map(json.dumps, (item, fid, opt)))) for i, (item, opt) in enumerate(part)), dry=dry)


def move(a, owner, project, repo):
    check_labels(repo)
    preflight()
    ro, rn = repo.split("/")
    d = gql("query($o:String!,$n:Int!,$ro:String!,$rn:String!,$num:Int!){%s repository(owner:$ro,name:$rn)"
            "{issueOrPullRequest(number:$num){... on Issue{%s} ... on PullRequest{%s}}}}" % (OWNER_Q, ITEM, ITEM),
            o=owner, n=project, ro=ro, rn=rn, num=a.issue)
    pid, fid, options = board_of(d, project)
    issue = d["repository"]["issueOrPullRequest"]  # a pull request is boarded and labelled like an issue
    if issue is None:
        raise Fail("#%d is not an issue or pull request of %s" % (a.issue, repo))
    col = column(options, a.status)
    item = item_of(issue, pid)
    item = item[0] if item else add_items(pid, [issue["id"]], a.dry_run)[0]
    set_columns(pid, fid, [(item, options[col])], a.dry_run)
    have = [l["name"] for l in issue["labels"]["nodes"]]
    want = LABELS.get(a.status)
    edit_labels(repo, a.issue, [want] if want and want not in have else [], [l for l in have if l in LABELS.values() and l != want], a.dry_run)
    print("#%d: column %s, label %s%s" % (a.issue, col, want or "none", " (dry run)" if a.dry_run else ""))
    return 0


def blocker_data(repo, nums):
    """{n: issue node with body, comments and blockedBy} for the blocked candidates, BLOCKER_CHUNK per call."""
    ro, rn = repo.split("/")
    out = {}
    for part in chunks(nums, BLOCKER_CHUNK):
        body = " ".join("i%d: issue(number:%d){number body comments(first:100){nodes{body}} blockedBy(first:100){nodes{number state}}}" % (n, n)
                        for n in part)
        d = gql("query($ro:String!,$rn:String!){repository(owner:$ro,name:$rn){%s}}" % body, ro=ro, rn=rn)["repository"]
        out.update({int(k[1:]): v for k, v in d.items()})
    return out


def blockers(v, state):
    """{"#n": open?} for an issue node: GitHub's blocked-by links, else the text scan (an unknown number counts as closed)."""
    nodes = (v.get("blockedBy") or {}).get("nodes") or []
    if nodes:
        return {"#%d" % b["number"]: b["state"] == "OPEN" for b in nodes}
    # shortcut: the first 100 comments are scanned, a "blocked by" line after them is missed; page the comments then
    texts = [v.get("body") or ""] + [c.get("body") or "" for c in (v.get("comments") or {}).get("nodes") or []]
    refs = {int(m) for t in texts for line in BLOCKED.findall(t) for m in REF.findall(line)}
    return {"#%d" % x + ("" if x in state else " (unknown)"): state.get(x) == "OPEN" for x in sorted(refs)}


def audit(owner, project, repo):
    preflight()
    ro, rn = repo.split("/")
    pid, _, options = board_of(gql("query($o:String!,$n:Int!){%s}" % OWNER_Q, o=owner, n=project), project)
    nodes, after = [], None
    while True:
        r = gql("query($ro:String!,$rn:String!,$c:String){repository(owner:$ro,name:$rn)"
                "{issues(first:%d,after:$c){pageInfo{hasNextPage endCursor} nodes{%s}}}}" % (PAGE, ISSUE),
                ro=ro, rn=rn, **({"c": after} if after else {}))["repository"]["issues"]
        nodes += r["nodes"]
        if not r["pageInfo"]["hasNextPage"]:
            break
        after = r["pageInfo"]["endCursor"]
    issues = [(n["number"], n["state"], [l["name"] for l in n["labels"]["nodes"]], (item_of(n, pid) or (None, None))[1]) for n in nodes]
    state = {n: s for n, s, _, _ in issues}
    by_label = {LABELS[s]: column(options, s) for s in LABELS}
    backlog, blocked, done = column(options, "backlog"), column(options, "blocked"), column(options, "done")
    cands = [n for n, s, ls, col in issues if s == "OPEN" and col is not None and (col == blocked or LABELS["blocked"] in ls)]
    data = blocker_data(repo, cands) if cands else {}
    bad = []
    for n, st, ls, col in sorted(issues):
        labels = [l for l in ls if l in by_label]
        if st != "OPEN":
            if col is not None and col != done:
                bad.append("#%d closed, but in column %s" % (n, col))
            if labels:
                bad.append("#%d closed, but labelled %s" % (n, ", ".join(labels)))
            continue
        if col is None:
            bad.append("#%d open, but not on the board" % n)
            continue
        if len(labels) > 1:
            bad.append("#%d status labels %s: want one of %s" % (n, ", ".join(labels), ", ".join(by_label)))
        elif col != (by_label[labels[0]] if labels else backlog):
            bad.append("#%d in column %s, but %s" % (n, col, "labelled " + labels[0] if labels else "has no status label"))
        if n in data:
            b = blockers(data[n], state)
            if b and not any(b.values()):
                bad.append("#%d blocked, but every blocker is closed: %s" % (n, ", ".join(b)))
    print("\n".join(bad + ["track: %d mismatch(es) among %d issues" % (len(bad), len(issues))]))
    return 1 if bad else 0


def specs_of(a):
    """[{title, body, labels, status}] from --title/--body-file or --batch; Fail on anything malformed."""
    if a.batch:
        if a.title or a.body_file or a.label:
            raise Fail("--batch replaces --title, --body-file and --label")
        try:
            with open(a.batch) as f:
                raw = json.load(f)
        except (OSError, ValueError) as e:
            raise Fail("--batch: %s" % e)
    elif a.title is not None and a.body_file:
        try:
            with open(a.body_file) as f:
                raw = [{"title": a.title, "body": f.read(), "labels": a.label}]
        except OSError as e:
            raise Fail("--body-file: %s" % e)
    else:
        raise Fail("file wants --title and --body-file, or --batch")
    out = []
    for r in raw if isinstance(raw, list) else [None]:
        if not (isinstance(r, dict) and isinstance(r.get("title"), str) and r["title"].strip() and isinstance(r.get("body", ""), str)
                and isinstance(r.get("labels") or [], list) and all(isinstance(l, str) for l in r.get("labels") or [])
                and r.get("status", a.status) in STATUSES):
            raise Fail("each issue wants a title, a string body, a list of labels and a status of %s: %r" % (", ".join(STATUSES), r))
        out.append({"title": r["title"], "body": r.get("body", ""), "labels": r.get("labels") or [], "status": r.get("status", a.status)})
    if not out:
        raise Fail("nothing to file")
    return out


def file_issues(specs, owner, project, repo, dry):
    check_labels(repo)
    preflight()
    pid, fid, options = board_of(gql("query($o:String!,$n:Int!){%s}" % OWNER_Q, o=owner, n=project), project)
    cols = [column(options, s["status"]) for s in specs]  # a bad status fails before the first issue exists
    made = []
    try:
        for s in specs:
            want = LABELS.get(s["status"])
            r = gh("api", "-X", "POST", "repos/%s/issues" % repo, "-f", "title=" + s["title"], "-f", "body=" + s["body"],
                   *[x for l in s["labels"] + ([want] if want else []) for x in ("-f", "labels[]=" + l)], dry=dry)
            if not dry:
                made.append((r["number"], r["node_id"], want))
        if dry:
            return 0
        items = add_items(pid, [m[1] for m in made], False)
        set_columns(pid, fid, [(it, options[c]) for it, c in zip(items, cols)], False)
    except Fail as e:
        if made:
            raise Fail("%s\nfiled but not on the board with its column: %s; run track.py N STATUS for each" % (e, ", ".join("#%d" % m[0] for m in made)))
        raise
    for (n, _, want), c in zip(made, cols):
        print("#%d: filed, column %s, label %s" % (n, c, want or "none"))
    return 0


def rest(path, pages=3):
    """Every item of a REST list, 100 a page; shortcut: pages past the third are missed, raise it when a repo has 300 open items."""
    out = []
    for n in range(1, pages + 1):
        page = gh("api", "%s%sper_page=100&page=%d" % (path, "&" if "?" in path else "?", n)) or []
        out += page
        if len(page) < 100:
            break
    return out


def when(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def span(t, now):
    m = max(int((now - t).total_seconds()) // 60, 0)
    return "%dd" % (m // 1440) if m >= 1440 else "%dh%02dm" % (m // 60, m % 60) if m >= 60 else "%dm" % m


def flight(repo, now, limit):
    """Open in-progress issues and open PRs as dicts: n, title, last (activity), stale, pr, next (stale ones only)."""
    prs = rest("repos/%s/pulls?state=open" % repo)
    cut = now - limit
    items = []
    for i in rest("repos/%s/issues?state=open&labels=%s" % (repo, quote(LABELS["progress"]))):
        if "pull_request" in i:
            continue
        ref = re.compile(r"(?<![\w/])#%d(?!\d)" % i["number"])
        mine = [p for p in prs if ref.search("%s %s" % (p["title"], p.get("body") or ""))]
        last = max([when(i["updated_at"])] + [when(p["updated_at"]) for p in mine])
        items.append({"n": i["number"], "title": i["title"], "last": last, "stale": last < cut, "pr": False,
                      "next": "ping" if mine else "re-brief"})
    for p in prs:
        names = [l["name"] for l in p.get("labels", [])]
        last = when(p["updated_at"])
        items.append({"n": p["number"], "title": p["title"], "last": last, "pr": True,
                      "stale": last < cut and not p.get("draft") and "specter:escalated" not in names})
    for x in items:
        if x["stale"] and x["pr"]:
            x["next"] = "merge at the bar" if gh("api", "repos/%s/pulls/%d" % (repo, x["n"])).get("mergeable_state") == "clean" else "ping"
    return items


def stale(repo, limit, now):
    for x in sorted((x for x in flight(repo, now, limit) if x["stale"]), key=lambda x: x["last"]):
        print("#%d %s: quiet %s, next: %s" % (x["n"], x["title"], span(x["last"], now), x["next"]))
    return 0


def status(repo, since, now):
    print("Merged since %s" % since.strftime("%Y-%m-%dT%H:%M:%SZ"))
    merged = [p for p in gh("api", "repos/%s/pulls?state=closed&sort=updated&direction=desc&per_page=100" % repo) or []
              if p.get("merged_at") and when(p["merged_at"]) >= since]  # shortcut: the newest 100 closed PRs only
    print("\n".join("  #%d %s (merged %s ago)" % (p["number"], p["title"], span(when(p["merged_at"]), now)) for p in merged) or "  none")
    print("In flight")
    fl = flight(repo, now, timedelta(minutes=45))
    print("\n".join("  #%d %s, last activity %s ago%s" % (x["n"], x["title"], span(x["last"], now), " (stale)" if x["stale"] else "")
                    for x in fl) or "  none")
    print("Waiting on you")
    seen = {}
    for lbl in ("specter:escalated", "status: waiting on maintainer"):
        for i in rest("repos/%s/issues?state=open&labels=%s" % (repo, quote(lbl))):
            seen.setdefault(i["number"], i)
    for n, i in sorted(seen.items()):
        nxt = ""
        for c in reversed(rest("repos/%s/issues/%d/comments" % (repo, n))):
            m = re.search(r"^\s*- next:.*$", c["body"] or "", re.M) if (c.get("user") or {}).get("type") == "Bot" else None
            if m:
                nxt = " " + m.group(0).strip()
                break
        print("  #%d %s%s" % (n, i["title"], (" -" + nxt) if nxt else ""))
    if not seen:
        print("  none")
    print("Milestones")
    ms = gh("api", "repos/%s/milestones?state=open&per_page=100" % repo) or []
    print("\n".join("  %s: %d open, %d closed" % (m["title"], m["open_issues"], m["closed_issues"]) for m in ms) or "  none")
    return 0


def window(a):
    """(now, quiet duration or None, since or None) from --stale and --since."""
    now = datetime.now(timezone.utc)
    lim = None
    if a.stale is not None:
        m = re.fullmatch(r"(\d+)([mhd])", a.stale)
        if not m or not int(m.group(1)):
            raise Fail("--stale wants a duration like 45m, 2h or 1d")
        lim = timedelta(**{{"m": "minutes", "h": "hours", "d": "days"}[m.group(2)]: int(m.group(1))})
    try:
        since = when(a.since) if a.since else now - timedelta(hours=24)
    except ValueError:
        raise Fail("--since wants an ISO date or time")
    return now, lim, since


def flags(p):
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--owner")
    p.add_argument("--project", type=int)
    p.add_argument("--config", default="~/.specter-run/config.json")
    p.add_argument("--repo")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    filing = bool(argv) and argv[0] == "file"
    p = argparse.ArgumentParser(prog="track.py file" if filing else "track.py",
                                description="Set an issue's status label and board column, file an issue onto the board, or audit them.")
    flags(p)
    if filing:
        argv = argv[1:]
        p.add_argument("status", nargs="?", choices=STATUSES, default="backlog")
        p.add_argument("--title")
        p.add_argument("--body-file")
        p.add_argument("--label", action="append", default=[])
        p.add_argument("--batch")
    else:
        p.add_argument("issue", nargs="?", type=int)
        p.add_argument("status", nargs="?", choices=STATUSES)
        p.add_argument("--audit", action="store_true")
        p.add_argument("--stale", metavar="DURATION")
        p.add_argument("--status", dest="digest", action="store_true")
        p.add_argument("--since")
    a = p.parse_args(argv)
    if not filing and (sum(map(bool, [a.audit, a.issue is not None, a.stale is not None, a.digest])) != 1
                       or (a.issue is not None and (a.status is None or a.issue <= 0))):
        p.error("give ISSUE STATUS, or one of --audit, --stale DURATION, --status")
    if a.repo is not None and not REPO.fullmatch(a.repo):
        p.error("--repo wants OWNER/NAME")
    try:
        if not filing and (a.stale is not None or a.digest):
            now, lim, since = window(a)
            return stale(slug(a), lim, now) if a.stale is not None else status(slug(a), since, now)
        owner, project = target(a)
        if filing:
            specs = specs_of(a)
            return file_issues(specs, owner, project, slug(a), a.dry_run)
        repo = slug(a)
        return audit(owner, project, repo) if a.audit else move(a, owner, project, repo)
    except Fail as e:
        print("track: %s" % e, file=sys.stderr)
    except (KeyError, TypeError, AttributeError, IndexError) as e:
        print("track: unexpected gh output (%s: %s)" % (type(e).__name__, e), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
