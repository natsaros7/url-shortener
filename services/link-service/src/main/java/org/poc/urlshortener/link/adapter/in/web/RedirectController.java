package org.poc.urlshortener.link.adapter.in.web;

import org.poc.urlshortener.link.application.port.in.ResolveLinkUseCase;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;

@RestController
class RedirectController {

    private final ResolveLinkUseCase resolveLink;

    RedirectController(final ResolveLinkUseCase resolveLink) {
        this.resolveLink = resolveLink;
    }

    @GetMapping("/{code:[A-Za-z0-9_-]{4,32}}")
    ResponseEntity<Void> redirect(@PathVariable final String code) {
        return ResponseEntity.status(HttpStatus.FOUND).location(resolveLink.resolve(code).value()).build();
    }
}
