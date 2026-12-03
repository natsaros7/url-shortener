package org.poc.urlshortener.link.application;

public class AliasTakenException extends RuntimeException {

    public AliasTakenException(final String alias) {
        super("alias already taken: " + alias);
    }
}
