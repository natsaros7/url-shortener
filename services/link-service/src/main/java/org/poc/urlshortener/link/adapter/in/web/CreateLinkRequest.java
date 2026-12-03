package org.poc.urlshortener.link.adapter.in.web;

import jakarta.validation.constraints.NotBlank;
import java.time.Instant;

/** alias and expiresAt are optional. */
public record CreateLinkRequest(@NotBlank String url, String alias, Instant expiresAt) {
}
