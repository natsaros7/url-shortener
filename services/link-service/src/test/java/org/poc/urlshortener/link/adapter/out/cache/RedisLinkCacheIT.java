package org.poc.urlshortener.link.adapter.out.cache;

import static org.assertj.core.api.Assertions.assertThat;

import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import java.io.IOException;
import java.net.ServerSocket;
import java.net.URI;
import java.time.Duration;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import org.poc.urlshortener.link.TestcontainersConfiguration;
import org.poc.urlshortener.link.application.port.out.CachedLink;
import org.poc.urlshortener.link.application.port.out.LinkCache;
import org.poc.urlshortener.link.domain.ShortCode;
import org.poc.urlshortener.link.domain.TargetUrl;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.micrometer.metrics.test.autoconfigure.AutoConfigureMetrics;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.data.redis.connection.RedisStandaloneConfiguration;
import org.springframework.data.redis.connection.lettuce.LettuceClientConfiguration;
import org.springframework.data.redis.connection.lettuce.LettuceConnectionFactory;
import org.springframework.data.redis.core.StringRedisTemplate;

@SpringBootTest
@AutoConfigureMetrics
@Import(TestcontainersConfiguration.class)
class RedisLinkCacheIT {

    private static final Duration TTL = Duration.ofMinutes(10);
    private static final Duration NEGATIVE_TTL = Duration.ofSeconds(5);

    @Autowired
    private LinkCache cache;

    @Autowired
    private StringRedisTemplate redis;

    @Autowired
    private MeterRegistry registry;

    private static ShortCode freshCode() {
        return new ShortCode("t" + UUID.randomUUID().toString().substring(0, 8));
    }

    private double count(final String result) {
        return registry.counter("link.cache.requests", "result", result).count();
    }

    @Test
    void should_roundTripLink_when_urlHasQueryFragmentAndExpiryIsSet() {
        final var code = freshCode();
        // java.net.URI rejects a literal '|', so a stored target carries it percent-encoded
        final var target = new TargetUrl(URI.create("https://example.com/a%7Cb?c=1#frag"));
        final var expiresAt = Instant.now().truncatedTo(ChronoUnit.MILLIS).plusSeconds(3600);

        cache.put(code, target, expiresAt, TTL);

        assertThat(cache.get(code)).contains(new CachedLink.Found(target, expiresAt));
    }

    @Test
    void should_roundTripWithoutExpiry_when_expiresAtIsNull() {
        final var code = freshCode();
        final var target = new TargetUrl(URI.create("https://example.com/forever"));

        cache.put(code, target, null, TTL);

        assertThat(cache.get(code)).contains(new CachedLink.Found(target, null));
    }

    @Test
    void should_storeRawValueInFormat_when_put() {
        final var code = freshCode();
        final var expiresAt = Instant.ofEpochMilli(4_102_444_800_000L);

        cache.put(code, new TargetUrl(URI.create("https://example.com/x%7Cy")), expiresAt, TTL);

        assertThat(redis.opsForValue().get("link:" + code.value()))
                .isEqualTo("4102444800000|https://example.com/x%7Cy");
    }

    @Test
    void should_setTtl_when_put() {
        final var code = freshCode();

        cache.put(code, new TargetUrl(URI.create("https://example.com/ttl")), null, TTL);

        final var pttl = redis.getExpire("link:" + code.value(), TimeUnit.MILLISECONDS);
        assertThat(pttl).isPositive().isLessThanOrEqualTo(TTL.toMillis());
    }

    @Test
    void should_storeAbsentMarkerWithTtl_when_putAbsent() {
        final var code = freshCode();

        cache.putAbsent(code, NEGATIVE_TTL);

        assertThat(cache.get(code)).contains(new CachedLink.Absent());
        assertThat(redis.opsForValue().get("link:" + code.value())).isEqualTo("-");
        final var pttl = redis.getExpire("link:" + code.value(), TimeUnit.MILLISECONDS);
        assertThat(pttl).isPositive().isLessThanOrEqualTo(NEGATIVE_TTL.toMillis());
    }

    @Test
    void should_countMissAndReturnEmpty_when_keyNeverWritten() {
        final var before = count("miss");

        assertThat(cache.get(freshCode())).isEmpty();

        assertThat(count("miss")).isEqualTo(before + 1);
    }

    @Test
    void should_countHitAndNegativeHit_when_entriesRead() {
        final var found = freshCode();
        final var absent = freshCode();
        cache.put(found, new TargetUrl(URI.create("https://example.com/h")), null, TTL);
        cache.putAbsent(absent, NEGATIVE_TTL);
        final var hitsBefore = count("hit");
        final var negativeBefore = count("negative_hit");

        cache.get(found);
        cache.get(absent);

        assertThat(count("hit")).isEqualTo(hitsBefore + 1);
        assertThat(count("negative_hit")).isEqualTo(negativeBefore + 1);
    }

    @Test
    void should_countErrorAndReturnEmpty_when_storedValueMalformed() {
        final var code = freshCode();
        redis.opsForValue().set("link:" + code.value(), "no-separator-here");
        final var before = count("error");

        final Optional<CachedLink> result = cache.get(code);

        assertThat(result).isEmpty();
        assertThat(count("error")).isEqualTo(before + 1);
    }

    @Test
    void should_returnEmptyWithoutThrowing_when_redisUnreachable() throws IOException {
        final var unreachable = new SimpleMeterRegistry();
        final var factory = new LettuceConnectionFactory(
                new RedisStandaloneConfiguration("localhost", freeLocalPort()),
                LettuceClientConfiguration.builder().commandTimeout(Duration.ofMillis(200)).build());
        factory.afterPropertiesSet();
        try {
            final var failing = new RedisLinkCache(new StringRedisTemplate(factory), unreachable);
            final var code = freshCode();

            assertThat(failing.get(code)).isEmpty();
            failing.put(code, new TargetUrl(URI.create("https://example.com/down")), null, TTL);
            failing.putAbsent(code, NEGATIVE_TTL);

            assertThat(unreachable.counter("link.cache.requests", "result", "error").count()).isEqualTo(3);
        } finally {
            factory.destroy();
        }
    }

    private static int freeLocalPort() throws IOException {
        try (var socket = new ServerSocket(0)) {
            return socket.getLocalPort();
        }
    }
}
