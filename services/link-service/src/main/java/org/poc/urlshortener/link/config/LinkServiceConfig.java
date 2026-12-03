package org.poc.urlshortener.link.config;

import org.poc.urlshortener.link.application.LinkService;
import org.poc.urlshortener.link.application.port.out.IdGenerator;
import org.poc.urlshortener.link.application.port.out.LinkRepository;
import java.net.URI;
import java.time.Clock;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class LinkServiceConfig {

    // replaced by LinkProperties in Task 5
    @Bean
    LinkService linkService(final LinkRepository repository, final IdGenerator ids, final Clock clock,
            @Value("${app.public-base-url:http://localhost:8080}") final URI publicBaseUrl) {
        return new LinkService(repository, ids, clock, publicBaseUrl.getHost());
    }
}
