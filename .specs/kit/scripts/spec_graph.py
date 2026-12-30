"""The task graph of one tasks.md as a pure model, no I/O: nodes, reduced edges with orthogonal routes, and what was skipped
(v230 design.md "Task graph"). `build(text, req_pattern)` returns
  {"nodes": [{n, title, full, state done|ready|waiting, after (explicit ids or None), reqs, issue, layer, x, y, w, h}],
   "edges": [{src, dst, implicit, points [(x, y)...]}], "notes": [what was skipped and why], "w", "h"}
Bad input (an unknown id, a self edge, an unreadable `after:`, `11.1`, a repeated number, a cycle) is listed in notes and
skipped, never raised. Longest-path layers left to right; an edge spanning k layers gets a bend point (a row slot of its own)
in each layer between, so no route crosses a node box; routes run horizontally out of a node, vertically in the gap's own channel."""
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # an installed kit must stay free of __pycache__ (guarded path)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import spec_format  # noqa: E402
import spec_lint  # noqa: E402

NW, NH, GX, GY, PAD = 170, 48, 48, 24, 8
NUM = re.compile(r"\s*- \[([ xX])\] (\d+)\s")
AFTER = re.compile(r"after:\s*(none|\d+(?:\s*,\s*\d+)*)\s*(?:—|$)")  # the ready rule's pattern, read by orchestrator/core.py after(); `none`: no prerequisite


def parse(text, req_pattern, notes):
    tasks = {}
    for line, block in spec_lint.task_blocks(text):
        m = NUM.match(line)
        if not m:
            notes.append("task line without a plain number skipped: " + line.strip()[:40])
        elif int(m.group(2)) in tasks:
            notes.append("repeated task number %s skipped" % m.group(2))
        else:
            flat, after = " ".join(l.strip() for l in block.splitlines()), None
            found = AFTER.search(flat)
            if found:
                after = [int(i) for i in re.findall(r"\d+", found.group(1))]
            body = line[m.end():]
            tasks[int(m.group(2))] = {
                "n": int(m.group(2)), "ticked": m.group(1) != " ", "after": after, "unreadable": not found and "after:" in flat,
                "title": spec_format.summary(body, spec_format.TASK_LEAD, task=True), "full": spec_format.summary(body, 120, task=True),
                "reqs": list(dict.fromkeys(r.group(0) for r in re.finditer(req_pattern, flat))),
                "issue": (re.search(r"#(\d+)", line.partition(" — ")[2]) or [None, None])[1]}
    return tasks


def prerequisites(tasks, notes):
    """{n: [prerequisite ids]} from `after:`; none without it means every lower-numbered task (implicit)."""
    preds, implicit = {}, set()
    for n, t in tasks.items():
        if t["unreadable"]:
            notes.append("task %d: unreadable after: (no edges, waiting)" % n)
            preds[n] = []
        elif t["after"] is not None:
            preds[n] = []
            for p in t["after"]:
                if p == n:
                    notes.append("task %d: after: %d names itself, skipped" % (n, p))
                elif p not in tasks:
                    notes.append("task %d: after: %d names no task, skipped" % (n, p))
                elif p not in preds[n]:
                    preds[n].append(p)
        else:
            preds[n] = [m for m in tasks if m < n]
            implicit.add(n)
    return preds, implicit


def drop_cycles(preds, notes):
    seen = {}

    def visit(n):
        seen[n] = 1
        for p in list(preds[n]):
            if seen.get(p) == 1:  # p is on the path to n: this edge closes a cycle
                preds[n].remove(p)
                notes.append("cycle: the edge %d -> %d is dropped" % (p, n))
            elif p not in seen:
                visit(p)
        seen[n] = 2
    for n in sorted(preds):
        if n not in seen:
            visit(n)


def reduce_edges(preds):
    """Drop a -> n when a is reachable from another prerequisite of n."""
    # shortcut: O(n^3) transitive reduction, fine for a few dozen tasks; index reachability past 100 tasks
    anc = {}

    def above(n):
        if n not in anc:
            anc[n] = set(preds[n]).union(*(above(p) for p in preds[n]))
        return anc[n]
    return {n: [p for p in ps if not any(p in above(o) for o in ps if o != p)] for n, ps in preds.items()}


def place(reduced):
    """layer per task, a row slot per node or bend point, and each edge's chain of items (src, bends..., dst)."""
    layer = {}

    def depth(n):
        if n not in layer:
            layer[n] = 1 + max((depth(p) for p in reduced[n]), default=-1)
        return layer[n]
    for n in reduced:
        depth(n)
    key = lambda i: (i, 0, 0) if isinstance(i, int) else (i[1], 1, i[2])  # a bend point sorts after the task it follows
    chains, lay, before = {}, {n: layer[n] for n in reduced}, {}
    for n, ps in reduced.items():
        for p in ps:
            chains[(p, n)] = [p] + [("b", p, n, k) for k in range(layer[p] + 1, layer[n])] + [n]
            for k in range(layer[p] + 1, layer[n]):
                lay[("b", p, n, k)] = k
            for u, v in zip(chains[(p, n)], chains[(p, n)][1:]):
                before.setdefault(v, []).append(u)
    row = {}
    for k in range(max(layer.values(), default=-1) + 1):
        items = sorted((i for i in lay if lay[i] == k), key=key)
        want = {i: sum(row[u] for u in before[i]) / len(before[i]) if i in before else items.index(i) for i in items}
        prev = -1
        for i in sorted(items, key=lambda i: (want[i], key(i))):
            row[i] = max(want[i], prev + 1)
            prev = row[i]
    return layer, lay, row, chains


def route(chains, lay, row, implicit):
    """Orthogonal points per edge: out of the right middle, along its own channel in the gap, into the next left middle."""
    x = lambda i: PAD + lay[i] * (NW + GX)
    yc = lambda i: PAD + row[i] * (NH + GY) + NH / 2
    hops = {}
    for e, chain in chains.items():
        for u, v in zip(chain, chain[1:]):
            hops.setdefault(lay[u], []).append((min(yc(u), yc(v)), max(yc(u), yc(v)), e, u, v))
    channel = {}
    for k, group in hops.items():
        for idx, (_, _, e, u, _) in enumerate(sorted(group, key=lambda g: g[:3])):
            channel[(e, u)] = x(u) + NW + GX * (idx + 1) / (len(group) + 1)
    edges = []
    for e, chain in chains.items():
        pts = []
        for u, v in zip(chain, chain[1:]):
            cx = channel[(e, u)]
            pts += [(x(u) + NW, yc(u)), (cx, yc(u)), (cx, yc(v)), (x(v), yc(v))]
        edges.append({"src": e[0], "dst": e[1], "implicit": e[1] in implicit,
                      "points": [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]})
    return sorted(edges, key=lambda e: (e["src"], e["dst"]))


def build(text, req_pattern):
    notes = []
    tasks = parse(text, req_pattern, notes)
    full, implicit = prerequisites(tasks, notes)
    drop_cycles(full, notes)
    layer, lay, row, chains = place(reduce_edges(full))
    done = {n for n, t in tasks.items() if t["ticked"]}
    nodes = []
    for n, t in sorted(tasks.items()):
        state = "done" if t["ticked"] else "ready" if not t["unreadable"] and all(p in done for p in full[n]) else "waiting"
        nodes.append({"n": n, "title": t["title"], "full": t["full"], "state": state, "after": t["after"], "reqs": t["reqs"], "issue": t["issue"],
                      "layer": layer[n], "x": PAD + layer[n] * (NW + GX), "y": PAD + row[n] * (NH + GY), "w": NW, "h": NH})
    width = 2 * PAD + (max(layer.values(), default=0) + 1) * NW + max(layer.values(), default=0) * GX
    return {"nodes": nodes, "edges": route(chains, lay, row, implicit), "notes": notes, "w": width,
            "h": 2 * PAD + max(row.values(), default=0) * (NH + GY) + NH}
