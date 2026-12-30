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
   1. Write the question file: a plain title line; what must be decided, why now, what is at stake, and the evidence; 2 or 3 options as
      `A.` to `C.` lines with their cost and risk (`(one-way)` for a one-way door, `(maintainer)` when only a person can carry it out);
      `Recommended: <letter>`.
   2. `python3 .specs/kit/scripts/convene.py brief --question <file> --out <dir>` writes one brief per lens (planner, build, inspection,
      operations, maintainer). Give each to one fresh deep agent; each writes its vote and why where its brief says.
   3. `python3 .specs/kit/scripts/convene.py call --question <file> --answers <dir>` counts them. 4 of 5 for one option is **the call**,
      with each dissent written down: disagree and commit.
   4. Anything less, or one lens voting `maintainer` for a goal change or a reserved item, prints the escalation to the maintainer with
      the options ranked by votes. Paste the output as it is.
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

The manager seats have code for routed halts, and the Board meets in code on a seat's written question. The operations manager also has story start and
story end in code (`orchestrator/organize.py`, in the specter repo, not installed: the floor preflight, the card and spec
guards, cleanup and the digest); routed halts as before. In a specter-run with the platform on and the container
runtime, after the claim and with nothing pushed, the build, inspection or operations manager seat answers a halt of its own rung: one
dispatch on `runners.planner`, which ends in `release`, `board` or `maintainer` and a decision record. A `release` (two-way door only) posts
the record on the plan issue, once per task: the build manager's record reaches the next run's builder, fix, pass-list and
inspector agents, checked against its digest, and another seat's next run starts fresh; a second halt goes to the Board. A `maintainer` call
posts held. A `board` call in a task run with a `## Question for the Board` convenes the five lenses, one dispatch each on
`runners.planner`, once per task until a maintainer reset: a 4-of-5 call is posted on the plan issue with the meeting's USD and seconds
and releases the task; the next run checks the record against its digest, gives it to the builder, fix, pass-list and inspector agents,
and sends any halt of its own to the maintainer. A split, a `maintainer` vote or a `(maintainer)` option goes to the maintainer with the options ranked; a
meeting that does not finish holds at the Board and says why. A `board` call with no question, or from a story stage, posts held at the
Board. A task's `decision` halt starts at the build manager unless its cause is environment, an impossible task or a factory defect; a
story's stays at the Board. A tripwire and a `guarded-task` never reach a seat, and any other failure holds the item at its own rung. A seat that changes
something outside its outbox sends it to the maintainer. Every stop names its cause (factory defect, environment, spec, correct stop or
impossible task), read from the code path that stopped. A factory defect never reaches a seat, since no seat can fix the factory: it is held
and filed as a bot issue titled `factory defect: ...`, labelled `specter:follow-up` when a task PR already carries the hold. A story hold at a
manager rung reaches its seat the same way, once per stage: a `release` reruns that stage, a second hold of it goes to the Board. Everywhere
else the session acting in a seat follows this playbook and logs every step-in; for a Board-rung hold, it runs `convene.py` (step 4).
