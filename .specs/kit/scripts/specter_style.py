#!/usr/bin/env python3
"""The specter look in one place: tokens, the hand font, the sketch pen and the diagram template. Python 3.8+, stdlib only.
Ships in the kit (tokens.json and fonts/ beside it), so an installed project's pages wear it too.
docs/design/specter_style.py re-exports it.

Usage: python3 kit/scripts/specter_style.py template   print the diagram template SVG (docs/design/diagram-template.svg)
       python3 kit/scripts/specter_style.py check      exit 1 if that file is stale or the font is over its budget
       python3 kit/scripts/specter_style.py css        print the :root token block (dark default, light by preference)
       python3 kit/scripts/specter_style.py audit FILE...  print `look: FILE: finding` per off-token colour or off-table chip word;
                                                       exit 1 on any, 2 on an unreadable file

Import it from a string template: css(), font_face(), pen(), star(css=True), chip(key, detail), STATES, audit(), ink_line(), ink_ring(), ink_sparkle().
See docs/design/style.md.
"""
import base64
import json
import math
import random
import html
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOKENS = json.loads((HERE / "tokens.json").read_text())
FONT = HERE / "fonts" / "architects-daughter.woff2"
TEMPLATE = HERE.parent.parent / "docs" / "design" / "diagram-template.svg"  # only in the specter repo
FONT_BUDGET = 16 * 1024  # bytes of woff2; every SVG that embeds it carries 4/3 of this as base64


def _vars(theme):
    return ";".join(f"--{k}:{v}" for k, v in TOKENS[theme].items())


def css():
    """The :root block: dark by default, light when the reader prefers it, `data-theme` forces either."""
    fonts = ";".join(f"--{k}:{v}" for k, v in TOKENS["font"].items())
    return (f":root{{{_vars('dark')};{fonts};--radius:{TOKENS['radius']}px}}\n"
            f'@media (prefers-color-scheme:light){{:root:not([data-theme="dark"]){{{_vars("light")}}}}}\n'
            f':root[data-theme="light"]{{{_vars("light")}}}\n:root[data-theme="dark"]{{{_vars("dark")}}}')


# The theme picker (#829), one script for every page: it applies a saved choice before the first paint, gives every
# `.specter-theme` button the theme a click switches to as its label, and when the page has none adds a small button in
# a row of its own at the top of the page (#834: a fixed one covered headings, links and text on a phone). Clicks are
# delegated and a MutationObserver relabels a button swapped in later (the control room swaps .wrap every 2 s). The
# gallery's key, so a choice carries across pages; no choice follows prefers-color-scheme. A page with a CSP hashes this
# exact text.
THEME_JS = (
    "(function(){var d=document,r=d.documentElement,K='specterTheme',q=matchMedia('(prefers-color-scheme: light)');"
    "try{var s=localStorage.getItem(K);if(s==='light'||s==='dark')r.setAttribute('data-theme',s)}catch(e){}"
    "function cur(){return r.getAttribute('data-theme')||(q.matches?'light':'dark')}"
    "function lab(){var t=(cur()==='dark'?'light':'dark')+' theme';"
    "[].forEach.call(d.querySelectorAll('.specter-theme'),function(b){if(b.textContent!==t)b.textContent=t})}"
    "function put(){if(!d.querySelector('.specter-theme')){var w=d.createElement('div'),b=d.createElement('button');"
    "w.className='specter-theme-bar';w.style.cssText='display:flex;justify-content:flex-end;padding:8px 10px 0';"
    "b.type='button';b.className='specter-theme';b.style.cssText='padding:5px 11px;"
    "border-radius:999px;border:1px solid var(--line);background:var(--sky-2);color:var(--muted);cursor:pointer;"
    "font:12px/1.2 ui-monospace,SFMono-Regular,Menlo,monospace';w.appendChild(b);d.body.insertBefore(w,d.body.firstChild)}"
    "var st=d.createElement('style');st.textContent='@media print{.specter-theme,.specter-theme-bar{display:none!important}}';"
    "d.head.appendChild(st);lab();"
    "if(window.MutationObserver)new MutationObserver(lab).observe(d.body,{childList:true,subtree:true})}"
    "d.addEventListener('click',function(e){if(!(e.target.closest&&e.target.closest('.specter-theme')))return;"
    "r.setAttribute('data-theme',cur()==='dark'?'light':'dark');try{localStorage.setItem(K,cur())}catch(e){}lab()});"
    "if(q.addEventListener)q.addEventListener('change',lab);"
    "if(d.body)put();else d.addEventListener('DOMContentLoaded',put)})();")


def theme_script():
    """The picker as one <script> element, for a page's <head>."""
    return f"<script>{THEME_JS}</script>"


def font_face():
    """Architects Daughter (OFL 1.1, fonts/OFL.txt) as family "Hand", inline: CSPs and <img> SVGs block font URLs."""
    data = base64.b64encode(FONT.read_bytes()).decode()
    return (f'@font-face{{font-family:"Hand";src:url(data:font/woff2;base64,{data}) format("woff2");'
            f"font-display:swap}}")


def pen(d, colour=None, extra=""):
    """The sketch pen: a path drawn twice, 2 px at 0.75, then 1 px offset by 1 px at 0.35."""
    p1, p2 = TOKENS["pen"]["pass1"], TOKENS["pen"]["pass2"]
    c = colour or TOKENS["dark"]["pen"]
    base = f'fill="none" stroke="{c}" stroke-linecap="round" stroke-linejoin="round"{extra}'
    return (f'<path d="{d}" {base} stroke-width="{p1["width"]}" opacity="{p1["opacity"]}"/>'
            f'<path d="{d}" {base} stroke-width="{p2["width"]}" opacity="{p2["opacity"]}" '
            f'transform="translate({p2["offset"]} {p2["offset"]})"/>')


# --- hand-inked shapes (from the quest map): seeded, so the same input draws the same wobble every time ---

def _smooth(pts):
    mid = lambda a, b: ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    m0 = mid(pts[0], pts[1])
    d = f"M{m0[0]:.1f} {m0[1]:.1f}"
    for i in range(1, len(pts) - 1):
        m = mid(pts[i], pts[i + 1])
        d += f" Q{pts[i][0]:.1f} {pts[i][1]:.1f} {m[0]:.1f} {m[1]:.1f}"
    return d


def ink_line(x1, y1, x2, y2, seed, amp=1.6, passes=1):
    rng = random.Random(seed)
    j = lambda: rng.uniform(-amp, amp)
    out = []
    for _ in range(passes):
        bow = rng.uniform(-2.5, 2.5) * amp
        mx, my = (x1 + x2) / 2 + bow, (y1 + y2) / 2 - bow
        out.append(f"M{x1 + j():.1f} {y1 + j():.1f} Q{mx:.1f} {my:.1f} {x2 + j():.1f} {y2 + j():.1f}")
    return " ".join(out)


def ink_ring(cx, cy, r, seed, passes=1):
    rng = random.Random(seed)
    out = []
    for _ in range(passes):
        a0, n = rng.uniform(0, 6.283), 12
        pts = []
        for k in range(n + 3):
            a = a0 + k * (6.283 + 0.6) / n
            rr = r * (1 + rng.uniform(-0.07, 0.07))
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        out.append(_smooth(pts))
    return " ".join(out)


def ink_sparkle(cx, cy, r, seed):
    """A four-point star: the destination's mark."""
    rng = random.Random(seed)
    pts = []
    for k in range(9):
        a = -math.pi / 2 + k * math.pi / 4
        rr = (r if k % 2 == 0 else r * 0.34) * (1 + rng.uniform(-0.05, 0.05))
        pts.append((cx + rr * math.cos(a) + rng.uniform(-.8, .8), cy + rr * math.sin(a) + rng.uniform(-.8, .8)))
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + "Z"


# --- the star and state vocabulary, one function per state ---

GHOST = "M0,-14a12,12 0 0 1 12,12v15l-4,-3-4,3-4,-3-4,3-4,-3-4,3v-15a12,12 0 0 1 12,-12z"


def star(state, x, y, seed=0, css=False):
    """css=True paints with var(--token), so one SVG follows the page's light and dark sets; the default is the dark hexes."""
    t = {k: f"var(--{k})" for k in TOKENS["dark"]} if css else TOKENS["dark"]
    if state == "done":
        return f'<circle cx="{x}" cy="{y}" r="7" fill="{t["done"]}"/>' + pen(ink_ring(x, y, 12, seed), t["done"])
    if state == "bad":
        return (f'<circle cx="{x}" cy="{y}" r="9" fill="{t["bad"]}"/><path d="M{x - 4},{y - 4}l8,8M{x + 4},{y - 4}l-8,8" '
                f'stroke="{t["sky"]}" stroke-width="2.2" stroke-linecap="round"/>')
    if state == "now":
        return (f'<circle cx="{x}" cy="{y}" r="28" fill="{t["now"]}" opacity="0.12"/>'
                f'<circle cx="{x}" cy="{y}" r="9" fill="{t["now"]}"/>' + pen(ink_ring(x, y, 16, seed), t["now"]) +
                f'<g transform="translate({x - 34} {y - 44})"><path d="{GHOST}" fill="{t["ghost"]}"/>'
                f'<circle cx="-4" cy="-2" r="1.8" fill="{t["sky"]}"/><circle cx="4" cy="-2" r="1.8" fill="{t["sky"]}"/></g>')
    if state == "todo":
        return f'<circle cx="{x}" cy="{y}" r="9" fill="none" stroke="{t["faint"]}" stroke-width="1.5" stroke-dasharray="3 3"/>'
    if state == "dest":
        return (f'<ellipse cx="{x}" cy="{y}" rx="56" ry="20" fill="{t["glow"]}" opacity="0.08" transform="rotate(-20 {x} {y})"/>'
                + pen(ink_sparkle(x, y, 22, seed), t["ink"]))
    raise ValueError(f"unknown star state: {state}")


# --- the one state table: key -> (star state, word, colour token). The seven star states first, then the aliases ---
STATES = {
    "done": ("done", "done", "done"), "bad": ("bad", "failed", "bad"), "now": ("now", "now", "now"),
    "todo": ("todo", "to do", "faint"), "dest": ("dest", "delivered", "ink"),
    "review": ("review", "waiting for a human", "review"), "stopped": ("stopped", "stopped", "faint"),
    # aliases: a word readers already know, on one of the seven marks (design.md "One vocabulary")
    "ready": ("todo", "ready", "ink"), "waiting": ("todo", "waiting", "faint"),
    "stale": ("stopped", "stale", "faint"), "unreadable": ("stopped", "unreadable", "faint"),
    "proposed": ("review", "proposed", "review"), "in-progress": ("now", "in progress", "now"),
    "blocked": ("bad", "blocked", "bad"), "dropped": ("stopped", "dropped", "faint"),
    "live": ("done", "live", "done"), "built": ("todo", "built", "ink"), "paper": ("todo", "paper", "faint"),
    "held": ("bad", "held", "bad"), "queued": ("todo", "queued", "faint"), "guarded": ("review", "guarded", "review"),
}


def glyph(key, x=0, y=0, seed=3):
    """The legend-size mark for a table key: no glow, no ghost, always var(--token), for HTML."""
    st, _, col = STATES[key]
    c = f"var(--{col})"
    ring = lambda r: pen(ink_ring(x, y, r, seed), c)
    if st == "done":
        return f'<circle cx="{x}" cy="{y}" r="4" fill="{c}"/>' + ring(7)
    if st == "bad":
        return (f'<circle cx="{x}" cy="{y}" r="7" fill="{c}"/><path d="M{x - 3},{y - 3}l6,6M{x + 3},{y - 3}l-6,6" '
                f'stroke="var(--sky)" stroke-width="1.8" stroke-linecap="round"/>')
    if st == "now":
        return f'<circle cx="{x}" cy="{y}" r="4.5" fill="{c}"/>' + ring(7.5)
    if st == "review":
        return ring(6.5) + f'<circle cx="{x}" cy="{y}" r="2" fill="{c}"/>'
    if st == "dest":
        return pen(ink_sparkle(x, y, 8, seed), c)
    if st == "stopped":  # solid ring and a slash: never the dashed to-do ring
        return (f'<circle cx="{x}" cy="{y}" r="6" fill="none" stroke="{c}" stroke-width="1.4"/>'
                f'<path d="M{x - 4},{y + 4}L{x + 4},{y - 4}" stroke="{c}" stroke-width="1.4" stroke-linecap="round"/>')
    return f'<circle cx="{x}" cy="{y}" r="6" fill="none" stroke="{c}" stroke-width="1.4" stroke-dasharray="3 3"/>'


def chip(key, detail=None):
    """A state is a star plus the table's word, never colour alone; ` · detail` follows when given. Style `.chip` and
    `.c-<key>` in the page. A key outside STATES raises, so no free text reaches the class attribute."""
    if key not in STATES:
        raise ValueError(f"unknown state key: {key!r}")
    text = STATES[key][1] + (f" · {detail}" if detail is not None else "")
    return (f'<span class="chip c-{key}"><svg width="18" height="18" viewBox="-9 -9 18 18" aria-hidden="true">'
            f'{glyph(key)}</svg>{html.escape(text)}</span>')


# --- the audit: colours outside the tokens and chip words outside the table; pure text in, findings out ---
HEX = r"#[0-9a-fA-F]{3,8}(?![\w-])"
TOKEN_HEXES = {v.lower() for t in ("dark", "light") for v in TOKENS[t].values()}
DECL = re.compile(r"([\w-]+)\s*:\s*([^;{}]*)(?=[;}]|$)")  # a value must end at ; or }, so a selector `a:hover #id{` is skipped
CHIP = re.compile(r'<span class="chip c-([\w-]+)">(?:<svg.*?</svg>)?([^<]*)</span>', re.S)
ATTR = re.compile(r'(?<![\w-])(?:fill|stroke|stop-color|color)=["\'](' + HEX + ')["\']')


def audit(text, path=""):
    """Findings as `line N: ...`. A hex counts only in a colour context: a CSS value (<style>, a .css file, style="..."),
    a custom property, or an SVG fill, stroke, stop-color or color attribute. shortcut: regexes, no HTML parser; a colour built
    at run time in a script is not seen, upgrade when a surface builds colours in JS."""
    regions = [(0, text)] if str(path).endswith(".css") else []
    regions += [(m.start(1), m.group(1)) for m in re.finditer(r"<style[^>]*>(.*?)</style>", text, re.S)]
    regions += [(m.start(2), m.group(2)) for m in re.finditer(r'\sstyle=(["\'])(.*?)\1', text, re.S)]
    found = []
    for off, css_text in regions:
        for d in DECL.finditer(css_text):
            val = re.sub(r'"[^"]*"|\'[^\']*\'|url\([^)]*\)', "", d.group(2))
            found += [(off + d.start(2), h) for h in re.findall(HEX, val)]
    found += [(m.start(1), m.group(1)) for m in ATTR.finditer(text)]
    out = [f"line {text.count(chr(10), 0, at) + 1}: off-token colour {h}" for at, h in sorted(found) if h.lower() not in TOKEN_HEXES]
    for m in CHIP.finditer(text):
        key, word = m.group(1), html.unescape(m.group(2)).split(" · ")[0]
        if key not in STATES or word != STATES[key][1]:
            out.append(f"line {text.count(chr(10), 0, m.start()) + 1}: chip c-{key} reads {word!r}, the table says "
                       f"{STATES[key][1] if key in STATES else 'no such key'!r}")
    return out


def _style():
    f, t = TOKENS["font"], TOKENS["dark"]
    return (f"{font_face()}\n.serif{{font-family:{f['serif']}}}.hand{{font-family:{f['hand']}}}"
            f".sans{{font-family:{f['sans']}}}.mono{{font-family:{f['mono']}}}"
            f".ink{{fill:{t['ink']}}}.muted{{fill:{t['muted']}}}.faint{{fill:{t['faint']}}}")


# The sample's stars: (state, x, y, hand label, mono sublabel, label x, label y, anchor); the sublabel sits 18 px below
SAMPLE = [("done", 130, 175, "Plan", "Planner · 40s", 130, 213, "middle"),
          ("done", 290, 150, "Build", "Builder · 3m 10s", 290, 112, "middle"),
          ("bad", 450, 172, "Gates", "2 of 5 red", 450, 134, "middle"),
          ("done", 290, 300, "Fix", "Builder · 2m 02s", 290, 338, "middle"),
          ("done", 450, 285, "Gates", "5 of 5 green", 450, 323, "middle"),
          ("now", 620, 240, "Review", "now · Inspector", 646, 246, "start"),
          ("dest", 840, 150, "PR", "the destination", 840, 196, "middle"),
          ("todo", 730, 330, "Planner fix", "only if review blocks", 750, 336, "start")]
LABEL = {"bad": "bad", "now": "now", "todo": "muted"}


def _body():
    t, out = TOKENS["dark"], []
    rng = random.Random(7)  # the night sky's dust: same stars on every run, kept off the stars and their labels
    busy = [(n[1], n[2]) for n in SAMPLE] + [(n[5], n[6] + 6) for n in SAMPLE]
    for _ in range(60):
        x, y, r, o = rng.uniform(24, 936), rng.uniform(96, 372), rng.choice((0.6, 0.8, 1.1)), rng.uniform(.25, .6)
        if all(abs(x - bx) > 70 or abs(y - by) > 24 for bx, by in busy):
            out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="{t["ink"]}" opacity="{o:.2f}"/>')
    out.append(f'<text x="32" y="48" class="serif ink" font-size="26">A task\'s path to its star</text>'
               f'<text x="32" y="72" class="sans muted" font-size="14">specter diagram template · copy it, then replace '
               f'the stars and the labels</text>')
    p = {i: (n[1], n[2]) for i, n in enumerate(SAMPLE)}
    for a, b in ((0, 1), (1, 2), (3, 4), (4, 5)):
        out.append(pen(ink_line(*p[a], *p[b], 300 + a)))
    out.append(f'<path d="M440,182 C410,230 340,250 298,288" fill="none" stroke="{t["bad"]}" stroke-width="1.6" '
               f'stroke-dasharray="6 6" opacity="0.8"/><text x="384" y="244" class="hand" font-size="15" '
               f'fill="{t["bad"]}">back to the Builder</text>')
    out.append(f'<path d="M640,226 L816,160" stroke="{t["faint"]}" stroke-width="1.8" stroke-dasharray="4 8"/>'
               f'<path d="M636,256 C670,300 690,330 718,330" fill="none" stroke="{t["dim"]}" stroke-width="1.4" '
               f'stroke-dasharray="3 7"/>')
    for i, (state, x, y, label, sub, lx, ly, anchor) in enumerate(SAMPLE):
        out.append(star(state, x, y, 70 + i))
        out.append(f'<text x="{lx}" y="{ly}" text-anchor="{anchor}" class="hand" font-size="20" '
                   f'fill="{t[LABEL.get(state, "ink")]}">{label}</text><text x="{lx}" y="{ly + 18}" '
                   f'text-anchor="{anchor}" class="mono muted" font-size="12">{sub}</text>')
    return "\n".join(out)


def _legend():
    """A bottom strip: the vocabulary at legend size (no glow, no ghost)."""
    t, x = TOKENS["dark"], 40
    out = [f'<path d="M24,384 H936" stroke="{t["line"]}" stroke-width="1"/>']
    marks = {"done": lambda x: f'<circle cx="{x}" cy="408" r="5" fill="{t["done"]}"/>',
             "failed": lambda x: star("bad", x, 408),
             "now": lambda x: f'<circle cx="{x}" cy="408" r="6" fill="{t["now"]}"/>',
             "to do": lambda x: star("todo", x, 408),
             "delivered": lambda x: f'<path d="{ink_sparkle(x, 408, 10, 5)}" fill="none" stroke="{t["ink"]}" '
                                    f'stroke-width="1.4"/>'}
    for label, mark in marks.items():
        out.append(mark(x) + f'<text x="{x + 18}" y="413" class="sans muted" font-size="13">{label}</text>')
        x += 18 + 8 * len(label) + 44
    return "\n".join(out)


def template():
    t, r = TOKENS["dark"], TOKENS["radius"]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="440" viewBox="0 0 960 440" role="img" '
            f'aria-labelledby="specter-diagram-title specter-diagram-desc">\n'
            f"<title id=\"specter-diagram-title\">A task's path to its star (specter diagram template)</title>\n"
            f'<desc id="specter-diagram-desc">Sample run: plan, build and gates in round 0, the gates fell, the fix '
            f'round passed its gates, review is live, the pull request is the destination, and a Planner fix '
            f'waits only if review blocks.</desc>\n'
            f"<!-- generated by kit/scripts/specter_style.py template; edit the generator, not this file -->\n"
            f"<style>\n{_style()}\n</style>\n"
            f'<rect x="0.5" y="0.5" width="959" height="439" rx="{r}" fill="{t["sky"]}" stroke="{t["line"]}"/>\n'
            f"{_body()}\n{_legend()}\n</svg>\n")


def check():
    errors = []
    if FONT.stat().st_size > FONT_BUDGET:
        errors.append(f"{FONT.name}: {FONT.stat().st_size} bytes, budget {FONT_BUDGET} (subset it)")
    if not TEMPLATE.exists() or TEMPLATE.read_text() != template():
        errors.append(f"{TEMPLATE.name} is stale: python3 kit/scripts/specter_style.py template > docs/design/{TEMPLATE.name}")
    assert pen("M0 0").count("<path") == 2 and ink_ring(0, 0, 5, 1) == ink_ring(0, 0, 5, 1)  # two passes, seeded
    for e in errors:
        print("FAIL " + e)
    return 1 if errors else 0


def run_audit(files):
    bad = 0
    for f in files:
        try:
            text = Path(f).read_text()
        except (OSError, UnicodeDecodeError) as e:
            print(f"look: {f}: unreadable: {e}")
            return 2
        for finding in audit(text, f):
            print(f"look: {f}: {finding}")
            bad = 1
    return bad


def main(argv):
    cmd = argv[0] if argv else ""
    if cmd == "template":
        sys.stdout.write(template())
    elif cmd == "css":
        print(css())
    elif cmd == "check":
        return check()
    elif cmd == "audit" and len(argv) > 1:
        return run_audit(argv[1:])
    else:
        return __doc__
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
