package org.poc.urlshortener.link.domain;

public class InvalidLinkException extends RuntimeException {

    public InvalidLinkException(final String reason) {
        super(reason);
    }
}
