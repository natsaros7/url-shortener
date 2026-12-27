# Pass-list: task 10, Expiry end to end (m5, T3), REQ-CACHE-03

1. `LinkApiIT` has a new test method named exactly `should_answer410_when_linkExpiresAfterFirstRedirect`. This is the name the spec gives for REQ-CACHE-03's end-to-end proof. [REQ-CACHE-03]
2. The test creates the link through the real create endpoint, with `expiresAt` about 2 s after the current instant. The value is an `Instant` serialised the same way the existing `LinkApiIT` create cases do it. The create call is asserted to succeed (same status as the existing create cases). [REQ-CACHE-03]
3. The first `GET /{code}` is asserted to return 302 with the `Location` of the created target. It runs before `expiresAt`, so the cache is warm for the second request. [REQ-CACHE-03]
4. The test then waits until `expiresAt` has passed and asserts that `GET /{code}` returns 410 with the body text "Link expired" (REQ-LINK-12). The wait is bounded: Awaitility with an `atMost` limit, or a sleep computed from `expiresAt`. It is not an unbounded loop. [REQ-CACHE-03]
5. The test uses the real application context and the Testcontainers Redis from `TestcontainersConfiguration`. It does not replace `LinkCache`, the repository, or the `Clock` with a fake or stub. This makes the 410 come from the cache-hit path on the service clock. [REQ-CACHE-03]
6. The new test code uses `Instant` and `Duration` only. It has no `LocalDateTime`, no `ZoneId.systemDefault()`, and no default-zone formatting, so its result does not depend on `TZ`. [REQ-CACHE-03]
7. The diff is limited to `LinkApiIT.java`, plus the task checkbox in `tasks.md` if the builder ticks it. It changes no production code, no config, and no other test file. [REQ-CACHE-15]
8. No existing assertion in `LinkApiIT` is changed or removed. This includes the `/actuator/health` 200 assertion. [REQ-CACHE-15]
9. The gates S1 and G1 are green at the head, per the orchestrator's gates line. [REQ-CACHE-03]

Out of the diff and not checked here: the `TZ=Europe/Athens` G1 run. The task assigns it to the maintainer's session, after the PR opens, and it is recorded in the PR. It cannot be decided from the diff or the gates.
