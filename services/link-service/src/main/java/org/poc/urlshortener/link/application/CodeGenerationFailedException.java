package org.poc.urlshortener.link.application;

public class CodeGenerationFailedException extends RuntimeException {

    public CodeGenerationFailedException(final int attempts) {
        super("no free short code after " + attempts + " attempts");
    }
}
