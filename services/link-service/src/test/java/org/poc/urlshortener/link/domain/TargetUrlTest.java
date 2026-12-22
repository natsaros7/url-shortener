package org.poc.urlshortener.link.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import net.jqwik.api.ForAll;
import net.jqwik.api.GenerationMode;
import net.jqwik.api.Property;
import net.jqwik.api.constraints.IntRange;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.NullAndEmptySource;
import org.junit.jupiter.params.provider.ValueSource;

class TargetUrlTest {

    private static final String OWN = "localhost";
    private static final String PREFIX = "https://example.com/";
    private static final int LIMIT = 2048;
    private static final String PATH_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789";

    @Test
    void should_accept_when_httpsUrl() {
        assertThat(TargetUrl.of("https://example.com/a?b=1", OWN).value().toString())
                .isEqualTo("https://example.com/a?b=1");
    }

    @Test
    void should_accept_when_schemeUppercase() {
        assertThat(TargetUrl.of("HTTP://Example.com/a", OWN).value().toString())
                .isEqualTo("HTTP://Example.com/a");
    }

    @Test
    void should_trim_when_surroundingWhitespace() {
        assertThat(TargetUrl.of("  https://example.com/a \n", OWN).value().toString())
                .isEqualTo("https://example.com/a");
    }

    @ParameterizedTest
    @NullAndEmptySource
    @ValueSource(strings = {"   "})
    void should_reject_when_nullOrBlank(final String raw) {
        assertThatThrownBy(() -> TargetUrl.of(raw, OWN)).isInstanceOf(InvalidLinkException.class);
    }

    @ParameterizedTest
    @ValueSource(strings = {"ftp://example.com/x", "https:///x", "ht tp://x", "example.com/x", "javascript:alert(1)",
            "https://a.example/x\r\nSet-Cookie: a=b"})
    void should_reject_when_notHttpWithHost(final String raw) {
        assertThatThrownBy(() -> TargetUrl.of(raw, OWN)).isInstanceOf(InvalidLinkException.class);
    }

    @Test
    void should_reject_when_longerThan2048() {
        final var raw = "https://example.com/" + "a".repeat(2049 - 20);
        assertThat(raw).hasSize(2049);
        assertThatThrownBy(() -> TargetUrl.of(raw, OWN)).isInstanceOf(InvalidLinkException.class);
    }

    @Test
    void should_reject_when_asciiFormLongerThan2048() {
        final var raw = "https://example.com/" + "\u20ac".repeat(2000);
        assertThatThrownBy(() -> TargetUrl.of(raw, OWN)).isInstanceOf(InvalidLinkException.class);
    }

    @Test
    void should_accept_when_exactly2048() {
        final var raw = "https://example.com/" + "a".repeat(2048 - 20);
        assertThat(TargetUrl.of(raw, OWN).value().toString()).hasSize(2048);
    }

    @Test
    void should_reject_when_hostIsOwnHostAnyCaseAnyPort() {
        assertThatThrownBy(() -> TargetUrl.of("http://LOCALHOST:9999/x", OWN))
                .isInstanceOf(InvalidLinkException.class);
    }

    @Test
    void should_reject_when_hostIsOwnHostWithTrailingDot() {
        assertThatThrownBy(() -> TargetUrl.of("http://localhost./x", OWN))
                .isInstanceOf(InvalidLinkException.class);
    }

    @Test
    void should_throwNpe_when_ownHostNull() {
        assertThatThrownBy(() -> TargetUrl.of("https://example.com", null))
                .isInstanceOf(NullPointerException.class);
    }

    @Property(generation = GenerationMode.EXHAUSTIVE)
    void should_acceptOnlyUpTo2048_when_rawLengthVaries(@ForAll @IntRange(min = 2000, max = 2100) final int length) {
        final var raw = PREFIX + pathOfLength(length - PREFIX.length());
        assertThat(raw).hasSize(length);
        if (length <= LIMIT) {
            assertThat(TargetUrl.of(raw, OWN).value().toString()).isEqualTo(raw);
        } else {
            assertThatThrownBy(() -> TargetUrl.of(raw, OWN)).isInstanceOf(InvalidLinkException.class);
        }
    }

    @Property(generation = GenerationMode.EXHAUSTIVE)
    void should_acceptOnlyUpTo2048Encoded_when_nonAsciiCountVaries(
            @ForAll @IntRange(min = 200, max = 250) final int count) {
        // each euro sign is 3 UTF-8 bytes, percent-encoded as 9 ASCII characters
        final var raw = PREFIX + "\u20ac".repeat(count);
        if (20 + 9 * count <= LIMIT) {
            assertThatCode(() -> TargetUrl.of(raw, OWN)).doesNotThrowAnyException();
        } else {
            assertThatThrownBy(() -> TargetUrl.of(raw, OWN)).isInstanceOf(InvalidLinkException.class);
        }
    }

    private static String pathOfLength(final int n) {
        final var sb = new StringBuilder(n);
        for (int i = 0; i < n; i++) {
            sb.append(PATH_CHARS.charAt(i % PATH_CHARS.length()));
        }
        return sb.toString();
    }
}
