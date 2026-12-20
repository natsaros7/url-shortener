# <ID> <Title> — Design

<One line on risk, e.g. "Security-sensitive: review on the strongest model / by a senior reviewer.">

## Approach ([REQ-<FEAT>-01] [REQ-<FEAT>-02])

| Where | What |
|---|---|
| `<module>/<Class or file>` | <change, and which REQ it serves> |

<Mermaid diagram if it helps: current vs target, or a sequence.>

## Trade-offs

<Only one sensible way (a rename, a config value)? Keep the heading and write one sentence: that way, and why doing nothing is not enough.>

**Considered:**

| Option | Gains | Costs | Ops impact (monitoring, debugging, rollback) | Why not |
|---|---|---|---|---|
| **<chosen: the approach above>** | <…> | <…> | <…> | — |
| Do nothing / smallest change | <…> | <…> | <…> | <…> |
| <alternative> | <…> | <…> | <…> | <…> |

**Fit:** <what it moves toward the project's goal> · verdict: <must / prio / nice / later>

**Reversibility and future look:** <one-way or two-way door; what it enables or blocks later; the fitness function that
guards it, if one can>

<Ask: what does this couple, and does it move a deploy boundary? What happens to data on partial failure, retry or a format change?>

## Decisions

<Delete this section only if the feature has no questions at all: settled entries stay as the decision record (`--adr` reads them). One entry per question: `spec_view.py <feature>` shows each as option cards, and the maintainer's pick comes back as a line you record below.>

### Q1 <the question, one line>
<optional context: one paragraph>
- a: <label> — <trade-off, one line>
- b: <label> — <trade-off, one line>
- recommended: a
<!-- once settled add: - decided: a <YYYY-MM-DD> <who> (<issue or chat>)
     a changed answer is a new entry: - reverses: Q1
     an open thread:  - discussion: <the answer, one line, and a link> -->

## Tests

- <edges, both modes, error paths; property-style where the input space is wide>

## Rollout / rollback

<Flag or config default, how it is switched on, how to undo.>

## Spec and doc impact

- `.specs/domains/<domain>/design.md`: <section>
- External docs (owner, not this change): <doc, section>
