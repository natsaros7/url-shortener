package org.poc.urlshortener.link.domain;

public class LinkExpiredException extends RuntimeException {

    public LinkExpiredException(final ShortCode code) {
        super("link expired: " + code.value());
    }
}
