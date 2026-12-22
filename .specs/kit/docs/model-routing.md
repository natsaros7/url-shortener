# Model routing (optional)

The point is to spend the strongest model only where judgement matters, and let deterministic scripts decide
pass or fail everywhere else. This works with any vendor: map the tiers to whatever your tool offers.

## Tiers

| Tier | Use for | Claude example | Other tools |
|---|---|---|---|
| **script** | Gates: build, tests, lint, `spec_lint.py`, `spec_sync_check.py`, CI | (no model) | (no model) |
| **light** | Building one well-defined task (Touches, criteria, gate command), extraction, formatting, drafts | `claude-haiku-5-5` | Small/fast model |
| **standard** | Inspecting a task PR, fixes with a known cause, docs, retro analysis | `claude-sonnet-5-5` | Mid-tier model |
| **deep** | Planner, managers, Board; specs, architecture, setup, diagnosis, the trust layer, the fix round after two red gates | `claude-opus-5-5`, high effort | Frontier model, high effort |

## Which step runs where

| Step | Tier | Gate (must pass before the next step) |
|---|---|---|
| Setup / refresh (`setup.md`, `refresh.md`) | deep | `spec_lint.py` + the user approves the domain map |
| Plan: feature spec (`new-feature.md`) | deep | `spec_lint.py <feature>` + the user approves |
| Build: one task (`next-task.md`), by the Builder | light; deep for a trust-layer task | The project's gate (spec-rules §7) |
| Inspect: diff after a green gate (Inspector) | fresh context; the `tiers.py` tier; no profile: **deep** on the trust layer or security, else standard | Findings resolved or rejected with a reason |
| Sync (`sync.md`) | standard | `spec_lint.py` + `spec_sync_check.py` |

## Rules

1. Default to the tier in the table.
2. Every light or standard-tier task ends with its gate. On failure, retry **once** at the same tier with the **full** error output.
3. A task that fails its gate twice gets the deep fix round, with the spec, the diff and both error outputs (specter-run skips
   it when the second failure repeats the first, and the Build manager gets the task at once). A failed deep round goes to the Build
   manager with both outputs, never to "the human"; it decides or convenes the Board ([the ladder](../roles/README.md)). No third round
   (two fix rounds per task, [review-loop.md](review-loop.md) step 4). That seat answers only in a platform run in the container runtime; elsewhere the halt waits at the Build manager's rung for a person.
4. Never escalate without a failed gate. Never skip the gate.
5. **Pin full model IDs, not aliases.** Vendors and org admins remap aliases (`opus`, `sonnet`, `latest`), and an
   unavailable ID can silently fall back to another model. When you change a pin, check what a fresh session actually serves.

## Claude Code wiring

The roles are generic briefs in `.specs/kit/roles/`. When the installer sees Claude Code, it also wires them in as native
sub-agents in `.claude/agents/`, each pinned in its frontmatter: `planner` (deep), `builder` (light), `inspector`
(standard, read-only on code). The main session plans; `builder` implements one task; `inspector` reviews the diff;
`planner` takes the deep fix round and trust-layer reviews. `builder` and `inspector` replace the retired aliases
`generator` and `reviewer` (alias). The shipped orchestrator configs run the Inspector on standard; a review whose label asks for deep
runs the Inspector's command on the Planner's model.

## Other agents

Most agentic CLIs let you choose the model per session or per profile (for example Codex profiles in
`~/.codex/config.toml`, or Cursor's per-chat model picker). Map the three tiers to three profiles and switch by step.
If your tool has sub-agents, point them at the role briefs in `.specs/kit/roles/`. If it doesn't, run review in a **new
session** so the Inspector doesn't share the Builder's context.
