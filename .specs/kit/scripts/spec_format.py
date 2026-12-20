"""Leads, the decisions block and their lint findings: pure functions over the text passed in, no I/O, no local imports,
so spec_lint and spec_view both import it (v230 design.md "Summaries", "The decisions block", "Lint findings").

  lead(text)                      the bold lead at the start of text, a trailing '.' dropped, else None
  summary(text, limit, task=False) the lead, else the first sentence (a task: text up to ' · after:' or ' — '), marks
                                  stripped, cut to limit characters with an ellipsis
  req_defs(text, req_pattern)     {id: (line index, requirement text)}: the defining row, heading or list line of each id
  req_texts(text, req_pattern)    {id: requirement text}
  task_texts(text)                [(n, text)] per `- [ ] N text` line (a checkbox without a number is skipped)
  decisions(text)                 the entries of a `## Decisions` section: dicts with id, question, context, options
                                  [(key, label, trade-off or None)], recommended/decided/reverses/discussion line lists
  decided(entry)                  (key, date, who) of a well-formed `decided:` line, else None
  findings(docs, state, req_pattern)  (fails, warns): malformed entries FAIL in any feature; missing or over-long
                                  leads WARN only in a Proposed feature"""
import datetime
import re

REQ_LEAD, TASK_LEAD = 80, 48
ID = re.compile(r"[A-Z][A-Z0-9-]*[0-9]")
OPTION = re.compile(r"- ([a-z]): (.*)")
FIELD = re.compile(r"- (recommended|decided|reverses|discussion):\s*(.*)")
TASK = re.compile(r"\s*- \[[ xX]\] (\d+)\s+(.*)")
DECIDED = re.compile(r"([a-z]) (\d{4}-\d\d-\d\d) (\S.*)")


def plain(s):
    return " ".join(re.sub(r"\*\*|`", "", s).split())


def lead(text):
    m = re.match(r"\*\*(.+?)\*\*", text)
    return re.sub(r"\.$", "", m.group(1).strip()) if m else None


def summary(text, limit, task=False):
    text = text.strip()
    found = lead(text)
    if found is None and task:
        found = re.split(r" · after:| — ", text)[0]
    elif found is None:
        found = re.sub(r"\.$", "", text.split(". ")[0])
    s = plain(found)
    return s if len(s) <= limit else s[:limit - 1].rstrip() + "…"


def req_defs(text, req_pattern):
    """{id: (line index, requirement text)}, in order of first mention. A table row defines only the id in its first
    cell (a row citing another id never defines it); an id defined nowhere takes its first mention."""
    defined, own, seen = re.compile(r"\[(" + req_pattern + r")\]"), {}, {}
    for i, line in enumerate(text.splitlines()):
        table = line.lstrip().startswith("|")  # a row's text is its second cell
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))] if table else []
        for m in defined.finditer(line):
            found = (i, (cells[1] if len(cells) > 1 else "") if table else line[m.end():].lstrip(" :—"))
            seen.setdefault(m.group(1), found)
            if not table or cells[0] == m.group(0):
                own.setdefault(m.group(1), found)
    return {rid: own.get(rid, found) for rid, found in seen.items()}


def req_texts(text, req_pattern):
    return {rid: found[1] for rid, found in req_defs(text, req_pattern).items()}


def task_texts(text):
    return [(int(m.group(1)), m.group(2).strip()) for m in map(TASK.match, text.splitlines()) if m]


def decisions(text):
    entries, cur, section, fence, listed = [], None, False, False, False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        elif fence:
            continue
        elif line.startswith("## "):
            section, cur = re.match(r"## Decisions\b", line) is not None, None
        elif section and line.startswith("### "):
            head = line[4:].split(None, 1) or [""]
            cur, listed = None, False
            if ID.fullmatch(head[0]):
                cur = {"id": head[0], "question": head[1].strip() if len(head) > 1 else "", "context": [], "options": [],
                       "recommended": [], "decided": [], "reverses": [], "discussion": []}
                entries.append(cur)
        elif cur is not None:
            listed = listed or line.startswith("- ")
            opt, field = OPTION.fullmatch(line.rstrip()), FIELD.fullmatch(line.rstrip())
            if opt:
                label, _, trade = opt.group(2).partition(" — ")
                cur["options"].append((opt.group(1), label.strip(), trade.strip() or None))
            elif field:
                cur[field.group(1)].append(field.group(2).strip())
            elif line.strip() and not listed:
                cur["context"].append(line.strip())
    return [dict(e, context=" ".join(e["context"])) for e in entries if e["options"]]


def decided(entry):
    m = DECIDED.fullmatch(entry["decided"][0]) if entry["decided"] else None
    if not m:
        return None
    try:
        datetime.date.fromisoformat(m.group(2))
    except ValueError:
        return None
    return m.groups()


def findings(docs, state, req_pattern):
    fails, warns, seen = [], [], set()
    for e in decisions(docs.get("design", "")):
        def fail(rule, i=e["id"]):
            fails.append("decision %s: %s" % (i, rule))
        keys = [o[0] for o in e["options"]]
        if e["id"] in seen:
            fail("id used twice")
        seen.add(e["id"])
        if len(keys) < 2:
            fail("fewer than two options")
        for k in sorted({k for k in keys if keys.count(k) > 1}):
            fail("repeated option key " + k)
        for k, _, trade in e["options"]:
            if trade is None:
                fail("option %s has no ' — <trade-off>'" % k)
        for name in ("recommended", "decided", "reverses"):
            if len(e[name]) > 1:
                fail(name + ": repeated")
        if e["recommended"] and e["recommended"][0] not in keys:
            fail("recommended: %s names no option" % e["recommended"][0])
        if e["decided"]:
            d = decided(e)
            if not d:
                fail("decided: needs a key, a YYYY-MM-DD date and who")
            elif d[0] not in keys:
                fail("decided: %s names no option" % d[0])
        if e["reverses"] and e["reverses"][0] == e["id"]:
            fail("reverses itself")
    if state == "Proposed":
        items = [(i, t, REQ_LEAD) for i, t in req_texts(docs.get("requirements", ""), req_pattern).items()]
        items += [(str(n), t, TASK_LEAD) for n, t in task_texts(docs.get("tasks", ""))]
        for noun, size in (("REQ(s)", REQ_LEAD), ("task(s)", TASK_LEAD)):
            bare = [i for i, t, s in items if s == size and lead(t) is None]
            if bare:
                warns.append("%d %s without a lead, e.g. %s" % (len(bare), noun, bare[0]))
        over = [i for i, t, s in items if lead(t) is not None and len(plain(lead(t))) > s]
        if over:
            warns.append("lead over %d (%d) characters: %s" % (REQ_LEAD, TASK_LEAD, ", ".join(over)))
    return fails, warns
