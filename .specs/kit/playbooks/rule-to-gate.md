# Playbook: rule to gate

Owner: Organizer
**When:** a problem recurs (twice, or once if it was severe).
**Run on:** deep. **Gate:** the new check has a test that fails without it, and the gate's record is filled in.

A reminder in prose fails the same way each time: someone forgets. Turn the rule into a deterministic, scripted check
that fails the build, so the mistake cannot pass quietly (poka-yoke: make the error impossible, not discouraged).

## Steps

1. **Name the incident.** The ticket or PR where the problem happened, and the cost it caused. A lesson with no incident
   behind it stays a working rule.
2. **Write the check as a script**, not a prompt. It reads files or command output and exits 0 or non-zero with one
   line saying what to fix. If it needs judgement, it is not a gate yet: narrow it until a script can decide.
3. **Write its test first.** The test feeds the check the bad input and expects a failure, then the good input and
   expects a pass. A check whose test passes without the check is not a check.
4. **Record the gate** (one entry in the project's gate record, next to the gate table):

   | Field | Content |
   |---|---|
   | Incident | The ticket it came from and what went wrong |
   | Cost | Wall time added to a run, false positives so far |
   | Value | True catches so far, each with its ticket |

5. **Wire it in** where the failure should surface (the gate runner, the pre-push hook, the merge bar `merge_bar.py`) and
   delete the working rule it replaces, with a pointer to the gate.

## Who decides

| Change | Who |
|---|---|
| Add a check that only reports (no block) | the Organizer |
| A check that blocks, or tightens an existing gate | the Board, via the retro or the gate inspection; planned, by hand on deep (decision A) |
| Loosening or retiring a gate | not here: see [`gate-inspection.md`](gate-inspection.md) |

Gates and rules live in guarded paths, so a change to them follows decision A: planned, built by hand on deep, never by the
factory, and it reaches the default branch only in a PR the maintainer merges. The Board decides and records a tightening; for
loosening, restructuring or retiring, the Board proposes and the maintainer merges.

**Until the code lands:** the session acting as organizer runs this playbook by hand; there is no schedule or data yet.

## Keep it cheap

A gate costs every run, forever. Prefer the smallest check that catches the incident. When its false positives pass
its budget, the gate inspection decides whether to keep, loosen, merge or retire it.
