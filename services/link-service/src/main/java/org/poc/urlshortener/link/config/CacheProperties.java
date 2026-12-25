package org.poc.urlshortener.link.config;

import jakarta.validation.constraints.AssertTrue;
import jakarta.validation.constraints.NotNull;
import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;
import org.springframework.validation.annotation.Validated;

/**
 * Redirect cache TTLs (Q5 a): a link is cached for {@code ttl} at most, bounded by its expiry; an unknown code is
 * cached as absent for {@code negativeTtl}. Both must be positive: a zero TTL would store a key with no expiry.
 */
@ConfigurationProperties("app.cache")
@Validated
public record CacheProperties(
        @NotNull @DefaultValue("PT1H") Duration ttl,
        @NotNull @DefaultValue("PT5S") Duration negativeTtl) {

    @AssertTrue(message = "app.cache.ttl must be positive")
    boolean isTtlPositive() {
        return ttl == null || ttl.isPositive();
    }

    @AssertTrue(message = "app.cache.negative-ttl must be positive")
    boolean isNegativeTtlPositive() {
        return negativeTtl == null || negativeTtl.isPositive();
    }
}
