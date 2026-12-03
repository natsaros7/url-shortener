package org.poc.urlshortener.link.application;

public class LinkNotFoundException extends RuntimeException {

    public LinkNotFoundException(final String code) {
        super("no link for code: " + code);
    }
}
