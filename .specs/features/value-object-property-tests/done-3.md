# Pass-list: Task 3, Spec sync (value-object-property-tests)

Scope: `.specs/domains/link-service/design.md`, the `Tests:` sentence in the Stack paragraph. Gate: S1. REQ: [REQ-PROP-07].

1. **Only the allowed file changes.** The task's diff touches `.specs/domains/link-service/design.md` and no other file. In particular, nothing under `src/main`, no test file, no `requirements.md` and no file under `edge/`, `releases/`, `scripts/` or `.github/` appears in it. [REQ-PROP-07]

2. **The change is confined to the `Tests:` sentence.** The hunks in `design.md` fall inside the Stack paragraph's `Tests:` sentence. No other paragraph, heading, table or line of the file changes. [REQ-PROP-07]

3. **The sentence names the property-tested rules.** The new `Tests:` sentence says that jqwik covers all three of these:
   - the base62 round trip;
   - the alias rule of `ShortCode`;
   - the URL-length rule of `TargetUrl`.

   [REQ-PROP-07]

4. **The sentence keeps what was already true.** Any existing mention of the example-based tests (JUnit and the hand-picked cases) is still there. The new wording only adds the property coverage. [REQ-PROP-07]

5. **The sentence does not overclaim.** It does not say that `ShortCode.generated`, the URL scheme, the host rules or the own-host rules are property-tested, because the spec lists those as out of scope. It does not claim a mutation run or a Maven run on the factory box. [REQ-PROP-07]

6. **Existing citations and requirement IDs in the file are intact.** No existing `[REQ-…]` tag, link or `path:line` citation in `design.md` is removed or altered. Any new `[REQ-…]` tag in the sentence resolves to an existing ID, and `python3 .specs/kit/scripts/spec_lint.py --cites` exits 0, as the S1 gate shows. [REQ-PROP-07]

7. **S1 is green at the head.** The gates line for the head shows `rc 0` for S1. The task's Acceptance also requires this. [REQ-PROP-07]

8. **The predecessor work is unchanged.** The diff for this task does not alter the files from tasks 1 and 2 (`ShortCodeTest.java`, `TargetUrlTest.java`). The sentence describes properties that exist at the base of this task. [REQ-PROP-07]
