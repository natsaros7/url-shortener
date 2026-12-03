package org.poc.urlshortener.link.domain;

import java.net.URI;
import java.net.URISyntaxException;

public record TargetUrl(URI value) {

    private static final int MAX_LENGTH = 2048;

    public static TargetUrl of(final String raw, final String ownHost) {
        if (raw == null || raw.isBlank()) {
            throw new InvalidLinkException("url must not be blank");
        }
        final var trimmed = raw.strip();
        if (trimmed.length() > MAX_LENGTH) {
            throw new InvalidLinkException("url must be at most " + MAX_LENGTH + " characters");
        }
        final URI uri;
        try {
            uri = new URI(trimmed);
        } catch (final URISyntaxException e) {
            throw new InvalidLinkException("url is not a valid URI");
        }
        final var scheme = uri.getScheme();
        if (scheme == null || !(scheme.equalsIgnoreCase("http") || scheme.equalsIgnoreCase("https"))) {
            throw new InvalidLinkException("url scheme must be http or https");
        }
        if (uri.getHost() == null) {
            throw new InvalidLinkException("url must have a host");
        }
        if (uri.getHost().equalsIgnoreCase(ownHost)) {
            throw new InvalidLinkException("url must not point to this service");
        }
        return new TargetUrl(uri);
    }
}
