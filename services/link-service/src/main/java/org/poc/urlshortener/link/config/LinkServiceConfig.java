package org.poc.urlshortener.link.config;

import org.poc.urlshortener.link.application.LinkService;
import org.poc.urlshortener.link.application.port.out.IdGenerator;
import org.poc.urlshortener.link.application.port.out.LinkCache;
import org.poc.urlshortener.link.application.port.out.LinkRepository;
import java.time.Clock;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class LinkServiceConfig {

    @Bean
    LinkService linkService(final LinkRepository repository, final IdGenerator ids, final Clock clock,
            final LinkProperties properties, final LinkCache cache, final CacheProperties cacheProperties) {
        return new LinkService(repository, ids, clock, properties.ownHost(), cache, cacheProperties.ttl(),
                cacheProperties.negativeTtl());
    }
}
