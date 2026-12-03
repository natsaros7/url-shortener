package org.poc.urlshortener.link.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Instant;
import org.junit.jupiter.api.Test;

class LinkTest {

    private static final Instant T0 = Instant.parse("2026-01-01T00:00:00Z");
    private static final TargetUrl TARGET = TargetUrl.of("https://example.com", "localhost");

    private static Link link(final Instant expiresAt) {
        return new Link(new ShortCode("abcd"), TARGET, CodeOrigin.CUSTOM, T0, expiresAt);
    }

    @Test
    void should_returnTarget_when_noExpiry() {
        final var link = link(null);
        assertThat(link.expiry()).isEmpty();
        assertThat(link.resolve(T0.plusSeconds(1_000_000))).isEqualTo(TARGET);
    }

    @Test
    void should_returnTarget_when_beforeExpiry() {
        final var link = link(T0.plusSeconds(10));
        assertThat(link.expiry()).contains(T0.plusSeconds(10));
        assertThat(link.resolve(T0.plusSeconds(9))).isEqualTo(TARGET);
    }

    @Test
    void should_throwExpired_when_nowEqualsExpiry() {
        assertThatThrownBy(() -> link(T0.plusSeconds(10)).resolve(T0.plusSeconds(10)))
                .isInstanceOf(LinkExpiredException.class);
    }

    @Test
    void should_throwExpired_when_afterExpiry() {
        assertThatThrownBy(() -> link(T0.plusSeconds(10)).resolve(T0.plusSeconds(11)))
                .isInstanceOf(LinkExpiredException.class);
    }
}
