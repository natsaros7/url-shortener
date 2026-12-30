# Pass-list: Task 2, TargetUrl length-boundary properties

Scope: `TargetUrlTest.java` only (`services/link-service/src/test/java/org/poc/urlshortener/link/domain/`).

1. [REQ-PROP-07] The diff touches only `TargetUrlTest.java`. No file under `src/main` changes, and `ShortCodeTest.java` and the spec docs are not changed by this task.

2. [REQ-PROP-07] Every existing `@Test` and `@ParameterizedTest` method in `TargetUrlTest` is unchanged. The diff only adds lines, apart from the imports the new code needs.

3. [REQ-PROP-06] The test class declares `PREFIX = "https://example.com/"` (20 characters) and `LIMIT = 2048` as its own constants. `LIMIT` is a literal and does not reference `TargetUrl.MAX_LENGTH` or any other production symbol.

4. [REQ-PROP-04] A `@Property` method named `should_acceptOnlyUpTo2048_when_rawLengthVaries` exists. It uses `generation = GenerationMode.EXHAUSTIVE` and a `@ForAll @IntRange(min = 2000, max = 2100) int` parameter, so it covers all 101 lengths.

5. [REQ-PROP-04] The property builds `PREFIX` plus `length - 20` path characters, all from `[a-z0-9]`. It asserts the built string has exactly `length` characters before calling `TargetUrl.of`.

6. [REQ-PROP-04] When `length <= LIMIT`, the property asserts that `TargetUrl.of(raw, …)` is accepted and that the accepted value's `toString()` equals `raw`.

7. [REQ-PROP-04] When `length > LIMIT`, the property asserts that `TargetUrl.of` throws `InvalidLinkException`, and not some other exception type.

8. [REQ-PROP-05] A `@Property` method named `should_acceptOnlyUpTo2048Encoded_when_nonAsciiCountVaries` exists. It uses `generation = GenerationMode.EXHAUSTIVE` and a `@ForAll @IntRange(min = 200, max = 250) int` parameter, so it covers all 51 counts.

9. [REQ-PROP-05] The property builds `PREFIX + "€".repeat(count)`. Its oracle is `20 + 9 * count <= LIMIT`, which is true up to count 225 and false from count 226. It does not call `URI`, `toASCIIString` or any production code to work out the expected result.

10. [REQ-PROP-05] When the oracle is true, the property asserts that `TargetUrl.of` accepts the input. When it is false, the property asserts that `InvalidLinkException` is thrown.

11. [REQ-PROP-06] Neither oracle predicate in `TargetUrlTest` uses a regex (`Pattern`, `matches`, `replaceAll` or similar). Neither calls `TargetUrl`, `ShortCode` or any other `src/main` code to compute the expected outcome. The only production call in each property is the one under test, `TargetUrl.of`.

12. [REQ-PROP-06] Each boundary is checked by the oracle comparison itself. Changing `LIMIT` from 2048 to 2047 makes the 2048 case in property 1 disagree with production, so property 1 fails (seen at the maintainer's re-gate: it failed at length 2048). Property 2 moves in steps of 9 characters (2045 at count 225, 2054 at 226), so it pins the encoded-length check only to somewhere in 2045-2053. The oracle is not tautological.

13. [REQ-PROP-07] Neither property sets `tries` above 1000. Each either omits `tries` or sets a value no greater than the range size.

14. [REQ-PROP-04, REQ-PROP-05, REQ-PROP-07] G1 is green at the head: the module's tests compile, and the two new properties and all existing `TargetUrlTest` tests pass. The gates line, `- gates at <sha>: rc 0 (run by specter-run)`, is the evidence. The mutation run in [REQ-PROP-06] is done by the maintainer at the re-gate on the Mac and is not required in this task's PR.
