package org.poc.urlshortener.link.application.port.out;

import java.time.Instant;
import org.poc.urlshortener.link.domain.TargetUrl;

/** A cache lookup result: a link, or the marker that the code is unknown. */
public sealed interface CachedLink permits CachedLink.Found, CachedLink.Absent {

    /** {@code expiresAt} is null when the link never expires. */
    record Found(TargetUrl target, Instant expiresAt) implements CachedLink {
    }

    record Absent() implements CachedLink {
    }
}
