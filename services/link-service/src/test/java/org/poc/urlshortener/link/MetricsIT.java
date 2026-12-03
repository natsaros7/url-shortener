package org.poc.urlshortener.link;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.boot.test.context.SpringBootTest.WebEnvironment.RANDOM_PORT;

import org.junit.jupiter.api.Test;
import org.springframework.boot.micrometer.metrics.test.autoconfigure.AutoConfigureMetrics;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpStatus;
import org.springframework.web.client.RestClient;

@SpringBootTest(webEnvironment = RANDOM_PORT)
@AutoConfigureMetrics // Boot disables metrics export in tests by default
@Import(TestcontainersConfiguration.class)
class MetricsIT {

    @LocalServerPort
    private int port;

    @Test
    void should_exposePrometheusMetrics_when_scraped() {
        final var client = RestClient.create("http://localhost:" + port);
        client.get().uri("/actuator/health").retrieve().toBodilessEntity();

        final var response = client.get().uri("/actuator/prometheus").retrieve().toEntity(String.class);

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.OK);
        assertThat(response.getBody())
                .contains("http_server_requests_seconds_bucket")
                .contains("hikaricp_connections_pending")
                .contains("tomcat_threads_busy_threads")
                .contains("application=\"link-service\"");
    }
}
