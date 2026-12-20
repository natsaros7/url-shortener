# Steering — Code standards

Index only. The linked sources are authoritative; don't restate them here.

| Topic | Source |
|---|---|
| Gates (project) | `CLAUDE.md:5-12` (`## Gates`); run here as spec-rules §7 |
| Formatting | `.editorconfig:1-15` |
| Compiler warnings, Java and Maven floor, dependency convergence, no SNAPSHOT deps | `pom.xml:77-84`, `pom.xml:176-201` |
| Package layout per service, transaction boundary, constructor injection, records, `final` locals | `docs/superpowers/specs/2026-12-02-url-shortener-design.md:94-109` |
| Architecture rules (enforced) | `services/link-service/src/test/java/org/poc/urlshortener/link/ArchitectureTest.java:20-53`, `services/link-service/src/test/resources/archunit.properties:1` |
| Tests: TDD, `should_doX_when_Y`, `*Test` in surefire and `*IT` in failsafe, Testcontainers (no H2), jqwik property tests, no check that cannot fail | `docs/superpowers/specs/2026-12-02-url-shortener-design.md:168-175`, `pom.xml:86-115` |
| Coverage threshold | JaCoCo line ≥ 85% per module, unit + IT: `pom.xml:153-172` |
| CI gate | `.github/workflows/ci.yml:28-29` |
| Known limits taken on purpose | `shortcut: <limit>, <upgrade trigger>` comments, e.g. `services/link-service/src/main/java/org/poc/urlshortener/link/domain/TargetUrl.java:34` |
| Commits | Conventional Commits with a scope (release-please derives versions from them): `release-please-config.json:1-11` |
| Ops conventions (logs, health, compose, Dockerfile) | `docs/superpowers/specs/2026-12-02-url-shortener-design.md:185-193` |
