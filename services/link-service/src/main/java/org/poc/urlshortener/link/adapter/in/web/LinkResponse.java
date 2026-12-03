package org.poc.urlshortener.link.adapter.in.web;

import java.time.Instant;

public record LinkResponse(String code, String shortUrl, Instant expiresAt) {
}
