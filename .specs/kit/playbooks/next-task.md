# Playbook: next task

Owner: Build manager

A specter-run does this loop in code (`orchestrator/task.py` and `orchestrator/task_loop.py`, in the specter repo, not installed):
one task, its gates and up to two fix rounds (the second for review blockers only), then the bar, or a halt routed to the Build manager's seat. A session acting in that seat follows this playbook.

Execute a feature one task at a time. **Run on:** the light tier (a small model is enough when the task is well defined).
A planned trust-layer task is built by hand on deep, never by the factory, inspected deep and adversarially, recorded by the
Board, and named first under the final PR's "Where to look". An unplanned one is a tripwire: a hard stop to the maintainer.

0. "Pick up and continue", "resume" or "continue" means this playbook: read the `▶ Resume here` block, and the pinned
   plan issue when the project has a tracker, then run the next task below.
1. Open `.specs/features/<feature>/tasks.md`. Read the `▶ Resume here` block if there is one, then
   `requirements.md` and `design.md`.
2. Take the **first unchecked** task whose prerequisites are done. If it is a `DECISION` gate that is still open, stop and
   ask the user. Don't work around it.
3. Implement only that task. Follow the design. Where the design is silent, don't decide: record an open question
   in `requirements.md` and ask.
4. Run the gate from `.specs/steering/spec-rules.md` (Definition of Done): the narrowest command that covers the change
   now, and the full gate before a push. An agent gates a head one way:
   `python3 .specs/kit/scripts/gates.py --specs .specs --head <sha> --base origin/<base>` (on specter itself
   `python3 kit/scripts/gates.py --specs .specs --head <sha> --base origin/<base>`).
   In a factory run the orchestrator runs the gates and the publish itself, not `handover.py`; this step and step 8 are for a session.
   - On failure, fix it and run once more with the full error output in front of you.
   - A second failure goes to the Build manager with both error outputs, who decides or convenes the Board (see
     `.specs/kit/docs/review-loop.md`; the deep fix round is for review blockers a retry left).
5. Review the diff yourself: does it do only what the task says, and does every changed behaviour trace to a REQ?
6. Tick `- [x]` only when code and tests are in and the gate is green. Update `▶ Resume here`.
7. If the task changed an interface, config, schema or dependency, do the matching part of `sync.md` now, in the
   same commit.
8. Open the task PR from `<prefix>/<story>/task-<n>` into `<prefix>/<story>/integration`, its body started from
   `python3 .specs/kit/scripts/pr_body.py skeleton` and written summary first as the template in `final-pr.md`
   section 1 shows. Before the handover comment run `python3 .specs/kit/scripts/handover.py --pr <n> --repo
   <owner/name> --task <feature>/<n>`: tick, push, evidence, hygiene and the body check in one go. The body holds: "In one line", "For you", a before and after table, "See it
   in action" (an image or a link, or an Evidence section) and "Not in this PR" ("None", never `n/a`), then the two fill
   marker lines from section 7, above any footer. After the review, write the Gates block and the reviewer's file
   (its `VERDICT:` line and `- gates at <sha>: rc <n> (run by <who>)`) in with `pr_body.py fill`. It merges at the bar
   through `python3 .specs/kit/scripts/merge_bar.py <pr> --repo <owner/name>`, run from a clone of the base: provenance
   PASS at the head, `pr_body.py check` clean, then a merge on that head sha. Never an agent checking by hand. The repo
   must allow merge commits. Exit 1 means refused, nothing merged; exit 3 means merged with this landing's
   leftovers (or an audit step that could not run): never retry it, clear what it printed, and run `merge_bar.py --audit
   --repo <owner/name>` before the next merge. `audit (not this landing)` lines go to their owner and do not stop the line.
   A project without a board adds `--skip-track` to both commands, or every landing exits 3 on the board check; one
   with a board config outside the default passes `--config <file>`.
9. If this was the last task, run the close-out in `.specs/kit/playbooks/sync.md` before you say the feature is finished.

Never tick a task because the code "looks right". Never commit on behalf of the user unless they asked you to.
