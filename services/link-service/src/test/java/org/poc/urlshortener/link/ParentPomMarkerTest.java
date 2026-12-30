package org.poc.urlshortener.link;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.fail;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.Optional;
import org.junit.jupiter.api.Test;

class ParentPomMarkerTest {

    private static final String MARKER_PATH = "services/link-service/parent-pom.sha256";

    private static final String OTHER_HASH = "0".repeat(64);

    @Test
    void should_pass_when_markerMatchesPom() throws NoSuchAlgorithmException {
        final byte[] pom = "parent A".getBytes(StandardCharsets.UTF_8);

        assertThat(mismatch(pom, sha256Hex(pom))).isEmpty();
    }

    @Test
    void should_fail_when_pomChanged() throws NoSuchAlgorithmException {
        final byte[] markedPom = "parent A".getBytes(StandardCharsets.UTF_8);
        final byte[] changedPom = "parent B".getBytes(StandardCharsets.UTF_8);

        final Optional<String> result = mismatch(changedPom, sha256Hex(markedPom));

        assertThat(result).isPresent();
        assertMessageGuidesFix(result.orElseThrow());
    }

    @Test
    void should_fail_when_markerStale() {
        final byte[] pom = "parent A".getBytes(StandardCharsets.UTF_8);

        final Optional<String> result = mismatch(pom, OTHER_HASH);

        assertThat(result).isPresent();
        assertMessageGuidesFix(result.orElseThrow());
    }

    @Test
    void should_matchRootPom_when_readingRepoFiles() throws IOException, NoSuchAlgorithmException {
        final Path moduleDir = Path.of(System.getProperty("user.dir"));
        final byte[] pom = readRequired(moduleDir.resolve("../../pom.xml").normalize());
        final String marker = new String(readRequired(moduleDir.resolve("parent-pom.sha256")),
                StandardCharsets.UTF_8);

        final Optional<String> result = mismatch(pom, marker);

        assertThat(result).as(result.orElse("")).isEmpty();
    }

    /** Empty when the SHA-256 of {@code pom} equals the marker (surrounding whitespace ignored); otherwise the failure message. */
    static Optional<String> mismatch(final byte[] pom, final String marker) {
        final String expected = marker.strip();
        final String found;
        try {
            found = sha256Hex(pom);
        } catch (final NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 is required by every JDK", e);
        }
        if (found.equals(expected)) {
            return Optional.empty();
        }
        return Optional.of("The root pom.xml changed and link-service is not marked for release. "
                + "Expected marker " + expected + ", found " + found + ". "
                + "From the repo root, run: sha256sum pom.xml | cut -d' ' -f1 > " + MARKER_PATH
                + " (macOS: shasum -a 256 in place of sha256sum). "
                + "Then commit " + MARKER_PATH + " as 'fix(deps): release link-service for root pom change', "
                + "or as 'chore: ...' when the root pom edit needs no release.");
    }

    static String sha256Hex(final byte[] bytes) throws NoSuchAlgorithmException {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
    }

    private static void assertMessageGuidesFix(final String message) {
        assertThat(message)
                .contains("sha256sum pom.xml")
                .contains(MARKER_PATH)
                .contains("fix(deps)");
    }

    private static byte[] readRequired(final Path file) throws IOException {
        if (!Files.exists(file)) {
            fail("Required file not found: " + file);
        }
        return Files.readAllBytes(file);
    }
}
