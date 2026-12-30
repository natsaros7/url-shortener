# Roles: the factory's company

The factory runs like a small company. This file is the one source of truth for role names: the roster, the aliases
for retired names, and who decides what. Each role has a card in this folder, and **the card is the brief**: a
dispatcher hands an agent its card plus the task, not a paraphrase. Why we work this way: [`../CHARTER.md`](../CHARTER.md).
The picture: [`../docs/org-chart.html`](../docs/org-chart.html).

Two ideas hold it together. **The one who writes the code is never the one who approves it.** And **pay for judgement,
not typing**: light builds, standard inspects, deep plans and decides, and scripts decide pass or fail.

## Roster

| Role | Card | Tier | Also runs on | Reports to | Owns | Never | Seat today |
|---|---|---|---|---|---|---|---|
| Maintainer | [maintainer.md](maintainer.md) | human | - | - | goal, last rung, final merge, reserved list | called for what others settle | filled |
| Planner | [planner.md](planner.md) | deep | - | Maintainer | goal brainstorm, trade-offs, design, epic | builds what it designed | spec station and fix round in code; brainstorm by hand |
| Organizer | [organizer.md](organizer.md) | deep | - | Maintainer | picked card to story PR, order, waves, retros, gate inspection, scoreboard | edits code; changes the goal | `organize.py` carries one card to a story PR; the rest by hand |
| Board | [board.md](board.md) | deep | standard | Maintainer (2) | a trade-off: one call, or 3 options | meets with no written question | a seat's `board` call in a task run; `convene.py` in a session; retros by hand |
| Build manager | [build-manager.md](build-manager.md) | deep | - | Organizer | assigns, unblocks, build decisions | writes code | batches, the fix-round cap and routed halts in code; its release reaches the rerun; unblocking by hand |
| Inspection manager | [inspection-manager.md](inspection-manager.md) | deep | - | Organizer | review depth, disputed verdicts, the bar | reviews its own station's output | review depth, scoped re-reviews and the story's follow-up in code and in the tool; routed halts |
| Operations manager | [operations-manager.md](operations-manager.md) | deep | - | Organizer | boxes, cost caps, tracker, infra | relaxes a gate | story start and story end in code, routed halts as before |
| Builder | [builder.md](builder.md) | light | deep | Build manager | one task, test first, gate run, Evidence (1) | approves; commits off branch | filled (1) |
| Inspector | [inspector.md](inspector.md) | standard | deep | Inspection manager | fresh-context review of each task PR; deep on trust | edits code | filled |
| Gates & tools | [gates-and-tools.md](gates-and-tools.md) | script | - | Operations manager | gates, ratchet, tripwires, provenance | uses AI | filled |

1. A Builder runs on light when its task is well defined: Touches, acceptance criteria and a gate command are all
   present. A planned trust-layer task is built by hand on deep instead (decision-rights note 3 below); in a factory
   run it halts as `guarded-task`.
2. Any manager or the Organizer convenes the Board with a written question; a split goes to the Maintainer. A decision
   meeting runs on deep, one fresh agent per lens, and `convene.py` counts the votes; retro analysis runs on standard,
   and the Organizer synthesises it.

Managers are deep but are called only at a decision point, never on every step. A feature team is at most 3 builders
and 1 inspector under the station managers. The three station managers have code for routed halts: in a
specter-run with the platform on and the container runtime, their seat answers one manager-rung halt (see the escalate playbook). The
Operations manager also runs in `organize.py` at story start (the floor preflight, the card and spec guards) and story end (cleanup
and the digest). The Inspection manager runs in `inspection.py` (its card's outputs) and in `organize.py`, which files the
story's follow-up issue at story close. Everywhere else, and in every empty seat, the session acting in that seat follows its
card and logs every step-in. The full Owns and Never of each role are in its card.

## Aliases

These retired names are accepted for one release, then removed. The patterns target identifiers, so ordinary words like
"a fresh reviewer" stay legal.

| Old name | New name | Pattern |
|---|---|---|
| generator | Builder | `[`]generator[`]` |
| reviewer | Inspector | `[`]reviewer[`]` |
| Architect | Planner | `\bArchitect\b` |
| Foreman | Gates & tools | `\bForeman\b` |
| controller | Organizer | `\bcontroller\b` |

Retired: Foreman also named the operations lens of a retro, which is now the Operations manager's view. A session that
filled an empty seat was once called the controller (retired); now it is "the session acting in an empty seat".

## Decision rights

A two-way door is a reversible choice; a one-way door is not. The cards link here rather than copy this table.

| Decision | Who decides | Escalates to |
|---|---|---|
| Inside the approved design and reversible (a two-way door) | the station manager | - |
| Changes the design, goes over the story budget, or touches the trust layer | the Board | the Maintainer, if the Board is split |
| Changes the goal or end state; on the reserved list; the Board is split | the Maintainer | - |
| An unplanned trust-layer change (a tripwire) or a `guarded-task` | never a manager or the Board: a hard stop (note 2) | the Maintainer, at once |
| A planned trust-layer change (the approved design names it) | the Board records it; built and inspected as note 3 says | the Maintainer, at the final PR |
| A task PR into the integration branch | the merge bar (`merge_bar.py`), at the bar (note 4) | the Board |
| The final story PR into the default branch | the Maintainer | - |
| Tightening a gate | the Board, via the retro or the gate inspection | - |
| Loosening or retiring a gate | the Board proposes; it lands only in a story PR the Maintainer merges | the Maintainer |

1. **Written down.** Every decision goes on the ticket: who decided, the question, the options weighed, the call and
   why. An escalation that reaches the Maintainer carries the context, what was considered, and up to 3 proposals with
   a recommendation.
2. **Tripwire.** A guarded path changed that no task planned. The hard stop is for that task only; the rest of the line
   keeps running. No manager and no Board meeting can release it.
3. **Planned trust-layer change.** Built by hand on deep, never by the factory. Inspected deep and adversarially.
   Recorded by the Board, merged into the integration branch at the bar, and named first under the final PR's
   "Where to look". No trust-layer change reaches the default branch without the Maintainer's merge.
4. **The bar.** Gates green at the head, a clean review at the head, an Evidence block, and provenance. A script merges,
   never an agent: `python3 .specs/kit/scripts/merge_bar.py <pr> --repo <owner/name>`, run from a clone of the base,
   merges a task PR into the integration branch only when `provenance.py` passes at the head and `pr_body.py check`
   finds nothing, and refuses a PR into the default branch. The Inspection manager settles a disputed verdict.
5. **The reserved list.** Releases, tags, settings, the agent instruction files (`AGENTS.md`), and changes to rules and
   gates. Tightening a gate is the Board's call (the table above); like every change, it reaches the default branch
   only in the Maintainer's merge.

**The ladder.** A station that hits a problem stops its own item (the andon cord) and calls its manager. The manager
decides or convenes the Board. The Board returns one call or, only when split, takes up to 3 options to the Maintainer.

## How to use them with any agent

| Your tool | How |
|---|---|
| Any agent, no extra features | Start a **new session**: *"Act as `.specs/kit/roles/inspector.md`. The diff is `<patch>`, the feature `<feature>`."* |
| Model per session or profile (Codex profiles, Gemini `--model`, Cursor's picker) | Map deep / standard / light to three profiles; pick by the card's Tier |
| Sub-agents (e.g. Claude Code) | The installer wires planner, builder and inspector in as sub-agents (`.claude/agents/`) |

A new session is a fresh context.

The loop that ties Builder, Inspector and Planner together: [`../docs/review-loop.md`](../docs/review-loop.md). Which
tier runs which step: [`../docs/model-routing.md`](../docs/model-routing.md).
