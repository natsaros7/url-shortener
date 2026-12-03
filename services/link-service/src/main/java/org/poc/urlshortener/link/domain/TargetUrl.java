package org.poc.urlshortener.link.domain;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.Objects;

public record TargetUrl(URI value) {

    private static final int MAX_LENGTH = 2048;

    public static TargetUrl of(final String raw, final String ownHost) {
        Objects.requireNonNull(ownHost, "ownHost");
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
        // shortcut: IDN and underscore hosts are rejected as "no host" (java.net.URI), accept via IDN.toASCII if users need them
        if (uri.getHost() == null) {
            throw new InvalidLinkException("url must have a host");
        }
        final var host = uri.getHost();
        final var bareHost = host.endsWith(".") ? host.substring(0, host.length() - 1) : host;
        if (bareHost.equalsIgnoreCase(ownHost)) {
            throw new InvalidLinkException("url must not point to this service");
        }
        return new TargetUrl(uri);
    }
}
