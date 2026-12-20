#!/usr/bin/env python3
"""One self-contained HTML page: feature progress, open drift, coverage, citation health. Python 3.8+, stdlib only.

Usage: python3 .specs/kit/scripts/spec_report.py [--specs DIR] [--out FILE]     default OUT = DIR/report.html
Reads through spec_lint.py and git (in-flight branches and worktrees). Exit 0 once the page is written; the lint is the gate.
"""
import datetime
import os
import re
import subprocess
import sys
from html import escape as e
from pathlib import Path
from urllib.parse import quote

sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__ (guarded path)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import spec_lint  # noqa: E402
import specter_style  # noqa: E402

STATUS_KEY = {"Done": "done", "In progress": "in-progress", "Proposed": "proposed", "Blocked": "blocked",
              "Dropped": "dropped", "Not started": "todo"}  # the state table's keys (design.md "One vocabulary")
REPORT_CSS = """
*{box-sizing:border-box}body{margin:0;padding:2rem 1rem;background:var(--sky);color:var(--ink);font:15px/1.5 var(--sans)}
main{max-width:960px;margin:auto}h1{margin:0;font:400 2.2rem/1.2 var(--serif)}h2{margin:0 0 .75rem;font:400 1.3rem/1.3 var(--serif)}.mute{color:var(--muted);font-size:.85rem}
.row{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:1rem;margin:1.25rem 0}
.card{background:var(--sky-2);border:1px solid var(--line);border-radius:var(--radius);padding:1rem 1.25rem;margin-bottom:1rem;overflow-x:auto}
.row .card{margin:0}.num{font:400 2.2rem/1.2 var(--serif)}.ok{color:var(--done)}.warn{color:var(--now)}.bad{color:var(--bad)}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:.4rem .5rem;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:500;font-size:.8rem}tr:last-child td{border:0}tr.old td{background:var(--fill-now)}
.badge{margin-left:.4rem;padding:0 .4rem;border:1px solid var(--now);border-radius:4px;font-size:.75rem;color:var(--now)}
.chip{display:inline-flex;align-items:center;gap:6px;font:12.5px/1 var(--mono);color:var(--muted);white-space:nowrap}.chip svg{flex:none;overflow:visible}
td .chip{white-space:normal}td a{overflow-wrap:anywhere}
.bar{height:8px;min-width:48px;background:var(--line);border-radius:4px;overflow:hidden}.bar i{display:block;height:100%;background:var(--done)}
a{color:var(--review)}ul{margin:0;padding-left:1.2rem}code{font:.85em var(--mono)}
"""
CSS = specter_style.css() + "\n" + specter_style.font_face() + REPORT_CSS


def version(specs):
    for p in (specs / "kit" / "VERSION", Path(__file__).resolve().parents[2] / "VERSION"):
        if p.is_file():
            return p.read_text().strip()
    return "unknown"


def progress(specs, name):
    text = (specs / "features" / name / "tasks.md")
    lines = [l for l in text.read_text().splitlines() if spec_lint.TASK.match(l)] if text.exists() else []
    return sum(1 for l in lines if re.match(r"^\s*- \[[xX]\]", l)), len(lines)


def status(specs, name, done, total):
    req = specs / "features" / name / "requirements.md"
    text = req.read_text() if req.exists() else ""
    field = spec_lint.feature_status(text)
    if field and field["state"]:
        return field["state"]
    if re.search(r"^\s*>?\s*(\*\*)?Status:?(\*\*)?\s*\**Done\b", text, re.I | re.M) or (total and done == total):
        return "Done"
    lines = text.splitlines()
    head = lines[:next((i for i, l in enumerate(lines) if l.startswith("## ")), len(lines))]
    if any(re.search(r"(?<!not )(?<!no longer )\bBlocked on\b", l, re.I) for l in head) or any(l.lstrip().startswith("**Blocked on") for l in lines):
        return "Blocked"
    return "Not started" if not done else "In progress"


def table(head, rows, empty):
    if not rows:
        return '<p class="mute">' + e(empty) + "</p>"
    return "<table><tr>" + "".join("<th>" + e(h) + "</th>" for h in head) + "</tr>" + "".join(rows) + "</table>"


def in_flight(root, config):
    """Rows for each local branch not merged into the merged ref plus each worktree on no such branch, or None without git data."""
    # shortcut: local worktrees and branches only; read remote branches when sessions run on more than one machine.
    # shortcut: one row per unmerged branch, so squash-merged branches stay listed; cap to the newest N when that clutters.
    git = lambda *a, cwd=root: subprocess.run(["git", "-C", str(cwd)] + list(a), capture_output=True, encoding="utf-8", errors="replace", timeout=30)
    try:
        trees = [dict(l.split(" ", 1) for l in blk.splitlines() if " " in l) for blk in git("worktree", "list", "--porcelain").stdout.split("\n\n")]
        ref = spec_lint.merged_ref(root, config)[0]
        if ref == "HEAD" and not config["merged_ref"] and trees and "HEAD" in trees[0]:
            ref = trees[0]["HEAD"]  # the fallback HEAD is the cwd's branch, wrong from a linked worktree; use the main checkout's
        branches = git("for-each-ref", "--no-merged=" + ref, "--format=%(refname)%00%(refname:lstrip=2)%00%(committerdate:short)", "refs/heads/") if ref else None
        if not branches or branches.returncode != 0:
            return None
        by_ref = {t["branch"]: t["worktree"] for t in trees if "branch" in t}

        def row(name, wt, date, head):
            names = git("diff", "--name-only", "--relative", ref + "..." + head, "--", ".specs/features").stdout.splitlines()
            feats = sorted({m.group(1) for n in names for m in [re.match(r"\.specs/features/([^/]+)/", n)] if m})
            st = git("--no-optional-locks", "status", "--porcelain", cwd=wt) if wt else None  # never take index.lock from a working agent
            dirty = len(st.stdout.splitlines()) if st and st.returncode == 0 else None  # None: no worktree, or its folder is gone
            return ("<tr><td>" + e(name) + "</td><td>" + (e(wt) if wt else "\u2014") + "</td><td>" + e(date) + "</td><td>" + (str(dirty) if dirty is not None else "\u2014")
                    + "</td><td>" + (", ".join(e(f) for f in feats) or '<span class="mute">no spec</span>') + "</td></tr>"), dirty
        rows, shown = [], set()
        for l in branches.stdout.splitlines():
            full, name, date = l.split("\0")
            shown.add(full)
            rows.append(row(name, by_ref.get(full), date, full)[0])
        for i, t in enumerate(trees):
            if t.get("branch") in shown or "HEAD" not in t:
                continue
            label = t["branch"].replace("refs/heads/", "", 1) if "branch" in t else "detached " + t["HEAD"][:7]
            date = git("log", "-1", "--format=%cd", "--date=short", t["HEAD"], "--").stdout.strip()
            r, dirty = row(label, t["worktree"], date, t["HEAD"])
            if i or dirty:  # the main worktree (first block) shows only when dirty
                rows.append(r)
        return rows
    except (OSError, subprocess.TimeoutExpired):
        return None


def build(specs, out):
    lint, cite, config = spec_lint.lint_all(specs), spec_lint.cites(specs), spec_lint.load_config(specs)
    limit = config.get("drift_max_age_days")
    rel = os.path.relpath(specs, out.parent)
    feats, stale = [], 0
    for f in lint["features"]:
        done, total = progress(specs, f["name"])
        st = status(specs, f["name"], done, total)
        link = quote(rel + "/features/" + f["name"] + "/requirements.md", safe="/")
        pct = round(100 * done / total) if total else 0
        merged = any(w.startswith(spec_lint.MERGED) for w in f["warns"])
        stale += merged
        feats.append("<tr><td><a href=\"" + e(link) + "\">" + e(f["name"]) + "</a></td><td>" + str(done) + "/" + str(total)
                     + '</td><td><div class="bar"><i style="width:' + str(pct) + '%"></i></div></td><td>'
                     + specter_style.chip(STATUS_KEY.get(st, "todo")) + ('<span class="badge">merged, not closed</span>' if merged else "") + "</td></tr>")
    rows = [r for r in lint["drift"] if not r["resolved"]]
    rows.sort(key=lambda r: -(r["age_days"] if r["age_days"] is not None else -1))
    old = lambda r: limit is not None and r["age_days"] is not None and r["age_days"] > limit
    drift = ['<tr class="' + ("old" if old(r) else "") + '"><td>' + e(r["id"]) + "</td><td>" + e(r["sev"]) + '</td><td title="' + e(r["text"], True) + '">'
             + e(r["text"][:120] + ("…" if len(r["text"]) > 120 else "")) + "</td><td>" + (str(r["age_days"]) if r["age_days"] is not None else "\u2014") + "</td><td>" + e(r["file"]) + "</td></tr>" for r in rows]
    resolved = sum(1 for r in lint["drift"] if r["resolved"])
    miss = "tasks.md does not trace "
    findings = [("FAIL ", f["name"] + ": " + t) for f in lint["features"] for t in f["fails"] if not t.startswith(miss)] + \
               [("FAIL ", "broken link: " + l) for l in lint["links"]] + \
               [("FAIL ", r) for r in lint["refs"]] + \
               [("WARN ", f["name"] + ": " + t) for f in lint["features"] for t in f["warns"]] + \
               [("", w) for w in lint["warnings"]]
    uncovered = [f["name"] + ": " + t[len(miss):] for f in lint["features"] for t in f["fails"] if t.startswith(miss)]
    nbad = len(cite["problems"])
    counters = [("Features", len(feats), ""), ("Open drift", len(rows), "warn" if any(old(r) for r in rows) else ""),
                ("Lint FAIL", lint["fails"], "bad" if lint["fails"] else "ok"),
                ("Citation failures", nbad, "bad" if nbad else "ok")] + \
               ([("Merged, not closed", stale, "warn")] if stale else [])
    cards = "".join('<div class="card"><div class="num ' + c + '">' + str(n) + '</div><div class="mute">' + e(t) + "</div></div>"
                    for t, n, c in counters)
    li = lambda items: "<ul>" + "".join("<li>" + i + "</li>" for i in items) + "</ul>" if items else '<p class="mute">None.</p>'
    flight = in_flight(specs.parent, config)
    flight_html = table(["Branch", "Worktree", "Last commit", "Uncommitted", "Feature"], flight, "No unmerged branches.") if flight is not None \
        else '<p class="mute">no git data (git missing, not a repo, or merged ref unresolved)</p>'
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(specs.parent.name)} specs report</title><style>{CSS}</style></head><body><main>
<h1>{e(specs.parent.name)}</h1>
<p class="mute">specter {e(version(specs))} &middot; generated {now}</p>
<div class="row">{cards}</div>
<section class="card"><h2>Features</h2>{table(["Feature", "Tasks", "Progress", "Status"], feats, "No features.")}</section>
<section class="card flight"><h2>In flight</h2>{flight_html}</section>
<section class="card"><h2>Drift</h2>{table(["#", "Sev", "Drift", "Age (days)", "File"], drift, "No open drift rows.")}
<p class="mute">{resolved} resolved{"" if limit is None else ", highlighted: open over " + str(limit) + " days"}</p></section>
<section class="card"><h2>Coverage</h2><p class="mute">Requirements no task links</p>
{li([e(t) for t in uncovered])}<p class="mute">Lint findings</p>{li([e(k + t) for k, t in findings])}</section>
<section class="card"><h2>Citations</h2><p>{cite["count"]} total, <span class="{"bad" if nbad else "ok"}">{nbad} failing</span></p>
{li(["<code>" + e(p["file"] + ": " + p["cite"]) + "</code> " + e(p["reason"]) for p in cite["problems"]]) if nbad else ""}</section>
</main></body></html>
"""


def main(argv):
    specs = Path(__file__).resolve().parents[2]
    out = None
    for flag in ("--specs", "--out"):
        if flag in argv:
            i = argv.index(flag)
            value, argv = Path(argv[i + 1]).resolve(), argv[:i] + argv[i + 2:]
            specs, out = (value, out) if flag == "--specs" else (specs, value)
    if not specs.is_dir():
        print("spec-report: no such specs directory: " + str(specs), file=sys.stderr)
        return 2
    out = out or specs / "report.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(specs, out), encoding="utf-8")
    print("spec-report: wrote " + str(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
