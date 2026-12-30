# Playbook: organize

Owner: Organizer

Keep the line fed and moving toward the approved goal, so the maintainer gets finished stories, not status questions.
**Run on:** a deep model. The Organizer never edits code and never changes the goal. Roles: [`../roles/README.md`](../roles/README.md).

1. **Order the stories.** Take the approved epics and put them in the order that delivers the most for the budget. A new story
   starts only when the maintainer says so ([`goal.md`](goal.md)).
2. **Plan the waves.** Within a story, group tasks into waves by their `after:` links. Put two tasks in one wave only when their
   `Touches` are disjoint files. Record the waves in the epic's waves table.
3. **Respect the current limits** of the orchestrator today. It runs one task at a time by default; with `max_agents` (up
   to 3) a wave's ready tasks whose `Touches` are disjoint run at once, as many as the Docker VM's memory holds:
   - per feature, tasks run as one batch at a time;
   - one batch per repo;
   - the bar merges one task PR at a time, in task order; one built on an older tip has its merge onto the current tip gated first.
   Treat these as limits of today's code, not of the design: when they lift, widen the waves, and say so on the epic.
4. **Keep the line fed.** The next ready task is always waiting for a free Builder. When a task blocks, the station stops its own item
   ([`escalate.md`](escalate.md)); you reorder so the rest of the line keeps running.
5. **Schedule follow-ups.** One that fits the story's scope goes into a later wave. One outside it goes on the candidate list the
   Planner brings to the next goal brainstorm.
6. **Run the retros and the inspection on schedule.** After each wave, a wave retro ([`retro.md`](retro.md)). After the story, the
   story retro. Periodically, the gate inspection ([`gate-inspection.md`](gate-inspection.md)). Each action becomes an issue with one owner.
7. **Update the scoreboard** from the tracker after every story:

   | Measure | Where it comes from |
   |---|---|
   | Lead time, goal approval to final PR | the epic's approval comment and the final PR's open time |
   | Maintainer touches per story | the maintainer's comments, approvals and merges on the epic and its PRs |
   | Escalations per rung | the decision records ([`escalate.md`](escalate.md)), counted by the rung that decided |
   | Rework rounds | fix rounds per task PR |
   | Cost per story | the cost lines of the task runs, summed |
   | Gate cost | the time and cost of a gate run, from the gate inspection |

8. **Write the final PR** when the last wave merges: [`final-pr.md`](final-pr.md).

## Until the code lands

Code covers part of this playbook. `orchestrator/organize.py` (in the specter repo, not installed) carries one card at a time, the one the maintainer labelled
`specter:pick`: the spec station writes the spec PR, the maintainer merges it (approve), sends it back with a "Request changes" review (a revision on the same PR, at most two) or closes it (stop), each task runs and its PR is merged into
`orch/<feature>/integration` at the bar, and a draft story PR is opened and filled (sections 3, 4, 6 and the cost) with the
retro numbers posted as one comment. Story start and story end are the operations seat's, in code too: a floor preflight on
every call, a card or spec naming only guarded paths refused before any spend, and at story end the ended runs cleaned up and
one digest comment posted (on `organize.status_issue` when set, else on the card); routed halts as before. It stops there: the session acting in the seat runs the final review and marks the PR ready (with `organize.final`, code does), and the
maintainer merges it. `tests/live/factory/line.py` (also in the specter repo, not installed)
is the driver; the session or the maintainer starts it at each wait point (the pick, the spec merge, a cleared hold).

Still by hand, by the session acting in the seat, who logs every step-in on the epic: steps 1 and 2 (the order and the waves
table), 5 to 7 (follow-ups, the retros and the inspection, the scoreboard) and the rest of the final PR ([`final-pr.md`](final-pr.md)).
Code runs tasks one at a time and never starts a story without a pick, so the limits in step 3 still hold.
