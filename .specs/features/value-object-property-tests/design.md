# value-object-property-tests Property tests for the ShortCode and TargetUrl validators — Design

Risk: low. Only test code changes. The validators it tests (`ShortCode.java` and `TargetUrl.java`) are critical tier and stay untouched. The test files are domain tier (`services/*` in `.specs/steering/autonomy.md`), so the standard reviewer applies.

## Approach ([REQ-PROP-01] [REQ-PROP-02] [REQ-PROP-03] [REQ-PROP-04] [REQ-PROP-05] [REQ-PROP-06] [REQ-PROP-07])

Add jqwik `@Property` methods to the existing test classes, next to their `@Test` examples. `Base62Test.java:18-21` already mixes the two in one class, and surefire runs it (`pom.xml:90-95`).

| Where | What |
|---|---|
| `ShortCodeTest` | Oracle helpers, private static, no regex, no production calls: `aliasShape(String s)` is true when `4 <= s.length() <= 32` and every `char` is in `'A'..'Z'`, `'a'..'z'`, `'0'..'9'`, `'_'` or `'-'`. `reservedWord(String s)` is `Set.of("api", "internal", "actuator", "stats").contains(s.toLowerCase(Locale.ROOT))`. [REQ-PROP-06] |
| `ShortCodeTest#should_matchAliasRule_when_aliasAlphabetString` | `@Property`, `@ForAll @AlphaChars @NumericChars @Chars({'_', '-'}) @StringLength(max = 40) String raw`. When `aliasShape(raw) && !reservedWord(raw)`, assert `ShortCode.alias(raw).value()` equals `raw`. Otherwise assert `alias` throws `InvalidLinkException`. Then assert `ShortCode.parse(raw)` equals `Optional.of(new ShortCode(raw))` when `aliasShape(raw)`, and is empty otherwise. [REQ-PROP-01] [REQ-PROP-02] |
| `ShortCodeTest#should_matchAliasRule_when_anyString` | The same body over `@ForAll String raw` (jqwik's default: any chars, including whitespace and non-ASCII). Extract the shared body into one private method that both properties call. [REQ-PROP-01] [REQ-PROP-02] |
| `ShortCodeTest#should_rejectAliasButParse_when_reservedWordAnyCase` | `@Property` over `@ForAll("reservedAnyCase") String raw`. The `@Provide` method `reservedAnyCase()` is `Arbitraries.of("api", "internal", "actuator", "stats").flatMap(w -> Arbitraries.integers().between(0, (1 << w.length()) - 1).map(mask -> <char i upper-cased when bit i of mask is set>))`. Assert `alias` throws `InvalidLinkException`, and `parse(raw).isPresent()` equals `aliasShape(raw)`, which is false only for `api`. [REQ-PROP-03] |
| `TargetUrlTest` | Constants `PREFIX = "https://example.com/"` (20 characters) and the oracle limit `LIMIT = 2048`, a test-side copy, not a reference to `TargetUrl`. [REQ-PROP-06] |
| `TargetUrlTest#should_acceptOnlyUpTo2048_when_rawLengthVaries` | `@Property(generation = GenerationMode.EXHAUSTIVE)` over `@ForAll @IntRange(min = 2000, max = 2100) int length`. Build `PREFIX` plus `length - 20` path characters cycling through `a-z0-9`, and assert the string has `length` characters. When `length <= LIMIT`, assert `TargetUrl.of(raw, OWN).value().toString()` equals `raw`. Otherwise assert it throws `InvalidLinkException`. [REQ-PROP-04] |
| `TargetUrlTest#should_acceptOnlyUpTo2048Encoded_when_nonAsciiCountVaries` | `@Property(generation = GenerationMode.EXHAUSTIVE)` over `@ForAll @IntRange(min = 200, max = 250) int count`. Build `PREFIX + "€".repeat(count)`. When `20 + 9 * count <= LIMIT`, assert `TargetUrl.of` accepts. Otherwise assert it throws `InvalidLinkException`. `€` is UTF-8 `E2 82 AC`, so `URI.toASCIIString` writes `%E2%82%AC`, 9 characters, and the raw length (at most 270) stays under the raw check. [REQ-PROP-05] |
| `.specs/domains/link-service/design.md` (Stack paragraph, the `Tests:` sentence) | Say that jqwik covers the base62 round trip and the alias and URL-length rules of `ShortCode` and `TargetUrl`. [REQ-PROP-07] |

EXHAUSTIVE mode makes the two `TargetUrl` properties deterministic. They run every boundary value, including 2048/2049 and k = 225/226, on every build, and jqwik fails the property at once if a range ever grows past `tries`. The `ShortCode` properties use the default random generation with 1000 tries. jqwik's edge-case generation adds the empty string and the minimum and maximum lengths.

## Tasks

### Task 1

ShortCode alias and parse properties.

- **Touches:** `services/link-service/src/test/java/org/poc/urlshortener/link/domain/ShortCodeTest.java`
- Acceptance: the three `ShortCodeTest` properties above pass. The existing `@Test` and `@ParameterizedTest` methods are unchanged. The PR's Evidence holds the failing jqwik output with `aliasShape`'s upper bound shifted from 32 to 31 (counterexample of length 32), reverted before commit. Gate: S1, G1.

### Task 2

TargetUrl length-boundary properties.

- **Touches:** `services/link-service/src/test/java/org/poc/urlshortener/link/domain/TargetUrlTest.java`
- Acceptance: the two `TargetUrlTest` properties above pass, each reporting 101 and 51 tries in the jqwik report. Existing tests are unchanged. The PR's Evidence holds the failing jqwik output with `LIMIT` shifted from 2048 to 2047 (counterexample `length = 2048`), reverted before commit. Gate: S1, G1.

### Task 3

Spec sync.

- **Touches:** `.specs/domains/link-service/design.md`
- Acceptance: the Stack paragraph's `Tests:` sentence names the property-tested rules. `python3 .specs/kit/scripts/spec_lint.py --cites` exits 0. Gate: S1.

## Trade-offs

**Considered:**

| Option | Gains | Costs | Ops impact (monitoring, debugging, rollback) | Why not |
|---|---|---|---|---|
| **Properties in the existing `*Test` classes, with an independent oracle and exhaustive length ranges** | Follows `Base62Test`. One file per validator. Boundaries hit on every run. A shrunk counterexample on failure | About 80 lines of test code. The oracle restates the rule (on purpose) | None at runtime. A failure prints the shrunk input and seed. Rollback is reverting the test commit | — |
| Do nothing | No work | Design spec §9 (`docs/superpowers/specs/2026-12-02-url-shortener-design.md:172`) stays unmet. Bounds are guarded only at the examples chosen | None | The v1 review (m9) flagged the gap, and the card asks for it |
| New `ShortCodePropertiesTest` / `TargetUrlPropertiesTest` classes | Keeps examples and properties apart | Two more files, and splits one validator's tests across files, unlike `Base62Test` | None | No gain over the existing convention |
| Oracle reuses the regex string `[A-Za-z0-9_-]{4,32}` in the test | Shorter | A copy-paste of the production regex keeps the same mistake in both places, which weakens [REQ-PROP-06] | None | The char-by-char predicate is barely longer and independent |
| Random lengths over a wide range (e.g. 21-4096) for `TargetUrl` | Covers more lengths | 2048 and 2049 are hit only by chance, so the boundary check would be random | None | A range around the bound, run exhaustively, is deterministic and cheap |

**Fit:** closes design-spec §9's last unmet test-style item for link-service · verdict: nice

**Reversibility and future look:** two-way door. Test-only, reverting one commit undoes it. Later stages that add value objects (v3 contracts, v4 analytics) can copy the same pattern. G1 is the fitness function: it runs the properties on every build.

## Decisions

### Q1 Where do the properties live, and how is the expected result computed?
Settled by the Planner as a two-way door inside test code (roles README: the Planner decides two-way doors alone). Recorded so the choice is visible.
- a: existing test classes, independent char-by-char oracle, exhaustive length ranges — follows `Base62Test`, deterministic boundaries
- b: new `*PropertiesTest` classes reusing the production regex string — separate files, weaker oracle
- recommended: a
- decided: a 2026-12-22 Planner (spec station, two-way door)

## Tests

- Edges: alias lengths 0, 3, 4, 32, 33 and 40 come from jqwik's string edge cases and `@StringLength(max = 40)`. The `_` and `-` characters come from `@Chars`. Non-ASCII, whitespace and emoji come from the default `String` arbitrary. Reserved words in every case mix come from the provider. Raw URL length runs 2000-2100 in full. ASCII-form length runs k = 200-250 in full, with the boundary at 225/226.
- Mutation check per task ([REQ-PROP-06]): shift the oracle bound by one locally, see the property fail, revert, and paste the failure in the PR's Evidence.
- The existing examples stay as a second net and are not edited ([REQ-PROP-07]).

## Rollout / rollback

No runtime or deploy change. Rollback is reverting the task commit. `.jqwik-database` is already git-ignored (`.gitignore:40`).

## Spec and doc impact

- `.specs/domains/link-service/design.md`: the Stack paragraph's `Tests:` sentence (task 3).
- `.specs/domains/link-service/requirements.md`: no change. [REQ-LINK-02] and [REQ-LINK-03] keep their meaning, and their evidence still points at the same test files.
- External docs: none.
