# Upgrading the kit

What a project that already runs specter does by hand after `install.sh` replaces the kit. The installer replaces
`.specs/kit/` whole and never edits your `spec-kit.json`, steering files or specs, so this file lists only what it cannot
do for you. After an upgrade it prints the blocks for the versions between yours and the new one. To read it again, open
this file.

Newest first, one `## <version>` block per release since 0.4.1 (a release that changes nothing for a project says so).
Three line forms are machine-read; everything else is prose:

- `- action:` something you do, once. From 0.15.0 on a release has none: the installer does it, or the old path keeps
  working.
- ``- key: `name` = `<JSON default>` `` a `spec-kit.json` key you may add. A missing key already acts as this default,
  so adding it is optional.
- `- stub: <kit path> -> <kit path>[#<heading>]`, under Stubs: a file a release removed or moved stays at its old path as
  a stub that points at its replacement, for good, so your links, citations and gate rows into the kit keep working.
  Paths are relative to the kit (`.specs/kit/` in a project).

## Stubs

- stub: docs/pipeline.md -> docs/review-loop.md#The stages of a change
- stub: scripts/org_check.py -> docs/upgrading.md#0.15.0

## 0.15.0

`gates.py --scope REF` runs only the Gates rows a change since REF can affect, read from an optional `Runs on` column of
backticked globs (see the template's `spec-rules.md`); a table without it runs every row, and nothing changes until a caller passes `--scope`.

`.specs/kit/docs/pipeline.md` is now a stub that points at `review-loop.md`, section "The stages of a change", so a link
of yours to it keeps working. `.specs/kit/scripts/org_check.py` is a stub that prints a line and exits 0: the org check
is specter's own and moved to specter's `tests/org_check.py` (not installed), which amends v255's "The kit ships only
what users can use" for that one path. `.specs/.gitignore` gains `__pycache__/`, so a kit script run leaves the tree
clean. `.specs/kit/CONTRACT` (2) names the surface the factory drives; it runs on contract 1 (0.14.0) and 2, and stops at
preflight on any other with the command that upgrades the kit.

- key: `cite_docs` = `[]`: docs outside `.specs/` (fnmatch globs on root-relative paths) whose citations `spec_lint --cites` checks; a line citation there FAILs.

## 0.14.0

No new `spec-kit.json` key. The upgrade adds `spec_view.py` (one local review page per feature), `handover.py` (tick the
task, push evidence to the `evidence` branch, run hygiene and the body check before a task PR is handed over),
`specter_style.py` with `tokens.json` and the Hand font, and two helpers they import (`spec_format.py`, `spec_graph.py`).
`gates.py --head SHA --base REF` gates an exact commit in a detached copy; it needs a git with `merge-tree --write-tree`
(2.38 or later). `pr_body.py skeleton` prints a body to start from. The builder and inspector cards, the next-task and
final-pr playbooks and `review-loop.md` call these commands, and final-pr runs `provenance.py` on the story PR. The
new-feature playbook and the feature templates ask for a `## Decisions` block, bold leads and the `spec_view.py` page.

`spec_lint` FAILs a malformed `## Decisions` entry in a design.md. It WARNs when a `Proposed` feature's requirement or
task has no bold lead or one that is too long. A missing block is never a FAIL, and a feature not marked `Proposed` gains
no lead WARN.

- action: if you copied `.specs/kit/templates/github/specter-auto-merge.yml` into `.github/workflows/`, copy it again: its
  job no longer runs for a head ending in `/integration`, so it cannot approve or squash a final story PR. The installer
  never rewrites your workflows.

## 0.13.0

`sort_diff.py` sorts a change into hot spot, logic and mechanical; its two keys are optional and read as committed at
the base.

- action: the `### Review` block must carry the six-column verdict table header
  `| Severity | Location | Evidence | Trigger | Consequence | Fix |`, even with zero rows (REQ-V060-13); `ready.py` is not
  ready without it, or with a verdict row after a level 1 to 3 heading that ends the block.
- key: `hot_globs` = `["*.proto", "*.sql", "*/db/migration/*", "*openapi*", "*/security/*", "*Security*", "*/auth/*", "*Auth*", "*Crypto*", "Dockerfile*", ".github/*", "*/helm/*", "*application*.yml", "*application*.yaml", "*application*.properties"]`: replaces the built-in hot-spot list.
- key: `generated_globs` = `[]`: paths always sorted as mechanical.
- key: `steering_max_lines` = `200`: `spec_lint` WARNs when a steering file, `AGENTS.md` or `CLAUDE.md` passes this many lines; `null` turns it off.
- action: optional, two new `spec-kit.json` keys: `hygiene` (default `{}`), an object read by `hygiene.py` (`budgets`,
  `pins`, `function_lines` 80, `functions`, `line_chars` 160, `long_lines`) that does nothing until you run
  `hygiene.py`, where an unknown key is an error; and `gates_parallel` (default `[]`), gate ids such as `["G3", "G6"]`
  that `gates.py` runs side by side; and `gates_partial_env` (default `[]`), names of environment variables that narrow a gate
  run (such as `["GUARDS"]`): `gates.py --head` writes its green marker, which lets the pre-push hook skip a tree already gated, only
  when none of them is set.
- action: optional, if you adopt `merge_bar.py`: in your steering `autonomy.md`, change the row "Agent credentials cannot approve or merge" to "Agent credentials cannot approve or merge into the default branch; a script (never an agent) may merge a task PR into a story's integration branch at the bar". The installer never rewrites steering.

The v150 operating model has retired two roles (`generator`, `reviewer`) for `builder` and `inspector`, and adds an
organizer, three managers, a maintainer, a board and a gates-and-tools card: ten role cards in `.specs/kit/roles/`, and
the `builder`, `inspector` and `planner` Claude agents in `.claude/agents/`. The upgrade installs them.

- action: the retired cards `roles/generator.md` and `roles/reviewer.md` and the retired agents
  `.claude/agents/generator.md` and `.claude/agents/reviewer.md` are removed only when the old kit's record holds that
  file unchanged: its `.specs/kit/MANIFEST`, or else its `v<old>` tag. The tag records only the cards, so the agents
  need the MANIFEST. An edited file stays in place (retired, but kept), and so does any file when neither record exists.
  The installer prints `install: kept <path>: edited since install; the role is now builder` (or `inspector`): move your
  changes to the new card or agent, then delete the old file.

`--uninstall` no longer deletes an agent, skill, Cursor rule or pre-commit hook you edited: a file whose bytes differ
from its `.specs/kit/MANIFEST` row stays and is listed under `Kept (edited)`. With no MANIFEST it deletes none of them
and moves each to `.specter-uninstalled/<its path>` (the hook to `.specter-uninstalled/git-hooks/pre-commit`). The
upgrade records the hook in MANIFEST; until then uninstall removes the hook only when it equals the kit's copy.

## 0.12.0

No `action` for a single-repo project. A platform repository sets `layer` and writes `system/repos.md`
(`.specs/kit/templates/` has the `repos.md` and `contracts.md` templates).

- key: `layer` = `null`: `"platform"` turns on the platform layer; `"member"` or `null` leaves it off.
- key: `members_root` = `null`: where member checkouts live; null means the project's parent folder.

## 0.11.0

No `action`. The `Max bytes` Evidence column in `steering/autonomy.md` is optional (default 4000), and
`.specs/kit/templates/github/specter-auto-merge.yml` is a workflow template you may copy.

## 0.10.0

- action: if a tier in `.specs/steering/autonomy.md` is Human `none`, re-read review-loop step 5 (an App approver,
  approval bound to the head sha, the size cap and `complexity: trivial`) before relying on it.
- action: a public repository with no `SECURITY.md`: copy `.specs/kit/templates/SECURITY.md` to the root.
- key: `readme` = `{"path": "README.md", "max_lines": 200, "sections": [], "deny": []}`: settings for `readme_check.py`.

## 0.9.0

- action: if `autonomy.md` has a Guardrails section, rows three and six were reworded: update both, check the platform
  does what they say, re-date them.
- action: the `### Review` block carries `rounds: <n>`; `ready.py` warns when it is missing.

## 0.8.0

- action: if `autonomy.md` exists, add the `## Guardrails` and `## Evidence` sections from the template: without
  Guardrails every `none` tier is labelled `spot`.
- action: the human writes `Human-Findings: <n>` at the human check (never on an auto-merge: 0.11 refuses it there), and `Fixes: <sha>` goes on an escaped-defect fix (`sync.md`).

## 0.7.0

- action: the `### Gates` block from `gates.py` changed (`pass (…)`, `FAIL (exit N)`, `not run`, a verdict line): change
  any script that greps it, and gitignore gate output.
- action: the review table is `| Severity | Location | Evidence | Trigger | Consequence | Fix |` with `blocker` or
  `advisory` only.
- action: tiers and guarded globs are relative to the repository root: a profile under a subfolder's `.specs/` adds the
  subfolder prefix.
- action: set `merged_ref` in `spec-kit.json` for `tiers.py` and `ready.py`; the first run after this upgrade runs them
  from the specter checkout, since the base has no kit yet.
- action: delete any committed `__pycache__` under `.specs/kit/`.

## 0.6.5

No `action`: the kit did not change.

## 0.6.0

No `action`. `autonomy.md` and `lessons.md` are optional; without `autonomy.md` nothing changes.

## 0.5.0

- action: `gates.py` reads a `| # | Gate | Command |` table in `.specs/steering/spec-rules.md` (Definition of Done). A 0.4.1
  spec-rules has a one-line gate: move the commands into that table, as in
  `.specs/kit/templates/steering/spec-rules.md`, or `gates.py` exits 2.
- action: add a `Deploy impact:` line to open tasks, and record how CI/CD consumes the repository (setup Q9) in the
  profile.
- action: optional: setup can generate `.specs/ONBOARDING.md` from `.specs/kit/templates/ONBOARDING.md`.
- key: `decisions` = `{}`: `enabled` (true) and `backlinks` (false, "warn", true) for the decisions log checks.
- key: `denylist_sha256` = `[]`: digests of names kept out of shared specs (`spec_lint.py --hash-term`).
- key: `unresolved_req` = `"warn"`: `"off"` silences the WARN for a REQ cited outside a feature and defined nowhere.
