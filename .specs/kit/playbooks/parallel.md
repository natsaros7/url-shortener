# Playbook: parallel dispatch

Owner: Build manager

The factory does the batch part in code (`orchestrator/batch.py` and `orchestrator/batch_run.py`, in the specter repo, not installed): ready tasks whose Touches do not overlap run at once, each on its own clone of the sandbox, and their PRs merge in task order after the order gate (v490). A session acting in the Build manager's seat follows this playbook for the rest.

Run several agents on one feature without them trampling each other. **Run on:** the Build manager (dispatcher) only; Builders
follow `next-task.md`. Each rule exists because skipping it cost a session; see `.specs/steering/lessons.md`.

## Before a batch

1. **Size.** At most 3 agents per batch. Group tasks by the functions and files they touch, so one batch never has two
   workers in the same code. Tasks that touch the same function go in different batches.
2. **Worktrees.** Give each worker its own `git worktree`; never share a checkout (see "Running parallel workers
   safely" in `.specs/kit/docs/review-loop.md`). Put scratch clones under `$HOME`, not `/tmp`: a container runtime
   may share only `$HOME`.
3. **Base check.** A worktree can start on the default branch, not on the integration branch tip. The worker's first step is
   `git log -1 --format=%H` and, if it differs from the sha you name, `git reset --hard <sha>`.
4. **No bytecode, unique temp files.** Set `PYTHONDONTWRITEBYTECODE=1`. Every temp file comes from `mktemp`; never
   write a fixed name in a shared `$TMPDIR`.
5. **Claim.** Each worker comments on its issue that it took the task.

## While it runs

- **Red first.** The worker writes the failing test, then the fix. It runs the full selftest once, at the end, not
  after every edit.
- **No polling loops.** Nobody writes `until …; sleep`. The dispatcher is notified when a worker finishes; it does
  not poll. A waiting agent does other work or stops.
- **Gate output goes to a file** from `mktemp`. Read the `rc` lines, never judge a gate through `| tail`.

## Landing

1. Land each worker's commit on one batch branch cut from the story's integration branch (`<prefix>/<story>/task-<n>`)
   with `git cherry-pick <sha>`, and check its exit code. A conflict is resolved by hand, not skipped. Nobody
   cherry-picks onto the integration branch (`<prefix>/<story>/integration`) itself: the batch reaches it as one task PR,
   merged at the bar by the merge bar, `python3 .specs/kit/scripts/merge_bar.py <pr> --repo <owner/name>` from a clone
   of the base (the repo must allow merge commits), or by the Maintainer. Exit 3 means merged with this landing's leftovers: never
   retry it, clear what it printed, and run `merge_bar.py --audit --repo <owner/name>` before the next merge;
   `audit (not this landing)` lines go to their owner and do not stop the line. Without a board, add
   `--skip-track` to both; with a board config elsewhere, `--config <file>`.
2. After each landing, count the task lines in `tasks.md`: a conflict can drop one.
3. Run the project's Gates (in a container where scanners slow the host) once on the batch tip, the PR head the bar
   reads, not per worker. Read each gate's `rc`.
4. Close the issues (`Closes #n` in the commit) and update the `▶ Resume here` block with what landed and what is next.
5. **Clean up the worktrees.** Once a worker's commit has landed or its task is dropped: `git worktree remove <dir>`,
   delete the parent folder if it is now empty, then `git worktree prune`. Use `-f -f` only after checking nothing in it
   is worth keeping (`git status`, unpushed commits). Keep a worktree only while the Maintainer still needs it, such as a
   hard-stopped task's evidence, and say so on the board. The bar deletes the merged branch after its worktree checks
   (and retargets any PR stacked on it first). It keeps the branch, remote and local, when someone pushed to it after
   the merge, and it keeps a local branch that a stacked branch still needs for `git rebase --onto`; the audit lists
   that one once nothing keeps it. Delete a branch by hand only after the same checks: no worktree on it, no open PR on
   it, and no unpushed commits.

## Stopping

- At the end of each batch and at session start, list running processes from earlier work (leftover selftests, polling
  loops, agents from another session) and stop them.
- Kill by PID, never by a pattern: a pattern your own command contains matches that command too.
- At the end of a session, `git worktree list` shows only worktrees still in use, and no empty `*-wt*` or `worktrees/`
  folder is left behind.

## Changing this file

This file and `lessons.md` are trust-layer files. A planned change is built by hand on deep, never by the factory, inspected deep
and adversarially, recorded by the Board, and named first in the final PR's "Where to look". An unplanned one is a tripwire:
a hard stop for that task, to the Maintainer.
