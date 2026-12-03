package org.poc.urlshortener.link;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.boot.test.context.SpringBootTest.WebEnvironment.RANDOM_PORT;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpStatus;
import org.springframework.web.client.RestClient;

@SpringBootTest(webEnvironment = RANDOM_PORT)
@Import(TestcontainersConfiguration.class)
class LinkServiceApplicationIT {

    @LocalServerPort
    private int port;

    @Test
    void should_startAndReportUp_when_databaseIsAvailable() {
        final var response = RestClient.create("http://localhost:" + port)
                .get().uri("/actuator/health").retrieve().toEntity(String.class);

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.OK);
        // probes.enabled adds a "groups" member to the body, so match the status member only
        assertThat(response.getBody()).contains("\"status\":\"UP\"");
    }
}
