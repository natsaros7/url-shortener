---
name: spec-first
description: Spec-first workflow router: set up .specs/, agree a goal, spec a change, run the next task, run a batch, escalate, sync, retro, the final PR. Use for "set up specs", "spec this", "next task", "sync specs", "retro".
---

# spec-first

Kit source: `https://github.com/natsaros7/specter`

Pick the mode from the request, then follow the playbook **exactly**. The playbooks are the source of truth; this skill only routes.

| Request | Playbook |
|---|---|
| "install spec-first here", with no `.specs/kit/` yet | `https://github.com/natsaros7/specter/blob/main/GO.md` (assess → install on yes → setup) |
| "set up / bootstrap specs", or setup still incomplete | `.specs/kit/playbooks/setup.md` |
| "spec this / new feature" | `.specs/kit/playbooks/new-feature.md` |
| "next task / continue <feature>" | `.specs/kit/playbooks/next-task.md` |
| "sync specs / <feature> landed" | `.specs/kit/playbooks/sync.md` |
| "refresh / re-ground specs" | `.specs/kit/playbooks/refresh.md` |
| "run agents in parallel / dispatch a batch" | `.specs/kit/playbooks/parallel.md` |
| "new goal / epic / what should we build" | `.specs/kit/playbooks/goal.md` |
| "order the work / plan the waves" | `.specs/kit/playbooks/organize.md` |
| "a task is stuck / escalate" | `.specs/kit/playbooks/escalate.md` |
| "open the story PR / story done" | `.specs/kit/playbooks/final-pr.md` |
| "retro / wave or story ended" | `.specs/kit/playbooks/retro.md` |
| "this keeps happening / make it a gate" | `.specs/kit/playbooks/rule-to-gate.md` |
| "inspect the gates / prune the rules" | `.specs/kit/playbooks/gate-inspection.md` |
| "lint specs" | `python3 .specs/kit/scripts/spec_lint.py` |

- If your tool has a question UI, use it for the interview questions; otherwise ask in chat.
- If your tool has sub-agents or model profiles, run each step in the role from `.specs/kit/roles/` (planner for goals,
  setup, refresh and specs; builder for tasks; inspector for diffs). A playbook's `Owner:` line names the role
  accountable for it, not the one that does each step.
