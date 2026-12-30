# Playbook: final PR

Owner: Organizer

Open the one PR that brings a finished story from its integration branch into the default branch. It is written for the customer
first. **Run on:** a deep model. Only the maintainer merges it, with a **merge commit, not a squash**, so the task history survives.
Roles: [`../roles/README.md`](../roles/README.md). A factory story's integration branch, the head of this PR, is `orch/<feature>/integration`;
the kit's auto-merge job never runs for a head ending in `/integration`.

1. **Check the story is done.** Every task PR is merged into the integration branch, the epic's end state is met, and the gates pass
   at the integration branch's head, run as `python3 .specs/kit/scripts/gates.py --specs .specs --head <sha> --base
   origin/<default>`. The story has one follow-up issue: a specter-run files it at close and names it in section 6; by
   hand, `python3 .specs/kit/scripts/inspection.py follow-up --repo <owner/name> --integration <branch> --feature <feature>
   --requirements .specs/features/<feature>/requirements.md` prints it (the merged task PRs' advisories and the Out of
   scope; with no integration branch, `--integration <default> --pr <n>,<n>` names the task PRs) and `track.py file`
   files it.
2. **Start from the draft** of section 1 that [`goal.md`](goal.md) wrote first (or from `pr_body.py skeleton`), and
   update it to what was built. Section 1
   holds the five parts the merge bar's check reads: "In one line", "For you", a before and after table, "See it in
   action" and "Not in this PR". A part with no text fails, and `n/a` counts as no text: write "None".
3. **Fill the template below.** Every claim links to its evidence: a task PR, a decision record, a gate output. Keep the two
   fill marker lines of section 7 as they are, above any footer. Then run
   `python3 .specs/kit/scripts/pr_body.py check --pr <n> --repo <owner/name>`: before the review only `review:` findings may
   remain. The task PRs ran `handover.py`; run it here too when you push the body's evidence, with
   `--task <feature>/<n>` naming the story-PR task in `tasks.md`.
4. **Put the trust layer first.** Any planned trust-layer change goes first under "Where to look", with why it matters. No trust-layer
   change reaches the default branch without the maintainer's merge.
5. **Run the final review** at the head ([`review-loop.md`](../docs/review-loop.md)). The reviewer's file holds the
   `VERDICT:` line, `- reviewed at: <full sha>` and `- gates at <sha>: rc <n> (run by <who>)`. Write both blocks in with
   `python3 .specs/kit/scripts/pr_body.py fill --pr <n> --repo <owner/name> --gates <gates file> --review <review file>`,
   which replaces everything between the fill markers, then run the check again: it exits 0. The body check no longer binds the
   review to the head, so before the maintainer merges, run `python3 .specs/kit/scripts/provenance.py <n> --repo
   <owner/name>` on the story PR: it checks the head is the reviewed commit (or that plus clean merges of the base) and
   that the Gates passed there. When the story holds a planned trust-layer change, the final review is deep and adversarial.
6. **Open the PR**, then stop. The maintainer reads it, may ask for changes, and merges it. Never merge it yourself.
7. **After the merge,** the maintainer deletes the integration branch, and `orch/<feature>/spec` when a spec PR made one; close the
   epic and hold the story retro ([`retro.md`](retro.md)).

## Template

```
## 1. What it does and for whom
**In one line:** <the change a user will see, in one plain sentence>

- **For you:** <what the maintainer can now do, or must decide>

| Area | Before | After |
|---|---|---|
| <area> | <how it works on the default branch today> | <how it works after this PR> |

**See it in action:** <a screenshot, a recording or a run link, and the command that shows it>

**Not in this PR:** <what a reader might expect that is left out, or None>

## 2. Goal and end state
- <end-state point>: <evidence: a link, a command and its output>

## 3. What changed, wave by wave
- Wave 1: <task title> (#<PR>), <task title> (#<PR>)
- Wave 2: ...

## 4. Decisions taken along the way
- <decision>: <link to its record>

## 5. Where to look
1. <place, planned trust-layer changes always first>: <why it deserves your attention>
2. <place>: <why>
3. <place>: <why>

## 6. Risks and known limits
- shortcut: <the limit>, <the trigger to upgrade>
- follow-up: <the story's follow-up issue, or none>

## 7. Evidence, gates and review
### Evidence
<screenshots, transcripts and repro commands the reviewer verifies>

<!-- pr_body:fill -->
### Gates
<the gates.py block at the head; pr_body.py fill writes everything between the two marker lines>

### Review
VERDICT: CLEAN
- reviewed at: <full sha>
- gates at <sha>: rc <n> (run by <who>)
<the rest of the fresh-context review at the head>
<!-- /pr_body:fill -->

## 8. Cost and wall time
<cost of the story's runs, hours from goal approval to this PR>
```

## Until the code lands

`orchestrator/organize.py` (in the specter repo, not installed) opens the story PR as a draft and fills sections 3 and 4 from the tracker, 6 from the diff and the story's follow-up issue, and 8 from the local journals once every task but the
story-PR task is merged. The session acting in the Organizer seat writes the rest by hand (section 2, section 5 "Where to look", section 7 with its `### Gates` and
`### Review` blocks, and section 1 when the spec PR gave none), marks the PR ready and runs steps 5 and 6. With `organize.final` in the factory's config, code does that too: it proves the story on the running app, reviews it whole, writes those
sections, marks the PR ready and tells the maintainer on the card. Code never merges it or pushes to the default branch.
