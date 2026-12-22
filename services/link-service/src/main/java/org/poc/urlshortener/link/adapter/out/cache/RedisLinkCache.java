package org.poc.urlshortener.link.adapter.out.cache;

import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import java.net.URI;
import java.time.Duration;
import java.time.Instant;
import java.util.Optional;
import org.poc.urlshortener.link.application.port.out.CachedLink;
import org.poc.urlshortener.link.application.port.out.LinkCache;
import org.poc.urlshortener.link.domain.ShortCode;
import org.poc.urlshortener.link.domain.TargetUrl;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Component;

/**
 * Value format: {@code <expiresAt epoch millis, or 0>|<target URL>} for a link, {@code -} for an absent marker.
 * Every Redis failure is counted as {@code result=error} and turned into a miss, so the redirect falls back to Postgres.
 */
@Component
class RedisLinkCache implements LinkCache {

    private static final Logger LOG = LoggerFactory.getLogger(RedisLinkCache.class);
    private static final String KEY_PREFIX = "link:";
    private static final String ABSENT = "-";
    private static final long LOG_INTERVAL_NANOS = Duration.ofSeconds(10).toNanos();

    private final StringRedisTemplate redis;
    private final Counter hits;
    private final Counter negativeHits;
    private final Counter misses;
    private final Counter errors;
    private boolean logged;
    private long lastLogNanos;
    private long failuresSinceLog;

    RedisLinkCache(final StringRedisTemplate redis, final MeterRegistry registry) {
        this.redis = redis;
        this.hits = outcome(registry, "hit");
        this.negativeHits = outcome(registry, "negative_hit");
        this.misses = outcome(registry, "miss");
        this.errors = outcome(registry, "error");
    }

    private static Counter outcome(final MeterRegistry registry, final String result) {
        return Counter.builder("link.cache.requests")
                .description("Link cache lookups and failures, by outcome")
                .tag("result", result)
                .register(registry);
    }

    @Override
    public Optional<CachedLink> get(final ShortCode code) {
        final String value;
        try {
            value = redis.opsForValue().get(key(code));
        } catch (final DataAccessException e) {
            recordError("get", e);
            return Optional.empty();
        }
        if (value == null) {
            misses.increment();
            return Optional.empty();
        }
        if (ABSENT.equals(value)) {
            negativeHits.increment();
            return Optional.of(new CachedLink.Absent());
        }
        return decode(value);
    }

    @Override
    public void put(final ShortCode code, final TargetUrl target, final Instant expiresAt, final Duration ttl) {
        if (!ttl.isPositive()) {
            return; // without a positive TTL the key would have no expiry: write nothing
        }
        final long expiresMillis = expiresAt == null ? 0 : expiresAt.toEpochMilli();
        write("put", key(code), expiresMillis + "|" + target.value().toString(), ttl);
    }

    @Override
    public void putAbsent(final ShortCode code, final Duration ttl) {
        if (!ttl.isPositive()) {
            return;
        }
        write("putAbsent", key(code), ABSENT, ttl);
    }

    private Optional<CachedLink> decode(final String value) {
        final int separator = value.indexOf('|');
        try {
            if (separator < 0) {
                throw new IllegalArgumentException("stored link has no separator");
            }
            final long expiresMillis = Long.parseLong(value.substring(0, separator));
            final var target = new TargetUrl(URI.create(value.substring(separator + 1)));
            final Instant expiresAt = expiresMillis == 0 ? null : Instant.ofEpochMilli(expiresMillis);
            hits.increment();
            return Optional.of(new CachedLink.Found(target, expiresAt));
        } catch (final IllegalArgumentException e) {
            // NumberFormatException and URISyntaxException-wrapping IAE: a value this adapter did not write
            recordError("get", e);
            return Optional.empty();
        }
    }

    private void write(final String operation, final String key, final String value, final Duration ttl) {
        try {
            redis.opsForValue().set(key, value, ttl);
        } catch (final DataAccessException e) {
            recordError(operation, e);
        }
    }

    private static String key(final ShortCode code) {
        return KEY_PREFIX + code.value();
    }

    /** First failure at WARN, then at most one WARN per 10 s with the count since the last line. */
    private synchronized void recordError(final String operation, final RuntimeException e) {
        errors.increment();
        failuresSinceLog++;
        final long now = System.nanoTime();
        if (logged && now - lastLogNanos < LOG_INTERVAL_NANOS) {
            return;
        }
        LOG.warn("link cache {} failed, serving from Postgres ({} failure(s) since the last line): {}",
                operation, failuresSinceLog, e.toString());
        logged = true;
        lastLogNanos = now;
        failuresSinceLog = 0;
    }
}
