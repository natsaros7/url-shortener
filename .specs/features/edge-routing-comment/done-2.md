# Pass-list: Task 2, Spec sync: close drift D1

1. The diff touches only `.specs/system/data-flows.md` and `.specs/domains/edge/design.md`. It changes no other file, and in particular none of `edge/nginx.conf`, `releases/2026.12.1/nginx.conf` or `.specs/steering/project-profile.md`. [REQ-ERC-03]
2. In `.specs/system/data-flows.md`, the Drift Register row D1 now has **RESOLVED 2026-12-27** in its Drift cell. [REQ-ERC-03]
3. The D1 row is still in the Drift Register. It is not deleted, and the IDs and order of the other rows are unchanged. [REQ-ERC-03]
4. The diff of `data-flows.md` changes only the D1 row. No other drift row and no other section is modified. [REQ-ERC-03]
5. In `.specs/domains/edge/design.md`, the D1 bullet in the local Drift register section is removed. That is the bullet that says the header comment claims only `/api/` and short-code paths. The diff shows no other bullet or section removed or reworded. [REQ-ERC-03]
6. After the removal, the local Drift register section in `edge/design.md` is still well-formed. If D1 was its only entry, the section either carries an explicit "none" line or is removed in a way that leaves no dangling heading or broken reference, and `spec_lint.py` still passes. [REQ-ERC-03]
7. No references to D1 are left dangling. Any link or mention of the removed edge-design bullet resolves, and the `data-flows.md` D1 row stays the single record of the drift. [REQ-ERC-03]
8. The wording the diff adds matches the design. It says the drift is resolved and, where it explains, that the comment now matches the routing (REQ-EDGE-02 and REQ-EDGE-03). It does not claim any routing change. [REQ-ERC-03]
9. The date written is exactly 2026-12-27, in the same format as the register's other dated entries. [REQ-ERC-03]
10. Gates: `python3 .specs/kit/scripts/spec_lint.py` exits 0, as part of the spec check in the gates line for the head. [REQ-ERC-03]
11. Scope: the diff has no edits to `.specs/features/edge-routing-comment/*`, the kit, or other domain specs. Ticking the task box in `tasks.md` is the only tolerated change outside the two named files, and only if the factory's process does that. [REQ-ERC-03]
