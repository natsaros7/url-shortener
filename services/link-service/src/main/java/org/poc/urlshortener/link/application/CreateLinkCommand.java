package org.poc.urlshortener.link.application;

import java.time.Instant;

/** alias and expiresAt are nullable. */
public record CreateLinkCommand(String url, String alias, Instant expiresAt) {
}
