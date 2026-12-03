package org.poc.urlshortener.link.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.NullAndEmptySource;
import org.junit.jupiter.params.provider.ValueSource;

class TargetUrlTest {

    private static final String OWN = "localhost";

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
}
