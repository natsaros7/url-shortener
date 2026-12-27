package org.poc.urlshortener.link;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.awaitility.Awaitility.await;
import static org.springframework.boot.test.context.SpringBootTest.WebEnvironment.RANDOM_PORT;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpClient.Redirect;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpResponse.BodyHandlers;
import java.time.Duration;
import java.time.Instant;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.poc.urlshortener.link.application.LinkService;
import org.springframework.aop.support.AopUtils;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpStatus;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;

@SpringBootTest(webEnvironment = RANDOM_PORT)
@Import(TestcontainersConfiguration.class)
class LinkApiIT {

    @LocalServerPort
    private int port;
    @Autowired
    private LinkService linkService;

    private RestClient client() {
        return RestClient.create("http://localhost:" + port);
    }

    private HttpStatus post(final Map<String, String> body) {
        return HttpStatus.valueOf(client().post().uri("/api/links").body(body).retrieve().toBodilessEntity()
                .getStatusCode().value());
    }

    @Test
    void should_redirectToTarget_when_linkCreatedThroughApi() throws Exception {
        final var created = client().post().uri("/api/links").body(Map.of("url", "https://example.com/a?b=1"))
                .retrieve().toBodilessEntity();
        final var location = created.getHeaders().getLocation();

        final var response = HttpClient.newBuilder().followRedirects(Redirect.NEVER).build().send(
                HttpRequest.newBuilder(URI.create("http://localhost:" + port + location.getPath())).build(),
                BodyHandlers.discarding());

        assertThat(created.getStatusCode()).isEqualTo(HttpStatus.CREATED);
        assertThat(response.statusCode()).isEqualTo(302);
        assertThat(response.headers().firstValue("Location")).contains("https://example.com/a?b=1");
    }

    @Test
    void should_answer410_when_linkExpiresAfterFirstRedirect() throws Exception {
        final var expiresAt = Instant.now().plusSeconds(2);
        final var created = client().post().uri("/api/links")
                .body(Map.of("url", "https://example.com/expiring", "expiresAt", expiresAt.toString()))
                .retrieve().toBodilessEntity();
        assertThat(created.getStatusCode()).isEqualTo(HttpStatus.CREATED);
        final var path = created.getHeaders().getLocation().getPath();

        final var first = get(path);
        assertThat(first.statusCode()).isEqualTo(302);
        assertThat(first.headers().firstValue("Location")).contains("https://example.com/expiring");

        await().atMost(Duration.ofSeconds(10)).until(() -> Instant.now().isAfter(expiresAt));

        // one request, no polling: a stale cache entry must not turn into a late 302 that a retry hides
        final var expired = get(path);
        assertThat(expired.statusCode()).isEqualTo(410);
        assertThat(expired.body()).contains("Link expired");
    }

    private HttpResponse<String> get(final String path) throws Exception {
        return HttpClient.newBuilder().followRedirects(Redirect.NEVER).build().send(
                HttpRequest.newBuilder(URI.create("http://localhost:" + port + path)).build(),
                BodyHandlers.ofString());
    }

    @Test
    void should_return409_when_sameAliasTwice() {
        final var body = Map.of("url", "https://example.com", "alias", "dup-alias");
        assertThat(post(body)).isEqualTo(HttpStatus.CREATED);

        assertThatThrownBy(() -> post(body)).isInstanceOfSatisfying(HttpClientErrorException.class,
                e -> assertThat(e.getStatusCode().value()).isEqualTo(409));
    }

    @Test
    void should_return400_when_expiryOutOfRange() {
        final var body = Map.of("url", "https://example.com", "expiresAt", "+300000-01-01T00:00:00Z");
        assertThatThrownBy(() -> post(body)).isInstanceOfSatisfying(HttpClientErrorException.class,
                e -> assertThat(e.getStatusCode().value()).isEqualTo(400));
    }

    @Test
    void should_keepActuatorHealthReachable_when_redirectRouteExists() {
        assertThat(client().get().uri("/actuator/health").retrieve().toBodilessEntity().getStatusCode().value())
                .isEqualTo(200);
    }

    @Test
    void should_reportReady_when_databaseIsAvailable() {
        assertThat(client().get().uri("/actuator/health/readiness").retrieve().toBodilessEntity()
                .getStatusCode().value()).isEqualTo(200);
    }

    @Test
    void should_applyTransactions_when_linkServiceWired() {
        assertThat(AopUtils.isAopProxy(linkService)).isTrue();
    }
}
