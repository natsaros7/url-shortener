package org.poc.urlshortener.link.config;

import jakarta.validation.constraints.AssertTrue;
import jakarta.validation.constraints.NotNull;
import java.net.URI;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

@ConfigurationProperties("app")
@Validated
public record LinkProperties(@NotNull URI publicBaseUrl) {

    // "localhost:8080" parses as a URI with no host; fail at startup, not on the first request
    @AssertTrue(message = "public-base-url must be absolute with a host, e.g. http://localhost:8080")
    boolean isPublicBaseUrlWithHost() {
        return publicBaseUrl == null || publicBaseUrl.getHost() != null;
    }

    public String ownHost() {
        return publicBaseUrl.getHost();
    }

    public String shortUrl(final String code) {
        final var base = publicBaseUrl.toString();
        return (base.endsWith("/") ? base : base + "/") + code;
    }
}
