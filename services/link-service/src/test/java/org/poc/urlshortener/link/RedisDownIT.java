package org.poc.urlshortener.link;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.boot.test.context.SpringBootTest.WebEnvironment.RANDOM_PORT;

import io.micrometer.core.instrument.MeterRegistry;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpClient.Redirect;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse.BodyHandlers;
import java.time.Duration;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.micrometer.metrics.test.autoconfigure.AutoConfigureMetrics;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.annotation.Bean;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.web.client.RestClient;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.postgresql.PostgreSQLContainer;

/**
 * Redis is stopped mid-test. It has its own containers and Spring context, so the singleton Redis in
 * {@link TestcontainersConfiguration} is never stopped for the other ITs (REQ-CACHE-06).
 * The nested {@link TestConfiguration} is used in addition to the application's configuration.
 */
@SpringBootTest(webEnvironment = RANDOM_PORT)
@AutoConfigureMetrics
@DirtiesContext
class RedisDownIT {

    private static final String URL = "https://example.com/redis-down";

    @TestConfiguration(proxyBeanMethods = false)
    static class OwnContainers {

        @Bean
        @ServiceConnection
        PostgreSQLContainer ownPostgresContainer() {
            return new PostgreSQLContainer("postgres:19.0");
        }

        @Bean
        @ServiceConnection(name = "redis")
        GenericContainer<?> ownRedisContainer() {
            return new GenericContainer<>("redis:8.2-alpine").withExposedPorts(6379);
        }
    }

    @LocalServerPort
    private int port;

    @Autowired
    private MeterRegistry registry;

    @Autowired
    @Qualifier("ownRedisContainer")
    private GenericContainer<?> redis;

    private RestClient client() {
        return RestClient.create("http://localhost:" + port);
    }

    @Test
    void should_redirectFromPostgres_when_redisDown() throws Exception {
        final var created = client().post().uri("/api/links").body(Map.of("url", URL)).retrieve()
                .toBodilessEntity();
        final var path = created.getHeaders().getLocation().getPath();
        final var errorsBefore = registry.counter("link.cache.requests", "result", "error").count();

        redis.stop();

        final var started = System.nanoTime();
        final var response = HttpClient.newBuilder().followRedirects(Redirect.NEVER).build().send(
                HttpRequest.newBuilder(URI.create("http://localhost:" + port + path)).build(),
                BodyHandlers.discarding());
        final var elapsed = Duration.ofNanos(System.nanoTime() - started);

        assertThat(response.statusCode()).isEqualTo(302);
        assertThat(response.headers().firstValue("Location")).contains(URL);
        assertThat(registry.counter("link.cache.requests", "result", "error").count())
                .isGreaterThan(errorsBefore);
        // command timeout is 50 ms (application.yml): a hung Redis must not hold the request (REQ-CACHE-06)
        assertThat(elapsed).isLessThan(Duration.ofSeconds(2));
        assertThat(client().get().uri("/actuator/health").retrieve().body(String.class)).contains("UP");
        assertThat(client().get().uri("/actuator/health/readiness").retrieve().body(String.class)).contains("UP");
    }
}
