package org.poc.urlshortener.link.application.port.out;

import java.time.Duration;
import java.time.Instant;
import java.util.Optional;
import org.poc.urlshortener.link.domain.ShortCode;
import org.poc.urlshortener.link.domain.TargetUrl;

public interface LinkCache {

    /**
     * Returns empty on a miss <b>or</b> on a cache error: the caller reads the repository and never sees a cache failure.
     */
    Optional<CachedLink> get(ShortCode code);

    /** Stores a link; {@code expiresAt} is null when the link never expires. Never throws on a cache error. */
    void put(ShortCode code, TargetUrl target, Instant expiresAt, Duration ttl);

    /** Stores an absent marker for an unknown code. Never throws on a cache error. */
    void putAbsent(ShortCode code, Duration ttl);
}
