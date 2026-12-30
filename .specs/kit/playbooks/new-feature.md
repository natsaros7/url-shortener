# Playbook: new feature spec

Write the spec **before** code, for any change over the threshold in `.specs/steering/spec-rules.md` §1.
Owner: Planner

The step before this one is [`goal.md`](goal.md).
**Run on:** the strongest model (planning). **Gate:** `spec_lint.py <feature>` exits 0, **and** the user approves.

## 1. Name and frame

- Folder: `.specs/features/<id>-<kebab-summary>/`. Use the tracker key as the prefix when one exists
  (for example `ord-142-request-timestamp-validation`).
- Pick a short, unique `<FEAT>` code for requirement IDs (for example `TSV`, giving `[REQ-TSV-01]`).
- Read the router, the affected `domains/<domain>/design.md`, the Drift Register, and the decision authority
  (spec-rules §4). Pull or fetch first, so you ground against the current main branch.

## 2. requirements.md: WHAT and WHY

Copy the template. Keep the sections in this order:

1. **Why.** Verified evidence: commit sha, date, `path:line`, and what the code does today. Write down what you
   checked and how (`rg isMandatory` finds only tests). This is what makes the spec trustworthy.
   Cite a function, class or shell function by name (`` `order/rest/CurrencyPolicy.java#CurrencyPolicy` ``): it
   survives edits above it, and the citation gate fails when the name goes or is defined twice.
   For code this feature moves or deletes, write the evidence as plain text pinned to the base commit
   (`` `order/rest/CurrencyPolicy` (lines 9-19 at `<sha>`, moved by this feature) ``): a live `path:line` to it stops
   resolving once the work lands, or lands on other code, and `--cites` WARNs on one into a file the design's
   `- **Touches:**` lines name or into another feature's spec.
2. **User story.** One or two lines.
3. **Decisions that block implementation.** An options table (option, meaning, code effect). If one exists,
   the first task in `tasks.md` is the gate that records the decision. Once decided, carry its options into the
   design's **Trade-offs** table, then delete the section.
4. **Requirements.** A table of `[REQ-<FEAT>-NN]`, requirement and acceptance. The acceptance must be testable:
   name the test or the observable behaviour. Open each requirement's text with a **bold lead**, a one-line summary
   (`**Summaries live in the text.** …`, 80 characters at most): the page shows it, and without one it shows the first sentence.
   EARS phrasing ("When …, the system shall …") helps; see `.specs/kit/docs/spec-driven.md`.
   On a platform root a bracketed id here still defines it: cite a member repo's id without brackets (`REQ-ORD-01`); design and tasks bracket it as usual.
5. **Behaviour deltas** (refactors): every observable change, with who signed it off and when.
6. **Out of scope**, then **Open decisions**.

## 3. design.md: HOW

- Trace **every** REQ to concrete components, files and interfaces. Tables beat prose.
- One section per option when a decision is still open. After the decision, the losing option becomes a row in **Trade-offs**.
- Write each open question as an entry of a `## Decisions` block (template: `kit/templates/feature/design.md`):
  `### Q1 <question>`, one context paragraph, `- a: <label> — <trade-off>` for each option, `- recommended: a`. Entries the
  maintainer already settled carry `- decided: a <YYYY-MM-DD> <who>`. The lint checks the block; the page shows it as cards.
- Fill **Trade-offs** (the chosen option first, do-nothing among the others; fit; reversibility); the lint WARNs when it is missing.
- Use **Mermaid** for current-vs-target or sequence diagrams where they help.
- Include **Tests** (edges, both modes, property-style where the input space is wide), **Rollout / rollback**
  (feature flag or config default, how to undo) and **Spec and doc impact** (which `domains/` files change, and which
  external documents need the owner's attention).
- It must not contradict the architecture authority. If it needs a new decision, say "ADR required" and stop for the user.

## 4. tasks.md: atomic and traceable

- `- [ ] N **<bold lead>.** <imperative task> — [REQ-…]` (the lead is the task's one-line summary, 48 characters at most).
  Every task links at least one REQ. One task is roughly one reviewable diff.
- `· after: N, N` before the ` — [REQ-…]` tail names the tasks whose change this one builds on; `· after: none` says it
  builds on none. A task with neither waits for every lower-numbered open task, so only tasks that say `after:` can run
  side by side.
- On a platform root (`"layer": "platform"`) each task is `- [ ] N <repo>: <what> → <repo>/.specs/features/<f>/ · after: N — [REQ-…]`:
  one registry repo or `platform:` per task, a child feature or PR link, `after:` to existing tasks; cite member ids
  without brackets in `requirements.md`. The lint checks all of it.
- The first task is the decision gate (if there is one). Near the end come the gate run, the spec sync
  (`domains/` update) and the PR.
- A task whose output is a guarded path (an ADR in the critical tier, `requirements.md`, `.specs/steering/`, CI or build
  wrappers) is delivered outside the factory, by an agent session's own PR. Keep it apart from code tasks and declare
  its Touches: the factory's `plan` then names it as a by-hand task before any dispatch (#754).
- For refactors, the **safety net comes first**: characterisation tests (golden responses, query counts, auth matrix)
  on the *unchanged* code, in their own commit or PR. The refactor must pass them unchanged.
- For long work, keep a `## ▶ Resume here` block at the top: goal, where the code is (branch, PR), what's done,
  open decisions, and the exact gate commands.

## 4b. Epic (or feature) issue, task issues, integration branch

After the spec is approved:

- Create the epic (or feature) issue: goal, end state, a link to `design.md`, and a waves table (wave, tasks, depends on).
- Create each task as an issue, a sub-issue of the epic where the tracker supports it, and always also a text link
  in its body: `Part of #N · wave W · depends on #M`.
- Create the story's integration branch `<prefix>/<story>/integration`. Each task is a PR from `<prefix>/<story>/task-<n>`
  into it (a sibling of the task branches: git refuses a branch that is also a directory prefix).
  The Maintainer reviews one final story PR, see [`final-pr.md`](final-pr.md).

## 5. Optional: AGENT_PROMPT.md

When an autonomous agent (or a colleague) will implement the feature, also write `AGENT_PROMPT.md` from the template:
context, requirements, steps, constraints, verification, deliverables, and the points where it must **stop and ask**
(marked `DECISION`). It must stand on its own: someone with no access to this conversation can execute it.

## 6. Gate

```bash
python3 .specs/kit/scripts/spec_lint.py <feature>     # its name, or its folder's path
```

Then render the page and put a screenshot of it in the PR's **Evidence**:

```bash
python3 .specs/kit/scripts/spec_view.py <feature>     # writes <feature-folder>/report.html and prints its path; open it
python3 .specs/kit/scripts/spec_view.py <feature> --adr   # optional: one ADR stub per decided entry, on stdout
```

The page shows what changes, each open decision as option cards, the task graph and the requirements. The user picks
or dismisses options, may type a note per question, and pastes back the copied block: a first line
`decisions <feature>: Q2 b, Q3 none` and a `<id>: <note>` line per note.

Record the answer in `design.md` in the same spec PR:

- an open entry picked gets `- decided: <key> <YYYY-MM-DD> <who> (<issue or chat>)`;
- a decided entry whose pick changed gets a **new** entry (`Q<next>`, the same options, `- reverses: <old id>` and its own
  `decided:` line); the old one stays as history (spec-rules §4);
- `none` means the options were wrong: rewrite them and render again;
- a note keeps the entry open: answer it on the story issue or in the chat, record `- discussion: <the answer> <link>`, and
  write `decided:` only once the user's pick stands after the answer.

Render again, then show the user the page and the open decisions, and wait for approval before any code.
