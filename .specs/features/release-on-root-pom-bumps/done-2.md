# Pass-list: Task 2 — Maven bumps commit as fix(deps)

1. The diff of `.github/dependabot.yml` adds a `commit-message` block to the entry whose `package-ecosystem` is `maven` (directory `/`). [REQ-RRB-03]
2. That `commit-message` block contains `prefix: "fix"`. [REQ-RRB-03]
3. That `commit-message` block contains `include: "scope"`. Together with check 2, Dependabot Maven bumps commit as `fix(deps): …`. [REQ-RRB-03]
4. The block sits inside the maven entry only, at that entry's key level. It is valid YAML, and no key is duplicated or moved into another entry. [REQ-RRB-03]
5. The `github-actions`, `docker` and `docker-compose` entries are unchanged in the diff. [REQ-RRB-03] [REQ-RRB-04]
6. The other keys of the maven entry (`directory`, `schedule`, groups and the like) are unchanged. The diff adds lines and removes none from that entry. [REQ-RRB-03]
7. The diff touches only `.github/dependabot.yml`. It leaves `release-please-config.json`, `.release-please-manifest.json`, `.github/workflows/`, every `pom.xml` and `ArchitectureTest.java` unchanged, and adds no script. Task 1's files are already merged and stay as they are. [REQ-RRB-04]
8. The diff makes no spec edits (`.specs/system/data-flows.md`, `.specs/domains/releases/*`). Those belong to Task 3. [REQ-RRB-04]
9. The gates line shows G1 green at the head (`- gates at <sha>: rc 0 (run by …)`). [REQ-RRB-03] [REQ-RRB-04]
