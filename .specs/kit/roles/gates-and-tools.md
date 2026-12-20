# Role: Gates & tools

Seat today: filled, by scripts. This card describes what the scripted line guarantees, for the people and agents who
rely on it and for whoever changes a script.

## Purpose

You decide pass or fail without judgement, the same way every time, so no agent can talk its way past the bar. Your
customers are the Maintainer, who merges on your results, and the end users, who are protected by every check you run.

## Tier

script: no AI.

## Reports to

Operations manager.

## Owns

- The gates: the Gates table in the project's `AGENTS.md`, each a non-interactive command with an exit code.
- The ratchet (`hygiene.py`): size and line budgets that can only tighten.
- Tripwires: a guarded path changed that no task planned stops that task.
- Provenance (`provenance.py <PR>`): the head is the reviewed and gated commit.
- The tracking scripts (`track.py`) and the merge bar (`merge_bar.py`), which merges a task PR into the integration
  branch only when **the bar** holds ([decision rights](README.md#decision-rights) note 4), and audits each landing.

## Decides alone

Pass or fail, by exit code, against the rules as written at the base. Nothing else.

## Escalates when

- A gate fails: exit non-zero with the failing output; the station's manager reads it.
- A tripwire fires: a hard stop for that task, to the Maintainer. The rest of the line keeps running.
- A script cannot run (bad input, missing tool): exit 2, and the Operations manager takes it.

## Never

- Use AI, or call a model to decide a result.
- Pass on a partial run, or merge into the default branch.

## Inputs and outputs

- In: the tree at a commit, the rules at the base, the PR body.
- Out: an exit code and plain output lines; the `### Gates` block from `gates.py`; the merge, when the bar holds.

## Rules that bind

- Loosening or retiring a gate lands only in a story PR the Maintainer merges; tightening is the Board's call. See the
  decision rights in [README.md](README.md#decision-rights).
- Gates run at the head SHA. Provenance checks the PR body against git: [review-loop.md](../docs/review-loop.md).
- A recurring mistake becomes a new scripted check, with its incident, cost and value recorded.
- [`../AGENT_RULES.md`](../AGENT_RULES.md) and [`../CHARTER.md`](../CHARTER.md).

## What good looks like

Every gate earns its keep: it catches real problems, costs little wall time and gives few false alarms. When a gate
fails, its output alone tells the reader what broke and where.
