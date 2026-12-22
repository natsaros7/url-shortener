package org.poc.urlshortener.link;

import static org.assertj.core.api.Assertions.assertThat;
import static org.awaitility.Awaitility.await;
import static org.springframework.boot.test.context.SpringBootTest.WebEnvironment.RANDOM_PORT;

import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.Timer;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpClient.Redirect;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpResponse.BodyHandlers;
import java.time.Duration;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.micrometer.metrics.test.autoconfigure.AutoConfigureMetrics;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.TestPropertySource;
import org.springframework.web.client.RestClient;

@SpringBootTest(webEnvironment = RANDOM_PORT)
@AutoConfigureMetrics
@Import(TestcontainersConfiguration.class)
// a short negative TTL so the create-after-miss bound can be shown in seconds (REQ-CACHE-05)
@TestPropertySource(properties = "app.cache.negative-ttl=3s")
class RedirectCacheIT {

    private static final String URL = "https://example.com/cached";

    @LocalServerPort
    private int port;

    @Autowired
    private MeterRegistry registry;

    private RestClient client() {
        return RestClient.create("http://localhost:" + port);
    }

    private HttpResponse<String> get(final String path) throws Exception {
        return HttpClient.newBuilder().followRedirects(Redirect.NEVER).build().send(
                HttpRequest.newBuilder(URI.create("http://localhost:" + port + path)).build(),
                BodyHandlers.ofString());
    }

    private String createGenerated() {
        final var created = client().post().uri("/api/links").body(Map.of("url", URL)).retrieve()
                .toBodilessEntity();
        return created.getHeaders().getLocation().getPath();
    }

    private void createAlias(final String alias) {
        client().post().uri("/api/links").body(Map.of("url", URL, "alias", alias)).retrieve().toBodilessEntity();
    }

    private long connectionAcquisitions() {
        return registry.find("hikaricp.connections.acquire").timers().stream().mapToLong(Timer::count).sum();
    }

    private double cacheCount(final String result) {
        return registry.counter("link.cache.requests", "result", result).count();
    }

    @Test
    void should_notAcquireConnection_when_cacheHit() throws Exception {
        final var path = createGenerated();
        // warm-up: a miss reads Postgres once and fills the cache
        assertThat(get(path).statusCode()).isEqualTo(302);
        final var acquisitionsBefore = connectionAcquisitions();
        final var hitsBefore = cacheCount("hit");

        final var response = get(path);

        assertThat(response.statusCode()).isEqualTo(302);
        assertThat(response.headers().firstValue("Location")).contains(URL);
        assertThat(cacheCount("hit")).isEqualTo(hitsBefore + 1); // proves a hit, not a vacuous pass
        assertThat(connectionAcquisitions()).isEqualTo(acquisitionsBefore);
    }

    @Test
    void should_redirect_when_negativeTtlPassesAfterCreate() throws Exception {
        final var alias = "neg-" + UUID.randomUUID().toString().substring(0, 8);
        final var path = "/" + alias;

        assertThat(get(path).statusCode()).isEqualTo(404); // (a) the absent marker is written
        createAlias(alias); // (b)
        // the marker still serves 404 right after the create, so the bound below is not vacuous
        assertThat(get(path).statusCode()).isEqualTo(404);

        // (c) 302 within the negative TTL (3 s) plus a margin
        await().atMost(Duration.ofSeconds(5)).pollInterval(Duration.ofMillis(100)).untilAsserted(() -> {
            final var response = get(path);
            assertThat(response.statusCode()).isEqualTo(302);
            assertThat(response.headers().firstValue("Location")).contains(URL);
        });
    }
}
