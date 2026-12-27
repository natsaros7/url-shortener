#!/usr/bin/env python3
"""One local page per feature: what changes, decisions to pick, requirements. Python 3.8+, stdlib only, no network, no clock.

Usage: python3 .specs/kit/scripts/spec_view.py [--specs DIR] FEATURE [--out FILE]      default OUT = DIR/features/FEATURE/report.html
       python3 .specs/kit/scripts/spec_view.py [--specs DIR] FEATURE --adr              one ADR stub per decided entry, on stdout
       python3 .specs/kit/scripts/spec_view.py [--specs DIR] --all --out-dir D          D/<feature>.html for every feature
Writes the page and prints its path; opens nothing. Every word comes from the feature's spec files (spec_format.py parses the
bold leads and the `## Decisions` block); spec text is HTML-escaped and never reaches a script. Exit 0 written, 1 a feature
failed to render (named on stderr, the rest still written), 2 bad arguments, no such feature or a symlinked output file.
"""
import base64
import hashlib
import html
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__ (guarded path)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import spec_format  # noqa: E402
import spec_graph  # noqa: E402
import spec_lint  # noqa: E402
import spec_report  # noqa: E402
import specter_style  # noqa: E402

E = html.escape
BUTTONS = ('<div class="btns"><button class="pick" aria-pressed="false">Pick</button>'
           '<button class="dis" aria-pressed="false">Dismiss</button></div>')
STATE_WORDS = {"done": "done", "ready": "ready: every prerequisite is done", "waiting": "waiting on a prerequisite"}
STATE_SHORT = {"done": "done", "ready": "ready", "waiting": "waiting"}
PICTURES = (("what-changes.svg", "image/svg+xml"), ("what-changes.png", "image/png"))
CSS = specter_style.css() + "\n" + specter_style.font_face() + """
*{box-sizing:border-box}html{background:var(--sky);color-scheme:dark}
@media (prefers-color-scheme:light){html:not([data-theme="dark"]){color-scheme:light}}html[data-theme="light"]{color-scheme:light}
body{margin:0;padding:2rem 1rem 7rem;background:var(--sky);color:var(--ink);font:15px/1.55 var(--sans)}main{max-width:960px;margin:auto}
p,td,li{overflow-wrap:anywhere}
a{color:var(--ink);text-underline-offset:3px;text-decoration-color:var(--faint)}:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
h1{margin:0;font:400 2.2rem/1.2 var(--serif)}h2{margin:2.5rem 0 .75rem;font:400 1.5rem/1.3 var(--serif)}code{font:.85em var(--mono)}
h3{margin:0 0 .3rem;font:600 1rem/1.3 var(--sans)}.lead{font-size:1.1rem;margin:.4rem 0 1rem;color:var(--muted)}.prog{margin:.4rem 0}
.stars{display:inline-flex;flex-wrap:wrap;max-width:100%;gap:2px;vertical-align:middle;margin-right:.5rem}.stars svg{overflow:visible}\
.mu{color:var(--muted);font-size:.85rem}
.chip{display:inline-flex;align-items:center;gap:6px;font:12.5px/1 var(--mono);color:var(--muted);white-space:nowrap}.chip svg{flex:none;overflow:visible}
.c-bad{color:var(--bad)}.c-now{color:var(--now)}.c-review{color:var(--review)}.c-done{color:var(--done)}
.c-ready{color:var(--ink)}.c-waiting{color:var(--faint)}
img.pic{display:block;max-width:100%;border:1px solid var(--line);border-radius:var(--radius);background:var(--sky-2)}
.q{margin:1.2rem 0;padding:1rem 1.25rem;border:1px solid var(--line);border-radius:var(--radius);background:var(--sky-2)}
.q.sup{opacity:.6;background:var(--fill-neutral)}.qid{font-family:var(--mono);color:var(--review)}.flag{min-height:1.3rem;margin-bottom:.5rem}
.rev,.tag{display:inline-block;margin-right:.3rem;padding:0 .5rem;border-radius:99px;font-size:.75rem;font-weight:600;
border:1px solid var(--line);color:var(--ink);background:var(--fill-neutral)}
.rev{background:var(--fill-bad);border-color:var(--bad)}.tag.dec{background:var(--fill-done);border-color:var(--done)}
.tag.open{background:var(--fill-now);border-color:var(--now)}.tag.rec{align-self:flex-start;background:var(--fill-review);border-color:var(--review)}
.opts{display:grid;gap:.8rem;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}
.opt{padding:.8rem;border:1px solid var(--line);border-radius:12px;background:var(--sky);display:flex;flex-direction:column;gap:.35rem}
.opt p{margin:0;font-size:.9rem;color:var(--muted);flex:1}.opt .tag{align-self:flex-start}.opt.dec{border-color:var(--done);background:var(--fill-done)}
.opt.on{border:3px solid var(--now);padding:calc(.8rem - 2px);background:var(--fill-now)}
.opt.off{opacity:.4}.opt.off .ch{text-decoration:line-through}
.pick-badge{align-self:flex-start;padding:0 .5rem;border-radius:99px;font-size:.75rem;font-weight:700;background:var(--now);color:var(--sky)}
.btns,.disc,#sticky,.live,.changed{display:none}.js .btns{display:flex;gap:.5rem}.js .disc{display:block}.js #sticky{display:flex}
.js .live{display:inline;margin-left:.4rem;font:.9rem var(--mono);color:var(--now)}
.js .changed{display:inline;margin-left:.4rem;padding:0 .5rem;border-radius:99px;font-size:.75rem;font-weight:700;background:var(--now);color:var(--sky)}
.js .changed[hidden]{display:none}
button{font:600 13px var(--sans);padding:.35rem .8rem;border-radius:10px;border:1px solid var(--line);
background:var(--sky-3);color:var(--ink);cursor:pointer}
#fallback[hidden]{display:none}
button:hover{border-color:var(--faint)}button:disabled{opacity:.5;cursor:default}
button[aria-pressed=true].pick,#copy{background:var(--now);color:var(--sky);border-color:var(--now)}#copy:disabled{background:var(--sky-3);color:var(--ink)}
.thread{margin:.4rem 0;padding-left:1.4rem;color:var(--muted);font-size:.88rem}.disc{margin-top:.8rem}.disc label{font:18px var(--hand)}
.disc textarea,#fallback{display:block;width:100%;margin-top:.2rem;padding:.5rem;font:14px var(--sans);color:var(--ink);
background:var(--sky);border:1px solid var(--line);border-radius:10px}
#sticky{position:fixed;left:0;right:0;bottom:0;padding:.7rem 1rem;background:var(--sky-2);border-top:1px solid var(--line);
gap:1rem;align-items:center;justify-content:center;flex-wrap:wrap}
#line{font:14px var(--mono);white-space:pre-wrap;max-width:60rem}#msg{font-size:.85rem;color:var(--muted)}
g.nd{cursor:pointer}g.nd rect{fill:var(--sky);stroke:var(--line);stroke-width:1.5}g.nd.done rect{fill:var(--fill-done)}
g.nd.ready rect{fill:var(--fill-neutral)}g.nd.waiting rect{stroke-dasharray:5 4}
g.nd.sel rect,g.nd:focus rect{stroke:var(--pen);stroke-width:3}
g.nd:focus{outline:none}g.nd text{fill:var(--ink);font:13px var(--sans)}g.nd .nn{font:17px var(--hand)}g.nd .nt{fill:var(--muted);font-size:11.5px}
svg.graph{max-width:100%;height:auto;background:var(--sky-2);border:1px solid var(--line);
border-radius:var(--radius)}
.ed.im path{stroke-dasharray:4 4}svg.lg{width:28px;height:8px;margin-right:.4rem;vertical-align:middle}
svg.lg line{stroke:var(--pen);stroke-width:1.6;stroke-dasharray:4 4}
.legend{display:flex;flex-wrap:wrap;gap:1rem;margin:.5rem 0;font-size:.85rem;color:var(--muted)}
#tip{margin-top:.6rem;padding:.7rem 1rem;border:1px solid var(--line);border-radius:12px;background:var(--sky-2);min-height:3.2rem}
.notes{color:var(--muted);font-size:.85rem}
.rq{border:1px solid var(--line);border-radius:12px;background:var(--sky-2);margin:.4rem 0;padding:.5rem .9rem}.rq summary{cursor:pointer}
.rq p{margin:.5rem 0 0;font-size:.88rem;color:var(--muted);white-space:pre-wrap}.rq b{color:var(--ink)}
.rid{font-family:var(--mono);color:var(--review);margin-right:.5rem}
"""
# The first script: plain functions, no DOM, no window, no storage (the test runs it under node).
LOGIC = r"""
function clean(note) {
  return String(note == null ? '' : note).replace(/[\r\n\u2028\u2029]/g, ' ').trim().slice(0, 2000);
}
function recorded(entries) {
  var sel = {};
  entries.forEach(function (e) { if (!e.superseded && e.decided) sel[e.id] = e.decided; });
  return { sel: sel, dis: [], notes: {} };
}
function storageKey(feature, path) { return 'specter-view:' + path + ':' + feature; }
function copyText(feature, entries, state) {
  var picks = [], notes = [];
  entries.forEach(function (e) {
    if (e.superseded) return;
    var sel = state.sel[e.id] || '';
    var off = e.keys.every(function (k) { return state.dis.indexOf(e.id + k) >= 0; });
    if (off) picks.push(e.id + ' none');
    else if (sel && sel !== e.decided) picks.push(e.id + ' ' + sel);
    var n = clean(state.notes[e.id]);
    if (n) notes.push(e.id + ': ' + n);
  });
  return ['decisions ' + feature + ': ' + (picks.length ? picks.join(', ') : '(nothing picked)')].concat(notes).join('\n');
}
function restore(raw, entries) {
  var base = recorded(entries), s;
  try { s = JSON.parse(raw); } catch (e) { return base; }
  var obj = function (x) { return x !== null && typeof x === 'object' && !Array.isArray(x); };
  if (!obj(s) || !obj(s.sel) || !obj(s.notes) || !obj(s.decided) || !Array.isArray(s.dis)) return base;
  var out = { sel: base.sel, dis: [], notes: {} };
  entries.forEach(function (e) {
    if (e.superseded || s.decided[e.id] !== (e.decided || '')) return;
    var v = s.sel[e.id];
    if (typeof v === 'string' && (v === '' || e.keys.indexOf(v) >= 0)) out.sel[e.id] = v;
    s.dis.forEach(function (d) { if (typeof d === 'string' && e.keys.some(function (k) { return d === e.id + k; })) out.dis.push(d); });
    var n = typeof s.notes[e.id] === 'string' ? clean(s.notes[e.id]) : '';
    if (n) out.notes[e.id] = n;
  });
  return out;
}
"""
# The second script: wires the DOM and storage to the first. Spec text enters only through .value and textContent.
DOMJS = r"""
(function () {
  document.body.classList.add('js');
  var entries = DATA.entries, feature = DATA.feature, key = storageKey(feature, location.pathname), byId = {};
  entries.forEach(function (e) { byId[e.id] = e; });
  var state;
  try { state = restore(localStorage.getItem(key), entries); } catch (e) { state = recorded(entries); }
  var qs = Array.prototype.slice.call(document.querySelectorAll('.q:not(.sup)'));
  var line = document.getElementById('line'), copy = document.getElementById('copy'), msg = document.getElementById('msg');
  var fallback = document.createElement('textarea'), timer;
  fallback.id = 'fallback'; fallback.rows = 4; fallback.hidden = true; document.getElementById('sticky').appendChild(fallback);
  function save() {
    try {
      var d = {};
      entries.forEach(function (e) { d[e.id] = e.decided || ''; });
      localStorage.setItem(key, JSON.stringify({ decided: d, sel: state.sel, dis: state.dis, notes: state.notes }));
    } catch (e) { /* a blocked store only loses the memory */ }
  }
  function render(skipSave) {
    qs.forEach(function (q) {
      var id = q.dataset.id, e = byId[id], cur = state.sel[id] || '';
      q.querySelectorAll('.opt').forEach(function (c) {
        var k = c.dataset.key, on = cur === k, off = state.dis.indexOf(id + k) >= 0;
        c.classList.toggle('on', on); c.classList.toggle('off', off);
        var old = c.querySelector('.pick-badge');
        if (old) old.remove();
        if (on) {
          var b = document.createElement('span');
          b.className = 'pick-badge'; b.textContent = '✓ your pick'; c.querySelector('.ch').after(b);
        }
        var p = c.querySelector('.pick'), d = c.querySelector('.dis');
        p.textContent = on ? '✓ Picked' : 'Pick'; p.setAttribute('aria-pressed', on ? 'true' : 'false');
        d.textContent = off ? 'Undo' : 'Dismiss'; d.setAttribute('aria-pressed', off ? 'true' : 'false');
      });
      q.querySelector('.live').textContent = cur ? 'your pick: ' + cur : 'no pick';
      q.querySelector('.changed').hidden = !(e.decided && cur !== e.decided);
      var t = q.querySelector('.note');
      if (document.activeElement !== t) t.value = state.notes[id] || '';
    });
    var text = copyText(feature, entries, state);
    line.textContent = text;
    copy.disabled = text.indexOf('\n') < 0 && text.indexOf('(nothing picked)') >= 0;
    if (!skipSave) save();
  }
  qs.forEach(function (q) {
    var id = q.dataset.id;
    q.querySelector('.note').addEventListener('input', function (ev) { state.notes[id] = ev.target.value; render(); });
    q.querySelectorAll('.opt').forEach(function (c) {
      var k = c.dataset.key;
      c.querySelector('.pick').addEventListener('click', function () {
        state.sel[id] = k; state.dis = state.dis.filter(function (x) { return x !== id + k; }); render();
      });
      c.querySelector('.dis').addEventListener('click', function () {
        var at = state.dis.indexOf(id + k);
        if (at >= 0) state.dis.splice(at, 1); else { state.dis.push(id + k); if (state.sel[id] === k) state.sel[id] = ''; }
        render();
      });
    });
  });
  function said(text) {
    msg.textContent = text; clearTimeout(timer);
    timer = setTimeout(function () { msg.textContent = ''; copy.textContent = 'Copy'; }, 1200);
  }
  function selectText(text) {
    fallback.hidden = false; fallback.value = text; fallback.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { /* no clipboard at all */ }
    if (ok) { fallback.hidden = true; copy.textContent = 'Copied'; said(''); } else { msg.textContent = 'Selected: press Cmd/Ctrl+C'; }
  }
  copy.addEventListener('click', function () {
    var text = copyText(feature, entries, state);
    fallback.hidden = true;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { copy.textContent = 'Copied'; said(''); }, function () { selectText(text); });
    } else selectText(text);
  });
  document.getElementById('reset').addEventListener('click', function () {
    try { localStorage.removeItem(key); } catch (e) { /* unremembered */ }
    state = recorded(entries); render(true);
  });
  var tip = document.getElementById('tip');
  document.querySelectorAll('g.nd').forEach(function (g) {
    function show() {
      document.querySelectorAll('g.nd.sel').forEach(function (x) { x.classList.remove('sel'); });
      g.classList.add('sel');
      var c = document.getElementById('tip-' + g.dataset.n).cloneNode(true);
      c.removeAttribute('id'); c.hidden = false; tip.replaceChildren(c);
    }
    ['mouseenter', 'click', 'focus'].forEach(function (ev) { g.addEventListener(ev, show); });
  });
  render();
})();
"""


def md(s):
    """Escape, then the two inline marks specs use; the escaped text never holds a tag of its own."""
    s = E(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", s)


def dump(data):
    return json.dumps(data, sort_keys=True).replace("<", "\\u003c")  # no spec text can close the script or open a comment


def picture(fdir, title):
    note = ""
    for fname, mime in PICTURES:
        path = fdir / fname
        if path.is_symlink():
            note += '<p class="mu">%s skipped: it is a symlink.</p>' % E(fname)
        elif path.is_file():
            uri = "data:%s;base64,%s" % (mime, base64.b64encode(path.read_bytes()).decode())
            return '<h2>What changes</h2><img class="pic" src="%s" alt="%s">' % (uri, E("What changes: " + title))
    return "<h2>What changes</h2>" + note if note else ""


def entry_html(e, sup_by, known):
    dec, sup = spec_format.decided(e), e["id"] in sup_by
    status = "superseded" if sup else "decided" if dec else "open"
    rec = e["recommended"][0] if e["recommended"] else ""
    tag = ('<span class="tag sup">superseded by <a href="#q-%s">%s</a></span>' % (E(sup_by[e["id"]]), E(sup_by[e["id"]])) if sup else
           '<span class="tag %s">%s</span>' % ("dec" if dec else "open", status))
    cards = ""
    for key, label, trade in e["options"]:
        tags = '<span class="tag rec">recommended</span>' if key == rec else ""
        is_dec = bool(dec and dec[0] == key)
        if is_dec:
            tags += '<span class="tag dec">decided %s by %s</span>' % (E(dec[1]), E(dec[2]))
        btns = "" if sup else BUTTONS
        cards += ('<div class="opt%s" data-id="%s" data-key="%s"><div class="ch"><b>%s</b> %s</div>%s<p>%s</p>%s</div>'
                  % (" dec" if is_dec else "", E(e["id"]), E(key), E(key), E(label), tags, E(trade or ""), btns))
    rev = e["reverses"][0] if e["reverses"] else ""
    flag = ""
    if rev:
        name = '<a href="#q-%s">%s</a>' % (E(rev), E(rev)) if rev in known else E(rev)
        flag = '<div class="flag"><span class="rev">reverses %s</span></div>' % name
    thread = '<ol class="thread">%s</ol>' % "".join("<li>%s</li>" % E(t) for t in e["discussion"]) if e["discussion"] else ""
    controls = "" if sup else ('<div class="disc"><label class="mu" for="note-%s">Discuss</label><textarea class="note" id="note-%s" data-id="%s" rows="2" '
                               'placeholder="A note for the planner (copied with the line)"></textarea></div>' % ((E(e["id"]),) * 3))
    live = "" if sup else '<span class="live"></span><span class="changed" hidden>changed</span>'
    ctx = '<p class="mu">%s</p>' % E(e["context"]) if e["context"] else ""
    return ('<section class="q%s" id="q-%s" data-id="%s" data-status="%s"><h3><span class="qid">%s</span> %s %s%s</h3>'
            '%s%s%s<div class="opts">%s</div>%s</section>'
            % (" sup" if sup else "", E(e["id"]), E(e["id"]), status, E(e["id"]), E(e["question"]), tag, live, ctx, flag, thread, cards, controls))


def decisions_section(design):
    ents = spec_format.decisions(design)
    if not ents:
        free = re.search(r"^## Decisions\b", spec_lint.FENCE.sub("", design), re.M)
        return '<h2>Decisions</h2><p class="mu">design.md has a free-form Decisions section (no option cards).</p>' if free else "", []
    sup_by = {e["reverses"][0]: e["id"] for e in ents if e["reverses"] and e["reverses"][0] != e["id"]}
    sup_by = {k: v for k, v in sup_by.items() if k in {e["id"] for e in ents}}
    is_open = lambda e: e["id"] not in sup_by and not spec_format.decided(e)
    ordered = [e for e in ents if is_open(e)] + [e for e in ents if not is_open(e)]
    known = {e["id"] for e in ents}
    n_open = sum(map(is_open, ents))
    head = '<h2>Decisions</h2><p class="mu">%d open for you, %d decided or superseded. The copy line lists what you picked.</p>' % (n_open, len(ents) - n_open)
    data = [{"id": e["id"], "keys": [o[0] for o in e["options"]], "decided": (spec_format.decided(e) or ("",))[0], "superseded": e["id"] in sup_by}
            for e in ents]
    return head + "".join(entry_html(e, sup_by, known) for e in ordered), data


def tasks_section(m):
    if not m["nodes"] and not m["notes"]:
        return ""
    legend = "".join(specter_style.chip(st) for st in STATE_SHORT)
    legend += '<span><svg class="lg" viewBox="0 0 28 8"><line x1="0" y1="4" x2="28" y2="4"/></svg>implied order</span>'
    paths = ""
    for e in m["edges"]:
        d, (x, y) = "M" + " L".join("%g %g" % p for p in e["points"]), e["points"][-1]  # the last hop always runs right into a node
        paths += '<g class="ed%s">%s%s</g>' % (" im" if e["implicit"] else "", specter_style.pen(d, "var(--pen)"),
                                              specter_style.pen("M%g %gL%g %gL%g %g" % (x - 8, y - 5, x, y, x - 8, y + 5), "var(--pen)"))
    nodes = tips = ""
    for n in m["nodes"]:
        label = n["title"] if len(n["title"]) <= 26 else n["title"][:25] + "…"
        nodes += ('<g class="nd %s" data-n="%d" tabindex="0"><title>%s</title><rect x="%g" y="%g" width="%d" height="%d" rx="8"/>'
                  '<g transform="translate(%g %g)">%s</g><text class="nn" x="%g" y="%g">Task %d · %s</text><text class="nt" x="%g" y="%g">%s</text></g>'
                  % (n["state"], n["n"], E("Task %d: %s (%s)" % (n["n"], n["full"], STATE_WORDS[n["state"]])), n["x"], n["y"], n["w"], n["h"],
                     n["x"] + 16, n["y"] + 17, specter_style.glyph(n["state"], seed=n["n"]), n["x"] + 30, n["y"] + 22, n["n"], STATE_SHORT[n["state"]],
                     n["x"] + 10, n["y"] + 39, E(label)))
        after = "after " + ", ".join(map(str, n["after"])) if n["after"] else "after every lower task" if n["after"] is None else "no prerequisite"
        tips += ('<div id="tip-%d" hidden><b>Task %d: %s</b> <span class="mu">%s%s · %s</span><br><span class="mu">%s</span></div>'
                 % (n["n"], n["n"], E(n["full"]), "#%s · " % E(n["issue"]) if n["issue"] else "", E(STATE_WORDS[n["state"]]), E(after),
                    E(" ".join(n["reqs"]))))
    svg = ('<svg class="graph" viewBox="0 0 %d %d" width="%d" role="img" aria-label="Task dependencies">%s%s</svg>'
           % (m["w"], m["h"], m["w"], paths, nodes)) if m["nodes"] else ""
    notes = '<ul class="notes">%s</ul>' % "".join("<li>%s</li>" % E(t) for t in m["notes"]) if m["notes"] else ""
    return ('<h2>Tasks</h2><div class="legend">%s</div>%s<div id="tip" class="mu">Hover, click or focus a task.</div>'
            '<div id="tips" hidden>%s</div>%s' % (legend, svg, tips, notes))


def requirements_section(req, pattern):
    lines, defined, out = req.splitlines(), re.compile(r"\[(" + pattern + r")\]"), ""
    for rid, (i, text) in spec_format.req_defs(req, pattern).items():
        if lines[i].lstrip().startswith("|"):
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", lines[i].strip().strip("|"))]
            body = "<p><b>Requirement.</b> %s</p>" % md(text)
            body += "<p><b>Acceptance.</b> %s</p>" % md(cells[2]) if len(cells) > 2 else ""
        else:
            body = "<p>%s</p>" % md(spec_lint.req_block(lines, i, defined))
        out += '<details class="rq"><summary><span class="rid">%s</span> %s</summary>%s</details>' % (
            E(rid), E(spec_format.summary(text, spec_format.REQ_LEAD)), body)
    return "<h2>Requirements</h2>" + out if out else ""


def render(specs, name):
    fdir = specs / "features" / name
    req = (fdir / "requirements.md").read_text()
    design = (fdir / "design.md").read_text() if (fdir / "design.md").is_file() else ""
    config = spec_lint.load_config(specs)
    h1 = next((l[2:] for l in req.splitlines() if l.startswith("# ")), name)
    title = re.sub(r"\s+—\s+Requirements\s*$", "", h1).strip()
    story = re.search(r"^## User story[^\n]*\n+((?:.+\n?)+)", req, re.M | re.I)
    lead = '<p class="lead">%s</p>' % md(" ".join(story.group(1).split("\n")).strip()) if story else ""
    done, total = spec_report.progress(specs, name)
    state = spec_report.status(specs, name, done, total)
    decisions, entries = decisions_section(design)
    model = spec_graph.build((fdir / "tasks.md").read_text() if (fdir / "tasks.md").is_file() else "", config["req_id_pattern"])
    tasks = tasks_section(model)
    data = dump({"feature": name, "entries": entries})
    scripts = (LOGIC, "const DATA = %s;\n%s" % (data, DOMJS))
    hashes = " ".join("'sha256-%s'" % base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() for s in scripts + (specter_style.THEME_JS,))
    csp = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; script-src " + hashes
    stars = '<span class="stars">%s</span>' % "".join(
        '<svg width="22" height="22" viewBox="-11 -11 22 22" aria-hidden="true">%s</svg>'
        % specter_style.glyph("done" if i < done else "todo", seed=i + 1) for i in range(total))  # same count as the text line
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="%s">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>%s</title><style>%s</style>%s</head><body><main>'
        '<p class="mu">%s · %s</p><h1>%s</h1>%s<div class="prog">%s<b>%d of %d tasks done</b> <span class="mu">· %s</span></div>%s%s%s%s</main>'
        '<div id="sticky"><code id="line"></code><button id="copy" disabled>Copy</button><button id="reset">Reset to recorded</button>'
        '<span id="msg"></span></div><script id="logic">%s</script><script>%s</script></body></html>\n'
        % (csp, E(title), CSS, specter_style.theme_script(), E(name), E(state), E(title), lead, stars, done, total, E(state),
           picture(fdir, title), decisions, tasks, requirements_section(req, config["req_id_pattern"]), scripts[0], scripts[1]))


def adr(specs, name):
    """One Markdown ADR stub per decided entry, in file order; the project files them in its ADR folder (a start, not the record)."""
    path = specs / "features" / name / "design.md"
    stubs = []
    for e in spec_format.decisions(path.read_text()) if path.is_file() else []:
        dec = spec_format.decided(e)
        if not dec:
            continue
        opts = {k: (label, trade or "") for k, label, trade in e["options"]}
        label, trade = opts.get(dec[0], ("", ""))
        context = ([e["context"]] if e["context"] else []) + (["\n".join("- " + t for t in e["discussion"])] if e["discussion"] else [])
        not_taken = [lab for k, (lab, _) in opts.items() if k != dec[0]]
        stubs.append("\n\n".join([
            "# %s %s: %s" % (name, e["id"], e["question"]),
            "Status: Accepted %s by %s" % (dec[1], dec[2]) + (". Supersedes %s." % e["reverses"][0] if e["reverses"] else ""),
            "## Context", "\n\n".join(context + ["Feature: %s, design.md" % name]),
            "## Options", "\n".join("- %s. %s: %s" % (k, lab, tr) for k, (lab, tr) in opts.items()),
            "## Decision", "%s. %s" % (dec[0], label),
            "## Consequences", trade + ("\n\nNot taken: " + ", ".join(not_taken) if not_taken else "")]) + "\n")
    return "\n".join(stubs)


def write(path, text):
    if path.is_symlink():
        print("refusing to write through a symlink: %s" % path, file=sys.stderr)
        return False
    path.write_text(text)
    print(path)
    return True


def main(argv):
    specs, feature, out, out_dir, every, args = Path(__file__).resolve().parents[2], None, None, None, False, list(argv)
    stub = "--adr" in args
    args = [a for a in args if a != "--adr"]
    while args:
        a = args.pop(0)
        if a in ("--specs", "--out", "--out-dir") and args:
            value = Path(args.pop(0))
            specs, out, out_dir = (value, out, out_dir) if a == "--specs" else (specs, value, out_dir) if a == "--out" else (specs, out, value)
        elif a == "--all":
            every = True
        elif a.startswith("-") or feature:
            return usage()
        else:
            feature = a
    feature = feature and spec_lint.feature_name(specs, feature)  # after the loop: --specs may follow the feature (#541)
    root = specs / "features"
    if not root.is_dir() or every == bool(feature) or (every and (out or not out_dir)) or (feature and out_dir) or (stub and (every or out)):
        return usage()
    names = sorted(p.name for p in root.iterdir() if p.is_dir()) if every else [feature]
    if not every and (not spec_lint.KEBAB.match(feature) or not (root / feature).is_dir()):
        print("no such feature: %s" % feature, file=sys.stderr)
        return 2
    if stub:
        try:
            sys.stdout.write(adr(specs, feature))
        except Exception as e:
            print("%s: %s: %s" % (feature, type(e).__name__, e), file=sys.stderr)
            return 1
        return 0
    failed = 0
    for name in names:
        try:
            text = render(specs, name)
        except Exception as e:  # one feature's trouble never stops the rest
            print("%s: %s: %s" % (name, type(e).__name__, e), file=sys.stderr)
            failed += 1
            continue
        target = (out_dir / (name + ".html") if every else out or root / name / "report.html")
        if every:
            out_dir.mkdir(parents=True, exist_ok=True)
        if not write(target, text):
            return 2
    return 1 if failed else 0


def usage():
    print("usage: spec_view.py [--specs DIR] FEATURE [--out FILE] | spec_view.py [--specs DIR] --all --out-dir D", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
