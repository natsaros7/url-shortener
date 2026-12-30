# value-object-property-tests Property tests for the ShortCode and TargetUrl validators — Requirements

Status: Done 2026-12-22 (natsaros7/url-shortener#60)

Tracker: none (backlog card, source: final v1 review m9). Branch per the factory, `orch/value-object-property-tests/task-<n>` into `orch/value-object-property-tests/integration`. Size S.

## Why

Verified on the spec station's working tree, 2026-12-22. `git log` failed there ("not a git repository"), so there is no sha to pin: the citations are to the files as they stand.

- `docs/superpowers/specs/2026-12-02-url-shortener-design.md:172` asks for "property tests (jqwik) for the base62 codec (round trip) and the value-object validators". Only the codec has one.
- `services/link-service/src/test/java/org/poc/urlshortener/link/domain/Base62Test.java:18-21` is the only `@Property` in the module. I checked by searching the test tree for `jqwik` and `@Property`: the only hits were `Base62Test.java`.
- `services/link-service/src/main/java/org/poc/urlshortener/link/domain/ShortCode.java:10-11`: the alias rule is the regex `[A-Za-z0-9_-]{4,32}` plus the reserved words `api`, `internal`, `actuator`, `stats`. `ShortCode.alias` (`ShortCode.java:28-36`) checks both and throws `InvalidLinkException`. `ShortCode.parse` (`ShortCode.java:38-41`) checks only the regex and never throws.
- `services/link-service/src/main/java/org/poc/urlshortener/link/domain/TargetUrl.java:9`: `MAX_LENGTH` = 2048. `TargetUrl.of` checks the stripped raw length (`TargetUrl.java:16-19`) and the ASCII form's length (`TargetUrl.java:26-29`).
- `services/link-service/src/test/java/org/poc/urlshortener/link/domain/ShortCodeTest.java#ShortCodeTest` and `services/link-service/src/test/java/org/poc/urlshortener/link/domain/TargetUrlTest.java#TargetUrlTest` test these rules with hand-picked examples only: lengths 3, 4, 32 and 33, two bad characters, four reserved words, URL lengths 2048 and 2049, and one 2000×`€` URL.
- jqwik is already on the module's test classpath (`pom.xml:28`, `pom.xml:66-70`, `services/link-service/pom.xml:85-89`). Surefire runs every `*Test.java` (`pom.xml:90-95`), and `.jqwik-database` is git-ignored (`.gitignore:40`). No build change is needed.

## User story

As the maintainer of link-service, I want generated inputs checked against the alias and URL-length rules, so that a regression in a validator's bounds or character set fails G1 even when no hand-picked example covers it.

## Requirements

| ID | Requirement | Acceptance |
|---|---|---|
| [REQ-PROP-01] | **Alias accepts exactly the rule's strings.** For generated strings, `ShortCode.alias(raw)` returns a code whose `value()` equals `raw` when `raw` is 4-32 characters from `A-Z a-z 0-9 _ -` and its `Locale.ROOT` lower case is not a reserved word. Otherwise it throws `InvalidLinkException`. Two generators: strings over the alias alphabet of length 0-40, and jqwik's default arbitrary strings. | `ShortCodeTest` properties `should_matchAliasRule_when_aliasAlphabetString` and `should_matchAliasRule_when_anyString` pass under G1 |
| [REQ-PROP-02] | **Parse agrees with the shape rule.** For the same generated strings, `ShortCode.parse(raw)` never throws. It is present exactly when `raw` is 4-32 characters from `A-Z a-z 0-9 _ -`, with reserved words allowed, and the present value equals `raw`. | The two properties of [REQ-PROP-01] also assert this |
| [REQ-PROP-03] | **Reserved words are refused in any case.** For each reserved word in each upper/lower-case mix, `alias` throws `InvalidLinkException`. `parse` is present exactly when the word has 4-32 characters, so for `internal`, `actuator` and `stats` but not for 3-letter `api`. | `ShortCodeTest` property `should_rejectAliasButParse_when_reservedWordAnyCase` passes under G1 |
| [REQ-PROP-04] | **Raw URL length boundary.** For every total length L from 2000 to 2100, `TargetUrl.of("https://example.com/" + path)` with an ASCII path of `[a-z0-9]` that brings it to L characters is accepted when L ≤ 2048, and the accepted value's `toString()` equals the input. When L > 2048 it throws `InvalidLinkException`. | `TargetUrlTest` property `should_acceptOnlyUpTo2048_when_rawLengthVaries` runs exhaustively (all 101 lengths) and passes under G1 |
| [REQ-PROP-05] | **ASCII-form length boundary.** For every count k from 200 to 250, `TargetUrl.of("https://example.com/" + "€".repeat(k))` (ASCII form 20 + 9k characters) is accepted when 20 + 9k ≤ 2048 (k ≤ 225) and throws `InvalidLinkException` when k ≥ 226. | `TargetUrlTest` property `should_acceptOnlyUpTo2048Encoded_when_nonAsciiCountVaries` runs exhaustively (all 51 counts) and passes under G1 |
| [REQ-PROP-06] | **The oracle can fail.** Each property's expected outcome comes from a predicate in the test class that uses neither production code nor a regex. When one bound in the test's oracle is shifted by one, at least one property fails with a counterexample. | Review checks that each oracle predicate calls no production code and uses no regex. The maintainer's re-gate on the Mac shifts each oracle bound by one (32→31 for ShortCode, 2048→2047 for TargetUrl), sees a property fail with a counterexample, and reverts: the factory's box has no Maven, so a task PR can't carry that run |
| [REQ-PROP-07] | **Nothing else changes.** No file under `src/main` changes, and the existing examples in `ShortCodeTest` and `TargetUrlTest` stay as they are. No property sets `tries` above jqwik's default of 1000. | The diff touches only the two test files and the domain design doc. G1 is green |

## Out of scope

- A property for `ShortCode.generated` (4-16 characters from `Base62.encode`). The card names only alias strings and URL lengths. Candidate for the next goal brainstorm.
- Properties for URL scheme, host and own-host rules. `TargetUrlTest` covers them by example, and the card asks only for length boundaries.
- Any change to the validators themselves: `ShortCode.java` and `TargetUrl.java` are critical tier in `.specs/steering/autonomy.md`.

## Open decisions

- None. Every choice is a two-way door inside test code, settled in `design.md` Trade-offs.
