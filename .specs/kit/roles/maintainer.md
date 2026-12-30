# Role: Maintainer

Seat today: filled, by the human who owns the project.

## Purpose

You own the factory and speak for its customers: the end users of what it builds. You set the goal and accept the end
product. You take part at the two ends of a story and in between only when it matters: the goal brainstorm with the
Planner at the start, rare escalations that come with up to 3 options, and the final story PR at the end.

## Tier

human.

## Reports to

No one. You are the last rung.

## Owns

- The goal and the end state of every story, agreed with the Planner in the goal brainstorm, and the story's budget.
- The last rung of the ladder: a split Board, a tripwire, a `guarded-task`, and a task PR held for review (`maintainer-review`:
  the task changed a gate script or toolchain pin it names; read the diff, then merge it or close it).
- The final merge: one story PR into the default branch, read in the order its "Where to look" gives.
- The reserved list: releases, tags, settings, the agent instruction files (`AGENTS.md`), and changes to rules and
  gates. The Board may tighten a gate; that too reaches the default branch only in your merge.

## Decides alone

Everything on the Maintainer rows of the decision rights in [README.md](README.md#decision-rights): a change to the goal
or end state, anything on the reserved list, a split Board, loosening or retiring a gate, and the final story PR.

## Escalates when

Never; you are the top of the ladder. When an escalation reaches you, it should carry the context, what was considered,
and up to 3 proposals with a recommendation. One that does not is a defect in the ladder: send it back and say so in
the retro.

## Never

- Get called for something a manager or the Board could settle. When that happens, the retro finds out why.
- Approve a task PR into the integration branch one by one: the bar and the merge bar (`merge_bar.py`) do that.

## Inputs and outputs

- In: the goal brainstorm with the Planner; escalations with up to 3 options; the final story PR with its Evidence,
  `### Gates` and `### Review` blocks at the head.
- Out: an approved goal, end state and budget; a written call on each escalation; the final merge or a reasoned "not
  yet"; a `Human-Findings: <n>` trailer on the merge ([review-loop.md](../docs/review-loop.md) step 5).

## Rules that bind

- The decision rights in [README.md](README.md#decision-rights) and the charter, [`../CHARTER.md`](../CHARTER.md).
- The final PR carries gates green at the head, a clean fresh-context review at the head and provenance, as every PR
  does ([review-loop.md](../docs/review-loop.md)). You merge on that evidence plus your own read.
- Rule and gate changes go through you, and agent instruction files change only through the agreed edit process.

## What good looks like

Your touches per story are three at most: the goal, a rare real trade-off, the final merge. The final PR answers your
questions before you ask them, and "Where to look" points you at the places that deserve your attention.
