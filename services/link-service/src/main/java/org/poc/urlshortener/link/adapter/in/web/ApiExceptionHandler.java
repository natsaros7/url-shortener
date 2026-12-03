package org.poc.urlshortener.link.adapter.in.web;

import org.poc.urlshortener.link.application.AliasTakenException;
import org.poc.urlshortener.link.application.CodeGenerationFailedException;
import org.poc.urlshortener.link.application.LinkNotFoundException;
import org.poc.urlshortener.link.domain.InvalidLinkException;
import org.poc.urlshortener.link.domain.LinkExpiredException;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.ProblemDetail;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.request.WebRequest;
import org.springframework.web.servlet.resource.NoResourceFoundException;
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler;

/**
 * Maps only the known domain failures; anything else stays a 500. The base class turns Spring's own
 * 400/404/405 into problem details. 404 and 410 use fixed text because the path is user input.
 */
@RestControllerAdvice
class ApiExceptionHandler extends ResponseEntityExceptionHandler {

    @ExceptionHandler(InvalidLinkException.class)
    ProblemDetail invalid(final InvalidLinkException e) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.BAD_REQUEST, e.getMessage());
    }

    @ExceptionHandler(AliasTakenException.class)
    ProblemDetail aliasTaken(final AliasTakenException e) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.CONFLICT, "Alias already taken");
    }

    @ExceptionHandler(LinkNotFoundException.class)
    ProblemDetail notFound(final LinkNotFoundException e) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.NOT_FOUND, "Link not found");
    }

    @ExceptionHandler(LinkExpiredException.class)
    ProblemDetail expired(final LinkExpiredException e) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.GONE, "Link expired");
    }

    @ExceptionHandler(CodeGenerationFailedException.class)
    ProblemDetail generationFailed(final CodeGenerationFailedException e) {
        return ProblemDetail.forStatusAndDetail(HttpStatus.SERVICE_UNAVAILABLE, "Could not generate a code, retry");
    }

    @Override
    protected ResponseEntity<Object> handleNoResourceFoundException(final NoResourceFoundException ex,
            final HttpHeaders headers, final HttpStatusCode status, final WebRequest request) {
        return createResponseEntity(ProblemDetail.forStatusAndDetail(HttpStatus.NOT_FOUND, "Link not found"),
                headers, status, request);
    }
}
