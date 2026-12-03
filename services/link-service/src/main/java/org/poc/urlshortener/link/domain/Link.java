package org.poc.urlshortener.link.domain;

import java.time.Instant;
import java.util.Optional;

public record Link(ShortCode code, TargetUrl target, CodeOrigin origin, Instant createdAt, Instant expiresAt) {

    public Optional<Instant> expiry() {
        return Optional.ofNullable(expiresAt);
    }

    public TargetUrl resolve(final Instant now) {
        if (expiresAt != null && !now.isBefore(expiresAt)) {
            throw new LinkExpiredException(code);
        }
        return target;
    }
}
