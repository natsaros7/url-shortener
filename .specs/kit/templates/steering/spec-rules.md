# Steering — Spec rules (spec-first)

How changes are proposed, designed and tracked in <System>. It wraps the project's existing gates and doesn't replace them.

## 1. When a spec is required

| Change | Spec? |
|---|---|
| Trivial: ≤ <N> LOC, one file, no interface/schema/contract change | No. Edit directly; still pass the Definition of Done. |
| Non-trivial: > <N> LOC **or** several files **or** any API/contract, DB schema, message topic, or domain-boundary change | **Yes**, before touching code (`kit/playbooks/new-feature.md`). |

## 2. Feature layout

```
.specs/features/<id>-<summary>/
├── requirements.md   # WHAT & WHY: evidence, user story, [REQ-<FEAT>-NN] + acceptance
├── design.md         # HOW: every REQ traced to components/interfaces; tests; rollout; doc impact
├── tasks.md          # atomic `- [ ]` tasks, each linked to a REQ
└── AGENT_PROMPT.md   # optional: a standalone brief for an autonomous implementer
```

Folder names are kebab-case and prefixed with the tracker key (`<KEY>-123-…`) when one exists.
Acceptance criteria are testable. `design.md` must not contradict the architecture authority (§4).

## 3. Execution

One task at a time (`kit/playbooks/next-task.md`). Tick it when code and tests are in and the gate is green.
Refactors are characterised first: a safety net on the unchanged code, in its own commit, which the refactor must pass unchanged.

## 4. Decision authority

<ADRs in `<path>` / architecture doc `<path>` / <role>>. A design that needs a new architectural decision
raises one (an ADR, or the project's equivalent) before implementation. Settled decisions that are not ADRs go in
`steering/decisions.md` (template `kit/templates/steering/decisions.md`): cite them by id, and change one only by a new
dated row that supersedes it.

## 5. Domains vs features

`domains/` = **as-built** (living documentation). `features/` = **proposed change**. When a feature lands, fold it into
`domains/`; the feature folder becomes history.

## 6. Grounding

Pull the main branch before asserting code facts. Cite `path:line`. Never assume an API, config key or feature exists.

## 7. Definition of Done

1. Every gate below exits 0. `python3 .specs/kit/scripts/gates.py` runs them in order, stops at the first failure and
   prints a `### Gates` block for the PR description, red runs too (rows after a failure read `not run`). Put the
   cheapest rows first: the run stops at the first failure. One command per row, in backticks; write a `|` inside a command
   as `\|`. `gates.py` executes these commands with `sh -c` from the project root, and nothing else: treat this table
   like code, and read it before running `gates.py` on a branch you didn't write.

   | # | Gate | Command |
   |---|---|---|
   | G1 | <build and tests> | `<exact command, e.g. ./gradlew check or npm test && npm run lint>` |
   | G2 | Spec lint | `python3 .specs/kit/scripts/spec_lint.py` |

   <!-- Optional `| Runs on |` column: backticked globs per row (`src/*` `pom.xml`). `gates.py --scope REF` then runs a row
        only when a path changed since REF matches one of its globs; an empty cell runs the row always. A path no glob
        claims, or a change to this file or to the kit's gates.py, gates_head.py, tiers.py or spec_lint.py, runs every row. -->
   <!-- Where endpoint security scans every process launch, wrap heavy rows in `docker run --rm --memory 2g -v "$PWD":/src:ro <image>`
        and copy /src to the container's /tmp first. Colima and similar runtimes share only $HOME: a clone elsewhere mounts empty. -->

2. `tasks.md` fully ticked and `Status: Done <date> (<branch, commit or PR>)` set; affected `domains/` (and `system/`) docs updated in the same commit (§8).
3. The change states `Deploy impact: none` or `Deploy impact: <job or env>: <what changes>`. CI/CD here consumes
   <a pinned artifact or image | the default branch directly> (setup Q9). If it is not `none`, the people who run CI/CD
   hear before the merge.
4. Fresh-context review on the diff. The reviewer's tier is the `Reviewer` column of the row `tiers.py` gives, run from a
   trusted copy of the kit at the base (`.specs/kit/docs/review-loop.md` step 3), from the Tiers table in `steering/autonomy.md`. <add a project rule here, or delete this note>

## 8. Keep specs in sync

Follow `kit/playbooks/sync.md`. Enforcement: the `pre-commit` hook (`spec_sync` = <warn|block>), plus the
reviewer checking that the diff includes the spec update. If a spec statement becomes false and can't be fixed now,
add a dated Drift Register row.
