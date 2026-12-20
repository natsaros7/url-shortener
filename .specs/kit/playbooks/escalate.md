# Playbook: escalate

Owner: Build manager

Stop one item, get it decided at the right rung, and write the decision down. The Build manager owns this playbook; any other manager,
and the Organizer, runs it for its own station. **Run on:** a deep model. Who decides what: [`../roles/README.md`](../roles/README.md#decision-rights).

1. **Pull the andon cord.** A station that hits a problem stops its own item, never the line. Say what stopped and why in one comment on
   the task ticket, then call your manager.
2. **Find the rung.** Use the decision-rights table (linked above), not a copy of it:
   - the station manager decides a two-way door inside the approved design, a spent dispatch budget among them;
   - the Board decides a design change, an overrun of the story's cost budget, or a planned trust-layer change (an unplanned one is a tripwire,
     step 3: straight to the maintainer);
   - the maintainer decides a change of goal, anything on the reserved list, and a split Board.
3. **Hard stops.** A tripwire (a guarded path changed that no task planned) or a `guarded-task` stops that task and goes to the maintainer
   at once. No manager and no Board meeting can release it. A planned trust-layer change is different: the Board records it
   (decision A in the operating model), and it is built by hand on deep, inspected deep and adversarially, and listed first under
   "Where to look" in the final PR.
4. **Hold a board meeting** when the call is the Board's ([`../roles/board.md`](../roles/board.md)):
   1. Write the question in a few lines: what must be decided, why now, what is at stake.
   2. Give it to one fresh deep agent per lens (Planner, build, inspection, operations, maintainer's view). Each answers with evidence.
   3. Return **one call**. Disagree and commit: a lens that disagrees records why, and the line goes on.
   4. Only if the lenses are split, return up to 3 options with a recommendation, to the maintainer.
5. **Write the decision record** on the ticket (template below) the moment the call is made. A decision with no record did not happen.
6. **Release the item.** The station resumes its own item. The Organizer counts the escalation by rung ([`organize.md`](organize.md)).

## Decision record

```
Decision: <short title>
Decided by: <role, and the rung>
Question: <what had to be decided>
Options weighed: <each option, with its pros, cons and ops impact>
The call: <the option chosen>
Why: <the reason, and which lens disagreed, if any>
Door: <one-way | two-way>
```

## Escalation to the maintainer

```
Context: <the story, the task, what stopped, in three lines>
What was considered: <what the manager and the Board weighed, and why it was not enough>
Proposals (up to 3):
  1. <proposal, with its cost and risk>
  2. <proposal>
  3. <proposal>
Recommendation: <which one, and why>
Needed by: <when the line runs dry>
```

## Until the code lands

The on-demand Board is empty, and the manager seats have code for routed halts. The operations manager also has story start and
story end in code (`orchestrator/organize.py`, in the specter repo, not installed: the floor preflight, the card and spec
guards, cleanup and the digest); routed halts as before. In a specter-run with the platform on and the container
runtime, after the claim and with nothing pushed, the build, inspection or operations manager seat answers a halt of its own rung: one
dispatch on `runners.planner`, which ends in `release`, `board` or `maintainer` and a decision record. A `release` (two-way door only) posts
the record on the plan issue and lets the next run start fresh, once per task; a second halt goes to the Board. `board` and `maintainer`
calls post held. A tripwire and a `guarded-task` never reach a seat, and any other failure holds the item at its own rung. A seat that changes
something outside its outbox sends it to the maintainer. Every stop names its cause (factory defect, environment, spec, correct stop or
impossible task), read from the code path that stopped. A factory defect never reaches a seat, since no seat can fix the factory: it is held
and filed as a bot issue titled `factory defect: ...`, labelled `specter:follow-up` when a task PR already carries the hold. A story hold at a
manager rung reaches its seat the same way, once per stage: a `release` reruns that stage, a second hold of it goes to the Board. Everywhere
else, and for the Board, the session acting in a seat follows this playbook, convenes the lenses by hand, and logs every step-in. A later story (#371),
"the on-demand board", convenes the Board in code.
