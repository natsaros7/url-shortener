# URL shortener, stage v1: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship stage v1. link-service alone shortens and redirects behind an nginx edge, released by release-please as an image, pinned in the first train and load-tested for a baseline.

**Architecture:** This is a Maven monorepo. A parent pom with a fixed version holds the services, and each service carries its own version. link-service is hexagonal: `domain` (no framework), `application` (use cases and ports), `adapter/in/web` and `adapter/out/persistence` (JDBC). The edge (nginx) and Postgres run in docker compose. A train is a folder under `releases/` that pins image versions and holds a copy of the compose file.

**Tech Stack:** Java 25, Spring Boot 4.1.1, Maven wrapper, PostgreSQL 18, Flyway, Spring `JdbcClient`, Testcontainers, ArchUnit, JaCoCo, nginx, k6, GitHub Actions, release-please, GHCR.

**Spec:** `docs/superpowers/specs/2026-12-02-url-shortener-design.md`. Practices reference (private, outside the repo): `~/Developer/projects/pocs/PRACTICES.md`. Template to copy build, CI and container files from: `~/Developer/projects/pocs/orderplacementwithqueue` (called TEMPLATE below).

**Deviations from the spec, decided while planning** (each gets an ADR in Task 10):
1. **No `contracts` module in v1.** No v1 service publishes or consumes an event, so `contracts/`, `install-contracts.sh`, `contracts-bump.yml` and gate G2 move to the v3 plan, where they first have a consumer. The Enforcer `requireReleaseDeps` rule ships now.
2. **Persistence uses `JdbcClient` with `INSERT … ON CONFLICT (short_code) DO NOTHING`, not JPA.** In Postgres a failed insert aborts the transaction, which would break the spec's retry on a code collision. With no JPA there is no entity layer and no `open-in-view` concern. JPA's `save()` would also merge (overwrite) on an assigned key. This choice is for link-service only (one immutable row, key we generate); every later service picks JPA or `JdbcClient` in its own plan by data shape.
3. **`GET /internal/links/{code}` moves to v3**, together with its only caller (redirect-service).
4. **The image push and train job run inside the release-please workflow.** Tags and releases created with `GITHUB_TOKEN` do not trigger other workflows.
5. **No tracing dependencies in v1.** There is no cross-service hop to trace yet. v1 keeps the `traceId`/`spanId` log pattern, and the v3 plan adds Micrometer + OpenTelemetry.

## Global Constraints

- Java 25 (`.sdkmanrc`: `java=25.0.4-tem`), Spring Boot parent `4.1.1`, `./mvnw` everywhere.
- groupId `org.poc.urlshortener`, base package `org.poc.urlshortener.link`. The parent artifact is `url-shortener-parent` with the fixed version `1` (never released). The service artifact is `link-service`.
- Test names follow `should_doX_when_Y`. Unit tests are `*Test` (surefire) and integration tests `*IT` (failsafe). Integration tests use real Postgres through Testcontainers, never H2. No test-level `@Transactional`.
- ArchUnit runs with `archRule.failOnEmptyShould=true`. JaCoCo has a line coverage floor of 85% per module, with unit and integration tests merged.
- Constructor injection only. Records for DTOs and value objects. `final` locals. `@ConfigurationProperties` records that fail fast.
- `TargetUrl`: http or https only, checked case-insensitively; at most 2,048 characters after trimming; its host must not equal the host of `app.public-base-url`, case-insensitively and ignoring the port.
- Generated `ShortCode`: base62 (`0-9A-Za-z`), 4–16 characters. Custom alias: `[A-Za-z0-9_-]`, 4–32 characters, not a reserved word (`api`, `internal`, `actuator`, `stats`, case-insensitive). Codes are case-sensitive.
- Aliases and generated codes share one namespace. Generation skips a taken code and retries, at most 5 attempts in total, then answers 503.
- Redirects are `302`. Unknown code → 404, expired → 410, invalid input → 400, alias taken → 409. Errors are `ProblemDetail`.
- `app.public-base-url` defaults to `http://localhost:8080`, the edge's address.
- Compose binds ports to `127.0.0.1` only, has healthchecks, memory limits, and credentials as `${VAR:-default}`. The whole stack stays under 4 GB.
- Images are named `ghcr.io/natsaros7/url-shortener-<svc>:<semver>` and are public. Tags are `<component>-v<semver>`. Tags and images are immutable.
- Conventional Commits with a component scope (`link-service`, `releases`, `build`); CI files use `ci(build)`. Every commit ends with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Local git identity: `natsaros@gmail.com`.
- No client-specific names, hosts, package roots or ticket ids anywhere in the repo.

## Review Focus

1. **Scheme and host case**: `HTTP://Example.com` is accepted and stored as given. `http://LOCALHOST:9999/x` is rejected as a link back to the shortener itself. *Tests in Task 2.*
2. **Expiry not in the future** (`expiresAt` ≤ now) → 400, not a link that is born expired. *Test in Task 4.*
3. **Malformed body** (invalid JSON, missing `url`, `url: ""`) → 400 ProblemDetail, never 500. *Tests in Task 5.*
4. **Odd redirect paths** (`/ab`, a 100-character code, `/%F0%9F%98%80`) → 404, never 500, and never a path match swallowing `/api/...` or `/actuator/...`. *Tests in Task 5.*
5. **A generated code taken by an alias** → generation skips it and still answers 201. Five collisions in a row → 503. *Tests in Task 4 (unit) and Task 3 (`insert` returns false on conflict, the transaction stays usable).*

---

### Task 1: Repo bootstrap, parent pom, link-service skeleton, guardrails

**Files:**
- Create from TEMPLATE (copy as-is): `.mvn/`, `mvnw`, `mvnw.cmd`, `.editorconfig`, `.gitattributes`, `.gitignore`, `.dockerignore`, `LICENSE`, `.sdkmanrc`
- Create: `pom.xml` (parent), `services/link-service/pom.xml`
- Create: `services/link-service/src/main/java/org/poc/urlshortener/link/LinkServiceApplication.java`
- Create: `services/link-service/src/main/resources/application.yml`
- Create: `services/link-service/src/test/java/org/poc/urlshortener/link/TestcontainersConfiguration.java`
- Create: `services/link-service/src/test/java/org/poc/urlshortener/link/LinkServiceApplicationIT.java`
- Create: `services/link-service/src/test/java/org/poc/urlshortener/link/ArchitectureTest.java`
- Create: `services/link-service/src/test/resources/archunit.properties`
- Create: `CLAUDE.md`, `.github/workflows/ci.yml`, `.github/dependabot.yml`

**Interfaces:**
- Produces: the module layout and package root used by every later task. `TestcontainersConfiguration` (a `@TestConfiguration` with a `@ServiceConnection PostgreSQLContainer("postgres:18")` bean), which every IT imports.

- [ ] **Step 1: Init the repo.** `git init -b main` in `~/Developer/projects/pocs/url-shortener` (the spec folder already exists there), then `git config user.email natsaros@gmail.com && git config user.name "Nikos Atsaros"`. Copy the TEMPLATE files listed above.
- [ ] **Step 2: Write the parent `pom.xml`.**
  - Base it on TEMPLATE `pom.xml`: Boot parent 4.1.1, `java.version` 25, the Flyway repository workaround, the surefire/failsafe/Mockito-agent/`-Xlint:all` configuration.
  - groupId and artifactId per Global Constraints, version `1`, module `services/link-service`.
  - Add to `<build><plugins>` (active for every module):
    - **maven-enforcer-plugin** with `requireJavaVersion [25,)`, `requireMavenVersion [3.9,)`, `dependencyConvergence`, and `requireReleaseDeps` with `failWhenParentIsSnapshot=false` and `onlyWhenRelease=false`.
    - **jacoco** with `prepare-agent`, `report` (verify), and a `check` execution (verify) on the rule `BUNDLE`/`LINE`/`COVEREDRATIO` minimum `0.85`. Surefire and failsafe both carry `@{argLine}` into the same `target/jacoco.exec`, so the check covers unit and integration tests merged.
    - **failsafe** `integration-test` + `verify` goals.
  - Manage the versions of `com.tngtech.archunit:archunit-junit5` (latest 1.4.x) and `net.jqwik:jqwik` (latest 1.9.x).
- [ ] **Step 3: Write `services/link-service/pom.xml`.**
  - Parent `url-shortener-parent:1` with `relativePath ../../pom.xml`, artifact `link-service`, version `0.0.0`.
  - Dependencies: `spring-boot-starter-webmvc`, `-validation`, `-actuator`, `-jdbc`, `-flyway`, `flyway-database-postgresql`, `postgresql` (runtime).
  - Test dependencies: `spring-boot-starter-test`, `spring-boot-testcontainers`, `org.testcontainers:testcontainers-postgresql`, `archunit-junit5`, `jqwik`.
  - Plugin `spring-boot-maven-plugin`.
- [ ] **Step 4: Write the failing tests.**
  - `LinkServiceApplicationIT.should_startAndReportUp_when_databaseIsAvailable`: `@SpringBootTest(webEnvironment = RANDOM_PORT)`, `@Import(TestcontainersConfiguration.class)`. `GET /actuator/health` → 200 with body `{"status":"UP"}`.
  - `ArchitectureTest` (`@AnalyzeClasses(packages = "org.poc.urlshortener.link", importOptions = DoNotIncludeTests.class)`) with these rules:
    - `domain_shouldNotDependOnFrameworks`: `..domain..` must not depend on `org.springframework..`, `jakarta.persistence..`, `org.apache.kafka..` or `java.sql..`.
    - `application_shouldNotDependOnAdapters`: `..application..` must not depend on `..adapter..`.
    - `adapters_shouldNotDependOnEachOther`: `..adapter.in..` ↔ `..adapter.out..`.
    - `noFieldInjection`: no field annotated `@Autowired`.
    - `noSystemOut`.
    - `noPackageCycles`: slices `org.poc.urlshortener.link.(*)..` free of cycles.
  - `ArchitectureTest.should_failRule_when_ruleMatchesNoClasses` (the vacuity probe): `noClasses().that().resideInAPackage("..doesnotexist..").should().accessClassesThat().resideInAPackage("..")` checked against the imported classes throws `AssertionError`.
  - `archunit.properties`: `archRule.failOnEmptyShould=true`.
- [ ] **Step 5: Run and confirm failure.** `./mvnw -B -ntp verify` → FAIL (`LinkServiceApplication` is missing; the domain/application rules fail as empty until Task 2 adds classes). Expected: the IT fails on the missing application class.
- [ ] **Step 6: Make it pass.**
  - Write `LinkServiceApplication` (`@SpringBootApplication` + `@ConfigurationPropertiesScan`).
  - `application.yml`: `spring.application.name: link-service`, `server.shutdown: graceful`, `management.endpoints.web.exposure.include: health`, `management.endpoint.health.probes.enabled: true`, `management.endpoint.health.show-details: never`, readiness group including `db`, log pattern including `%X{traceId:-} %X{spanId:-}`.
  - With `failOnEmptyShould=true`, every rule that matches nothing yet fails. That covers the domain/application/adapter rules, and also `noFieldInjection` and `noPackageCycles`, because the skeleton has no fields and only one package.
  - Mark each of those rules with `@ArchIgnore(reason = "nothing to check until Task N")`, naming the task that removes the marker: domain → Task 2; `noFieldInjection`, `noPackageCycles` → Task 3; application → Task 4; adapters → Task 5.
  - The probe and `noSystemOut` stay active.
- [ ] **Step 7: Run gate G1.** `TZ=UTC ./mvnw -B -ntp clean verify` → BUILD SUCCESS. The JaCoCo check passes because the IT covers the main class.
- [ ] **Step 8: Write `CLAUDE.md`** with a one-paragraph project summary pointing at the spec and the plan, and a `## Gates` table:

  | # | Gate | Command | Status |
  |---|---|---|---|
  | G1 | Build + unit + IT + ArchUnit + coverage | `TZ=UTC ./mvnw -B -ntp clean verify` | |
  | G2 | Contracts (`buf lint` + `buf breaking`) | added in the v3 plan | n/a |
  | G3 | Stack smoke | `scripts/stack-up.sh local && scripts/smoke.sh; scripts/stack-down.sh` | from Task 6 |

- [ ] **Step 9: Write CI and Dependabot.**
  - `ci.yml`: TEMPLATE `ci.yml` with branch `main`, concurrency group `${{ github.workflow }}-${{ github.ref }}`, and the run step `TZ=UTC ./mvnw -B -ntp clean verify`.
  - `dependabot.yml`: TEMPLATE's file, adapted to the ecosystems `maven` (`/`), `github-actions` (`/`) and `docker` (`/services/link-service`), weekly, minor and patch updates grouped, temurin majors ignored.
- [ ] **Step 10: Commit** `build(build): bootstrap monorepo with link-service skeleton and gates`.

### Task 2: Domain: Base62, ShortCode, TargetUrl, Link

**Files:**
- Create in `services/link-service/src/main/java/org/poc/urlshortener/link/domain/`: `Base62.java`, `ShortCode.java`, `CodeOrigin.java`, `TargetUrl.java`, `Link.java`, `InvalidLinkException.java`, `LinkExpiredException.java`
- Test: `.../domain/Base62Test.java`, `ShortCodeTest.java`, `TargetUrlTest.java`, `LinkTest.java`

**Interfaces:**
- Produces:
  - `final class Base62 { static String encode(long value); static long decode(String code); }`: alphabet `0-9A-Za-z`. `encode` rejects negative values with `IllegalArgumentException`.
  - `enum CodeOrigin { GENERATED, CUSTOM }`
  - `record ShortCode(String value)`:
    - `static ShortCode generated(long id)`: `Base62.encode(id)`. Must be 4–16 characters, otherwise `IllegalArgumentException` (a programming error, so not an `InvalidLinkException`).
    - `static ShortCode alias(String raw)`: alias rules. Throws `InvalidLinkException`.
    - `static Optional<ShortCode> parse(String raw)`: lenient lookup form. Empty when it doesn't match `[A-Za-z0-9_-]{4,32}`.
  - `record TargetUrl(URI value)`: `static TargetUrl of(String raw, String ownHost)`, throws `InvalidLinkException`.
  - `record Link(ShortCode code, TargetUrl target, CodeOrigin origin, Instant createdAt, Instant expiresAt /* nullable */)`, with `Optional<Instant> expiry()` and `TargetUrl resolve(Instant now)`. `resolve` throws `LinkExpiredException` when `expiresAt != null && !now.isBefore(expiresAt)`.
  - `InvalidLinkException(String reason)` and `LinkExpiredException(ShortCode code)` are unchecked.

- [ ] **Step 1: Write the failing tests.**
  - `Base62Test`:
    - `should_encodeToFourChars_when_idIs238328` (`"1000"`).
    - `should_roundTrip_when_anyNonNegativeLong`: a jqwik `@Property` over `@ForAll @LongRange(min = 0) long`. If jqwik does not run on Boot 4.1's JUnit platform, use a `@ParameterizedTest` over 10,000 longs from `new Random(42)` instead, and drop the jqwik dependency.
    - `should_reject_when_negative`.
  - `ShortCodeTest`:
    - `should_acceptAlias_when_validChars` (`"my-link_01"`).
    - `should_rejectAlias_when_tooShort` (`"abc"`).
    - `should_rejectAlias_when_tooLong` (33 chars).
    - `should_rejectAlias_when_invalidChar` (`"a b c d"`, `"abc$"`).
    - `should_rejectAlias_when_reservedWordAnyCase` (`"API"`, `"Actuator"`, `"stats"`, `"internal"`).
    - `should_returnEmpty_when_parsingTooLongOrInvalid` (100 chars, `"ab"`, `"😀😀😀😀"`).
  - `TargetUrlTest`:
    - `should_accept_when_httpsUrl`.
    - `should_accept_when_schemeUppercase` (`"HTTP://Example.com/a"`, value kept as given).
    - `should_trim_when_surroundingWhitespace`.
    - `should_reject_when_ftpScheme`.
    - `should_reject_when_noHost` (`"https:///x"`).
    - `should_reject_when_notAUri` (`"ht tp://x"`).
    - `should_reject_when_longerThan2048`.
    - `should_reject_when_hostIsOwnHostAnyCaseAnyPort` (own host `localhost`, raw `"http://LOCALHOST:9999/x"`).
  - `LinkTest`:
    - `should_returnTarget_when_noExpiry`.
    - `should_returnTarget_when_beforeExpiry`.
    - `should_throwExpired_when_nowEqualsExpiry`.
    - `should_throwExpired_when_afterExpiry`.
- [ ] **Step 2: Run and confirm failure.** `./mvnw -B -ntp -pl services/link-service test` → compilation FAIL.
- [ ] **Step 3: Implement the types** listed in the Interfaces block. Plain Java, no Spring imports.
- [ ] **Step 4: Remove the `@ArchIgnore`** from `domain_shouldNotDependOnFrameworks`.
- [ ] **Step 5: Run G1.** `TZ=UTC ./mvnw -B -ntp clean verify` → SUCCESS.
- [ ] **Step 6: Commit** `feat(link-service): add link domain with base62 codes and url rules`.

### Task 3: Persistence adapter: schema, repository, ID sequence

**Files:**
- Create: `services/link-service/src/main/resources/db/migration/V1__create_links.sql`
- Create in `.../application/port/out/`: `LinkRepository.java`, `IdGenerator.java`
- Create in `.../adapter/out/persistence/`: `JdbcLinkRepository.java`, `SequenceIdGenerator.java`
- Test: `.../adapter/out/persistence/JdbcLinkRepositoryIT.java`, `SequenceIdGeneratorIT.java`

**Interfaces:**
- Consumes: `Link`, `ShortCode`, `TargetUrl`, `CodeOrigin` (Task 2).
- Produces:
  - `interface LinkRepository { boolean insert(Link link); Optional<Link> findByCode(ShortCode code); }`: `insert` returns `false` on a `short_code` conflict and never throws for it.
  - `interface IdGenerator { long nextId(); }`
- Schema:

  ```sql
  CREATE SEQUENCE link_id_seq START WITH 238328;   -- 62^3: the first generated code is "1000" (4 chars)
  CREATE TABLE links (
    short_code  varchar(32)   PRIMARY KEY,
    target_url  varchar(2048) NOT NULL,
    origin      varchar(16)   NOT NULL,
    created_at  timestamptz   NOT NULL,
    expires_at  timestamptz
  );
  ```

- [ ] **Step 1: Write the failing ITs.** Both are `@SpringBootTest` + `@Import(TestcontainersConfiguration.class)` (the shared DB is reused, so codes get unique prefixes per test).
  - `JdbcLinkRepositoryIT`:
    - `should_findInsertedLink_when_codeExists`: all fields round-trip, including a null `expiresAt` and an `Instant` with microsecond precision.
    - `should_returnFalse_when_codeAlreadyExists`.
    - `should_keepTransactionUsable_when_conflictOccurred`: inside one `TransactionTemplate`, a conflicting insert returns false, then a second insert with a fresh code returns true and is visible after commit.
    - `should_returnEmpty_when_codeUnknown`.
  - `SequenceIdGeneratorIT.should_returnIncreasingIdsStartingAtOrAbove238328_when_calledTwice`.
- [ ] **Step 2: Run and confirm failure.** `./mvnw -B -ntp -pl services/link-service verify` → FAIL.
- [ ] **Step 3: Implement the adapters** with `JdbcClient`:
  - `insert`: `INSERT … ON CONFLICT (short_code) DO NOTHING`, returning `update() == 1`.
  - `nextId`: `SELECT nextval('link_id_seq')`.
  - Adapters carry no `@Transactional`.
- [ ] **Step 4: Remove the `@ArchIgnore`** from `noFieldInjection` and `noPackageCycles`. Run G1 → SUCCESS.
- [ ] **Step 5: Commit** `feat(link-service): persist links with jdbc and on-conflict insert`.

### Task 4: Application: create and resolve use cases

**Files:**
- Create in `.../application/`: `port/in/CreateLinkUseCase.java`, `port/in/ResolveLinkUseCase.java`, `CreateLinkCommand.java`, `LinkService.java`, `AliasTakenException.java`, `LinkNotFoundException.java`, `CodeGenerationFailedException.java`
- Create: `.../config/ClockConfig.java` (a `Clock` bean, `Clock.systemUTC()`)
- Test: `.../application/LinkServiceTest.java`

**Interfaces:**
- Consumes: `LinkRepository`, `IdGenerator` (Task 3); the domain types (Task 2).
- Produces:
  - `record CreateLinkCommand(String url, String alias /* nullable */, Instant expiresAt /* nullable */)`
  - `interface CreateLinkUseCase { Link create(CreateLinkCommand command); }`
  - `interface ResolveLinkUseCase { TargetUrl resolve(String rawCode); }`
  - `LinkService(LinkRepository, IdGenerator, Clock, String ownHost)` implements both. `create` is `@Transactional`; `resolve` is `@Transactional(readOnly = true)`.
  - Exceptions: `AliasTakenException(String alias)` → 409, `LinkNotFoundException(String code)` → 404, `CodeGenerationFailedException(int attempts)` → 503.
  - `static final int MAX_CODE_ATTEMPTS = 5`.

- [ ] **Step 1: Write the failing tests** (Mockito mocks for the ports, `Clock.fixed`):
  - `should_createGeneratedLink_when_noAlias`: code = `Base62.encode(nextId)`, origin GENERATED, `createdAt` = clock.
  - `should_createCustomLink_when_aliasGiven`.
  - `should_throwAliasTaken_when_aliasInsertConflicts`.
  - `should_skipTakenCode_when_generatedCodeCollides`: insert returns false then true. Expect 2 `nextId` calls, and the second code is returned.
  - `should_throwGenerationFailed_when_fiveCollisionsInARow`: exactly 5 `nextId` calls.
  - `should_throwInvalid_when_expiryNotInFuture`: `expiresAt` == now, and now − 1 s.
  - `should_throwInvalid_when_urlPointsToOwnHost`.
  - `should_returnTarget_when_codeExistsAndNotExpired`.
  - `should_throwNotFound_when_codeUnknown`.
  - `should_throwNotFound_when_codeUnparseable`: the repository is never called.
  - `should_throwExpired_when_linkExpired`.
- [ ] **Step 2: Run and confirm failure.** `./mvnw -B -ntp -pl services/link-service test` → FAIL.
- [ ] **Step 3: Implement `LinkService`.** `ownHost` comes from `LinkProperties` (Task 5). Until then, wire it with a `@Bean` in `config/` that reads `app.public-base-url`.
- [ ] **Step 4: Remove the `@ArchIgnore`** from `application_shouldNotDependOnAdapters`. Run G1 → SUCCESS.
- [ ] **Step 5: Commit** `feat(link-service): add create and resolve use cases with collision retry`.

### Task 5: Web adapter: API, redirect, error mapping, config

**Files:**
- Create in `.../adapter/in/web/`: `LinkController.java`, `RedirectController.java`, `CreateLinkRequest.java`, `LinkResponse.java`, `ApiExceptionHandler.java`
- Create: `.../config/LinkProperties.java`; modify `application.yml` (`app.public-base-url: ${PUBLIC_BASE_URL:http://localhost:8080}`)
- Test: `.../adapter/in/web/LinkControllerTest.java`, `RedirectControllerTest.java` (`@WebMvcTest`), `.../LinkApiIT.java` (full stack)

**Interfaces:**
- Consumes: `CreateLinkUseCase`, `ResolveLinkUseCase` and the exceptions (Task 4).
- Produces the HTTP API (spec §5.3, v1 part):
  - `POST /api/links`, body `CreateLinkRequest(String url, String alias, Instant expiresAt)`. Returns 201 with header `Location: <shortUrl>` and body `LinkResponse(String code, String shortUrl, Instant expiresAt)`.
  - `GET /{code:[A-Za-z0-9_-]{4,32}}` → 302 with `Location`.
  - `@ConfigurationProperties("app") @Validated record LinkProperties(@NotNull URI publicBaseUrl)`, with `String ownHost()`. A missing or blank value fails startup.
- Error mapping (`ProblemDetail`, `@RestControllerAdvice`): `InvalidLinkException`, `HttpMessageNotReadableException` and `MethodArgumentNotValidException` → 400. `AliasTakenException` → 409. `LinkNotFoundException` → 404. `LinkExpiredException` → 410. `CodeGenerationFailedException` → 503. Nothing else is mapped, so a real bug still shows as 500.

- [ ] **Step 1: Write the failing tests.**
  - `LinkControllerTest`:
    - `should_return201WithLocation_when_validRequest`: `shortUrl` = `http://localhost:8080/<code>`.
    - `should_return400Problem_when_bodyNotJson`.
    - `should_return400Problem_when_urlMissing`.
    - `should_return400Problem_when_urlBlank`.
    - `should_return409_when_aliasTaken`.
    - `should_return503_when_generationFailed`.
  - `RedirectControllerTest`:
    - `should_return302WithLocation_when_codeResolves`.
    - `should_return404_when_notFound`.
    - `should_return410_when_expired`.
    - `should_return404_when_pathTooShort` (`/ab`).
    - `should_return404_when_codeLongerThan32` (100 chars).
    - `should_return404_when_emojiPath` (`/%F0%9F%98%80`).
    - `should_notMatchRedirect_when_pathIsApiLinks`: `GET /api/links` → 405 or 404 from the API controller, never 302.
  - `LinkApiIT` (`RANDOM_PORT`):
    - `should_redirectToTarget_when_linkCreatedThroughApi`: POST, then GET the code with redirects disabled → 302 to the target.
    - `should_return409_when_sameAliasTwice`.
    - `should_keepActuatorHealthReachable_when_redirectRouteExists`: `/actuator/health` → 200.
- [ ] **Step 2: Run and confirm failure.** `./mvnw -B -ntp -pl services/link-service verify` → FAIL.
- [ ] **Step 3: Implement** the controllers, records, handler and properties. Replace the Task 4 interim `ownHost` bean with `LinkProperties.ownHost()`.
- [ ] **Step 4: Remove the last `@ArchIgnore`** (`adapters_shouldNotDependOnEachOther`). Run G1 → SUCCESS, with coverage ≥ 85%.
- [ ] **Step 5: Commit** `feat(link-service): expose create and redirect endpoints with problem details`.

### Task 6: Image, edge, compose stack, smoke test

**Files:**
- Create: `services/link-service/Dockerfile`
- Create: `edge/nginx.conf`
- Create: `releases/compose.template.yml`
- Create in `scripts/`: `stack-up.sh`, `stack-down.sh`, `smoke.sh`

**Interfaces:**
- Produces:
  - `releases/compose.template.yml` uses these variables: `LINK_SERVICE` (the image tag), `PG_USER`/`PG_PASSWORD` (defaulting to `links`/`links`), `PUBLIC_BASE_URL` (default `http://localhost:8080`). The edge is published on `127.0.0.1:8080`, and nginx.conf is mounted from `${EDGE_CONF:-../edge/nginx.conf}`.
  - `scripts/stack-up.sh <train-dir|local>`:
    - With `local`, it builds `ghcr.io/natsaros7/url-shortener-link-service:local` from the Dockerfile and runs the template with `LINK_SERVICE=local`.
    - With a train dir, it runs `docker compose --env-file <dir>/train.env -f <dir>/compose.yml up -d --wait`.
  - `scripts/stack-down.sh` stops whichever stack is running.
  - `scripts/smoke.sh [base-url]`: exit 0 means all checks passed. It reads `STAGE` (default `v1`) for later stages.

- [ ] **Step 1: Write `smoke.sh` first** (the failing check). It needs bash and curl only, and exits non-zero on the first failure.
  - POST a link to `https://example.org/smoke` → 201.
  - GET the code → 302 with `Location` = the target.
  - GET `/zzzzzzzz` → 404.
  - POST the same alias twice → 409.
  - GET `/internal/x` and `/actuator/health` through the edge → 404 (not routed).
- [ ] **Step 2: Confirm it fails.** `scripts/smoke.sh` with no stack running → non-zero (connection refused).
- [ ] **Step 3: Write the Dockerfile**: TEMPLATE `order-service/Dockerfile` with the module paths changed (`services/link-service`, no contracts module).
- [ ] **Step 4: Write `edge/nginx.conf`.**
  - Route `location /api/` and `location /` to the `link-service:8080` upstream.
  - `location /internal/` and `location /actuator/` → `return 404`.
  - Pass `Host` and `X-Forwarded-*` through, and set `proxy_redirect off`.
  - Use `nginx:1.29-alpine`.
- [ ] **Step 5: Write `compose.template.yml`.**
  - `postgres:18`: memory 512m, a healthcheck, the volume at `/var/lib/postgresql`.
  - `link-service`: memory 512m, `JAVA_TOOL_OPTIONS=-XX:MaxRAMPercentage=75`, a readiness healthcheck through bash `/dev/tcp` as in TEMPLATE's compose, `depends_on: postgres: service_healthy`.
  - `edge`: memory 64m, `depends_on: link-service: service_healthy`.
  - Ports bound to `127.0.0.1` only. No `version:` key.
- [ ] **Step 6: Run gate G3.** `scripts/stack-up.sh local && scripts/smoke.sh; scripts/stack-down.sh` → smoke exits 0. Also check `docker stats --no-stream` stays under 1.2 GB total.
- [ ] **Step 7: Run G1** → SUCCESS. Mark G3 as active in `CLAUDE.md`.
- [ ] **Step 8: Commit** `feat(releases): add link-service image, nginx edge, compose stack and smoke test`.

### Task 7: Release automation: release-please, image push, train

**Files:**
- Create: `release-please-config.json`, `.release-please-manifest.json`
- Create: `.github/workflows/release-please.yml`, `.github/workflows/train.yml`
- Create: `scripts/cut-train.sh`

**Interfaces:**
- Consumes: the Dockerfile, `compose.template.yml`, `edge/nginx.conf`, `stack-up.sh` and `smoke.sh` (Task 6).
- Produces:
  - `scripts/cut-train.sh`:
    - Writes `releases/<YYYY.MM.N>/` (UTC month, N = 1 + the number of existing folders for that month). The folder holds `train.env`, `compose.yml` (a copy of the template) and `nginx.conf` (a copy of `edge/nginx.conf`).
    - `train.env` contains `LINK_SERVICE=<version from .release-please-manifest.json>`, `STAGE=`, `COMPOSE_PROFILES=` and `EDGE_CONF=./nginx.conf`.
    - Prints the folder path.
  - `train.yml`: `on: workflow_call` and `workflow_dispatch`. It runs `cut-train.sh`, then `stack-up.sh <dir>`, then `smoke.sh`. If the smoke test passes, it pushes the branch `train/<calver>` and opens a PR with `gh pr create`, title `chore(releases): train <calver>`.

- [ ] **Step 1: Write `cut-train.sh` and test it locally.**
  - With a manifest version of `0.0.0`, run it twice in a scratch checkout → `releases/2026.12.1/` and then `releases/2026.12.2/`.
  - Each `train.env` holds exactly the 4 keys listed above.
  - Delete the scratch folders afterwards.
- [ ] **Step 2: Write the release-please config.**
  - `release-please-config.json`: `"include-component-in-tag": true`, `"tag-separator": "-"`, and one package, `services/link-service`, with `"release-type": "maven"`, `"component": "link-service"`, `"skip-snapshot": true` and `"release-as": "1.0.0"`.
  - `.release-please-manifest.json`: `{"services/link-service": "0.0.0"}`.
- [ ] **Step 3: Write `release-please.yml`** (on push to `main`):
  - **Job `release`:** `googleapis/release-please-action@v4` with `permissions: contents: write, pull-requests: write`.
  - **Job `image-link-service`:**
    - `if: needs.release.outputs['services/link-service--release_created'] == 'true'`, with `packages: write`.
    - `docker/login-action` to `ghcr.io` with `GITHUB_TOKEN`.
    - `docker/build-push-action` with context `.`, file `services/link-service/Dockerfile`, tag `ghcr.io/natsaros7/url-shortener-link-service:${{ needs.release.outputs['services/link-service--version'] }}`, label `org.opencontainers.image.source=https://github.com/natsaros7/url-shortener`, and `cache-from`/`cache-to` `type=gha,scope=link-service`.
  - **Job `train`:** `needs: image-link-service`, `uses: ./.github/workflows/train.yml`, with `contents: write, pull-requests: write`.
- [ ] **Step 4: Validate the workflows.** `actionlint` (`brew install actionlint`) over `.github/workflows/` → no findings.
- [ ] **Step 5: Run G1 and G3** → green.
- [ ] **Step 6: Commit** `ci(build): add release-please, image publishing and release trains`.

### Task 8: Observability profile (added 2026-12-03)

Nikos asked to watch load, latency and the saturating resource live, locally, before publishing. Spec §10 (observability profile).

**Files:**
- Modify: `services/link-service/pom.xml` (`io.micrometer:micrometer-registry-prometheus`, runtime), `application.yml`
- Create: `services/link-service/src/test/java/org/poc/urlshortener/link/MetricsIT.java`
- Modify: `releases/compose.template.yml`, `scripts/cut-train.sh`, `scripts/smoke.sh`, `CLAUDE.md`
- Create: `observability/prometheus.yml`, `observability/grafana/provisioning/{datasources,dashboards}/*.yml`, `observability/grafana/dashboards/*.json`, `scripts/obs-check.sh`

**Interfaces:**
- Produces: the `observability` compose profile; Prometheus at `http://prometheus:9090` on the compose network with the remote-write receiver on (Task 9's k6 writes there); Grafana on `127.0.0.1:3000`; Prometheus on `127.0.0.1:9090`. Dashboard uids: `url-shortener-overview`, `jvm`, `k6`, `postgres`. Datasource uid `prometheus`.

- [ ] **Step 1: Write the failing IT.** `MetricsIT.should_exposePrometheusMetrics_when_scraped` (`RANDOM_PORT`, Testcontainers): after one `GET /actuator/health`, `GET /actuator/prometheus` → 200 and the body contains `http_server_requests_seconds_bucket` and `hikaricp_connections_pending`. Add `/actuator/prometheus` to the must-be-404 list in `smoke.sh`.
- [ ] **Step 2: Make it pass.** Add the registry dependency. `application.yml`: expose `health,prometheus`; `management.metrics.distribution.percentiles-histogram.http.server.requests: true`; common tag `application: link-service`.
- [ ] **Step 3: Compose services**, all with `profiles: [observability]`, pinned exact tags (verify they exist), memory limits, healthchecks where the image allows:
  - `prometheus` (prom/prometheus v3.x): scrape every 5 s `link-service:8080/actuator/prometheus`, `postgres-exporter:9187`, `cadvisor:8080`, itself; flags `--web.enable-remote-write-receiver`, retention 3d; port `127.0.0.1:9090`; 256m.
  - `grafana` (grafana/grafana 12.x): anonymous viewer on, login form and basic auth off (no default admin password), provisioning mounted read-only; port `127.0.0.1:3000`; 256m.
  - `postgres-exporter` (prometheuscommunity/postgres-exporter): DSN from the `PG_*` variables; 64m.
  - `cadvisor` (gcr.io/cadvisor/cadvisor, an arm64-capable tag pinned by `@sha256:` digest, `--store_container_labels=false`): the usual read-only mounts; 256m. If it cannot read container stats under Colima, report it and leave the CPU panels on JVM `process_cpu_usage` and the exporter's Postgres metrics instead.
  - Mount paths use `${OBS_DIR:-../observability}`. `cut-train.sh` writes a 5th key `OBS_DIR=../../observability`: observability is tooling, not part of what a train pins.
- [ ] **Step 4: Dashboards.** Provision the datasource (uid `prometheus`) and four dashboards from files:
  - `url-shortener-overview` (written for this repo, one page): k6 target vs achieved rate and errors; edge→service req/s and p50/p95/p99 by status; CPU and memory per container; Hikari active/pending/timeouts; Tomcat busy threads; JVM heap and GC pauses; Postgres TPS, connections and cache hit ratio; a 50 ms threshold line on p95.
  - `jvm`, `k6`, `postgres`: the standard community dashboards (Micrometer JVM, Grafana's k6 Prometheus, postgres-exporter), with their datasource placeholders replaced by uid `prometheus`.
- [ ] **Step 5: `scripts/obs-check.sh`** (bash + curl + jq): every Prometheus target `up`, Grafana `/api/health` ok, and `/api/search` returns the four uids. Add gate **G4** to CLAUDE.md: `COMPOSE_PROFILES=observability scripts/stack-up.sh local && scripts/obs-check.sh; scripts/stack-down.sh`.
- [ ] **Step 6: Run G1, G3 and G4** → green. The stack without the profile still starts only postgres, link-service and edge.
- [ ] **Step 7: Commit** `feat(releases): add observability profile with prometheus and grafana dashboards`.

### Task 9: Load and stress suite, v1 baseline (added 2026-12-03)

Spec §6 (load profile, "what broke first and why").

**Files:**
- Create: `load/lib.js`, `load/redirect.js`, `scripts/load.sh`, `scripts/grafana-snap.sh`, `docs/load/README.md` (the journal), `docs/load/img/`
- Modify: `releases/compose.template.yml` (CPU limits), `edge/nginx.conf` (upstream keepalive), `.gitignore` (`load/results/`), `releases/README.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: the observability profile (Task 8).
- Produces: `scripts/load.sh <test>`, where `<test>` is `load|stress|breakpoint|spike|soak`. It runs against the stack that is already up and does not start or stop it. It runs `grafana/k6` (pinned) with `--cpus 2 --memory 256m` on the compose network, `BASE_URL=http://edge:80`, tag `testid=<test>-<UTC timestamp>`. When Prometheus is reachable it adds `-o experimental-prometheus-rw` (`K6_PROMETHEUS_RW_SERVER_URL=http://prometheus:9090/api/v1/write`, trend stats p50/p95/p99), and it exports the summary JSON to `load/results/`. It prints the Grafana overview URL for the run's time range.

- [ ] **Step 1: Fix the resource budget.** CPU limits: postgres `1.0`, link-service `2.0`, edge `1.0`, plus k6's `2.0`. Edge gets an `upstream link_service { server link-service:8080; keepalive 64; }` with `proxy_http_version 1.1` and an empty `Connection` header, so the edge is not the accidental first bottleneck. Hikari (10) and Tomcat (200) stay at Boot defaults: they are the realistic v1 limits.
- [ ] **Step 1b: Evidence tooling.**
  - `scripts/grafana-snap.sh <from-ms> <to-ms> <testid> <out-dir>` uses Playwright (Node, headless Chromium, a pinned version run via `npx`). It screenshots the overview and the k6 dashboard in kiosk mode for that time range and testid, at 1920 px wide, into `docs/load/img/`.
  - `scripts/load.sh` calls it after every run, then appends one journal entry to `docs/load/README.md`. Each entry holds:
    - date, train/image and test;
    - CPU/memory limits, Colima size and image versions;
    - k6 summary: rate achieved, p50/p95/p99, error %, dropped iterations;
    - the PromQL evidence values at the knee;
    - links to the screenshots.
  - The journal is append-only. A run is marked **invalid** when k6 dropped iterations below the knee, or when Colima VM idle CPU (`colima ssh -- top -bn1`) fell under 15%.
- [ ] **Step 2: Write the k6 suite.**
  - `setup()` creates 1,000 links. Key popularity is `floor(1000 * Math.random() ** 3)`. Traffic is 100:1 redirect to create. Redirects use `redirects: 0`, and a 302 counts as success.
  - Scenarios, chosen by `TEST`, with durations multiplied by `K6_SCALE` (default 1):
    - `load`: constant-arrival 500/s for 3 min (`TARGET_RPS` overrides it).
    - `stress`: 200, 500, 1,000, 2,000, 4,000, 8,000/s, 60 s each, tagged `step:<rate>`.
    - `breakpoint`: ramping-arrival 100 → 20,000/s over 10 min. Thresholds `http_req_duration p(95)<50` and `http_req_failed rate<0.01`, both `abortOnFail` with `delayAbortEval: 10s`.
    - `spike`: 200/s for 1 min, 2,000/s for 30 s, then 200/s for 2 min.
    - `soak`: 300/s for 30 min.
  - `preAllocatedVUs` and `maxVUs` must be high enough that k6 never reports `dropped_iterations` below the knee.
- [ ] **Step 3: Verify the harness quickly.** Run every test with `K6_SCALE=0.1` against `local` with the observability profile up. Each run completes, its summary JSON exists, and the k6 panels in Grafana show data (query Prometheus for `k6_http_reqs_total` with the run's `testid`).
- [ ] **Step 4: Run the v1 baseline at full scale:** `breakpoint`, then `stress`, then `spike`. Restart the stack between runs. Also run a 2-minute `load` at 1,000/s with the pre-keepalive edge config (from git history, mounted with `EDGE_CONF`). That records finding 0 (edge source-port exhaustion) as a before/after pair with screenshots.
- [ ] **Step 4b: Journal the exploratory runs of 2026-12-03** (no CPU limits, metrics since lost) as text-only entries in the "Exploratory runs" section of `docs/load/README.md`, marked exploratory.
- [ ] **Step 5: Find what broke first.** At the breakpoint knee, query Prometheus for:
  - CPU per container,
  - `hikaricp_connections_pending`,
  - Tomcat busy threads,
  - Postgres CPU and TPS,
  - k6 `dropped_iterations`.

  Name the first resource to saturate, with the PromQL and values as evidence. If k6 itself saturated, say so and treat the run as invalid.
- [ ] **Step 6: Record.** In `releases/README.md`:
  - A table `Train | Stage | link-service | Test | Step/knee (req/s) | p50 | p95 | p99 | errors | notes`, one row per run, with Train = `local` for now.
  - A machine note: `sysctl -n machdep.cpu.brand_string`, `colima list`, the CPU limits.
  - A section "v1: what broke first and why", with the evidence and the claim that v2's cache targets.
  - Add the run commands to CLAUDE.md as a non-gate "Load" row.
- [ ] **Step 7: Run G1 and G3** → green. Commit `feat(releases): add k6 load and stress suite and record v1 baseline`.

### Task 10: Publish: repo, first release, first train

Operational steps. They run once, in order.

- [ ] **Step 1: Run `gate-review`** on the branch (global CLAUDE.md: review before any push). Fix any findings, then re-run G1 and G3.
- [ ] **Step 2: Create the repo and push.**
  - `gh repo create natsaros7/url-shortener --public --description "URL shortener grown in measured stages: DDD, hexagonal, TDD, release trains" --source . --push`.
  - Then `gh repo edit natsaros7/url-shortener --add-topic system-design,url-shortener,spring-boot,java,ddd,hexagonal-architecture,release-train,k6`.
- [ ] **Step 3: Allow Actions to open PRs.** `gh api -X PUT repos/natsaros7/url-shortener/actions/permissions/workflow -f default_workflow_permissions=read -F can_approve_pull_request_reviews=true`. Expected: HTTP 204.
- [ ] **Step 4: Check CI.** `gh run watch` on the push run → CI green. The release-please run opens a release PR "chore(main): release link-service 1.0.0".
- [ ] **Step 5: Ask Nikos to merge the release PR** (rebase merge). Expected:
  - Tag `link-service-v1.0.0`.
  - Image `ghcr.io/natsaros7/url-shortener-link-service:1.0.0`.
  - A train PR `chore(releases): train 2026.12.1` (or whichever month it is).
- [ ] **Step 6: Make the image public.** `docker logout ghcr.io; docker pull ghcr.io/natsaros7/url-shortener-link-service:1.0.0` → the pull succeeds anonymously. If it fails, ask Nikos to set the package visibility to Public under github.com/users/natsaros7/packages → url-shortener-link-service → Settings (GitHub has no API for this). Then pull again.
- [ ] **Step 7: Remove the one-off release pin.** On a branch, remove `"release-as": "1.0.0"` from `release-please-config.json`, commit `ci(build): drop one-off release-as pin`, and open a PR.

### Task 11: Milestone v1 on the published train

**Files:** Modify `releases/<first train>/train.env` (`STAGE=v1`), `releases/README.md`.

- [ ] **Step 1: Re-run `breakpoint`** on the first train: `COMPOSE_PROFILES=observability scripts/stack-up.sh releases/<first train> && scripts/load.sh breakpoint`. Then stop the stack. The knee should match the Task 9 `local` run within noise.
- [ ] **Step 2: Record** the train row in `releases/README.md`, set `STAGE=v1` in that train's `train.env`, and commit `docs(releases): record v1 baseline and mark milestone train`. Run gate-review, push, open the PR, and Nikos merges.

### Task 12: Docs: README, ADRs, profile

**Files:**
- Create: `README.md`, `docs/adr/0001-monorepo-with-release-trains.md`, `docs/adr/0002-302-redirect.md`, `docs/adr/0003-jdbc-insert-on-conflict.md`, `docs/adr/0004-contracts-deferred-to-v3.md`
- Modify: `~/Developer/projects/personal/natsaros7/README.md` (the profile repo)

- [ ] **Step 1: Write the ADRs.**
  - Shape (`PRACTICES.md`): Status, Date, Context, Options (losing options rejected with reasons), Decision, Consequences.
  - Sources: 0001 ← spec §4 + §8; 0002 ← spec §5.3; 0003 and 0004 ← this plan's deviations 2 and 1.
- [ ] **Step 2: Write `README.md`.** Include how to open Grafana (`COMPOSE_PROFILES=observability`) and run the load suite, and the "what broke first" finding. Use the PRACTICES.md README shape:
  - What it demonstrates.
  - A Mermaid diagram of v1 (client → edge → link-service → Postgres).
  - The stages table from spec §6. v1 shows its measured numbers, linking to `releases/README.md`; v2–v5 are marked "planned".
  - Run it with one command (`scripts/stack-up.sh releases/<v1 train>`), build and test (G1), and the project structure.
  - Design notes and trade-offs: 302 vs 301, guessable sequential codes and the Feistel option, one shared namespace.
  - Known gaps, and the license.
  - No client names (Global Constraints).
- [ ] **Step 3: Run `humanizer`** on README.md and the ADRs (global CLAUDE.md: published prose).
- [ ] **Step 4: Update the profile README.** Add this row to the Projects table in the profile repo: `| [**URL shortener**](https://github.com/natsaros7/url-shortener) | System-design lab #1: grown in measured stages, from one service to CQRS and events |`. Commit `docs(profile): add url-shortener to projects`.
- [ ] **Step 5: Push and pin.**
  - Run gate-review, push both repos, and merge the url-shortener PR.
  - Ask Nikos to pin `url-shortener` on his profile (no API exists for this).
  - Check: `curl -s https://github.com/natsaros7 | grep -c url-shortener` ≥ 1.
