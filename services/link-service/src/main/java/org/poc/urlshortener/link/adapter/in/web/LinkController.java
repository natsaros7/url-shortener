package org.poc.urlshortener.link.adapter.in.web;

import jakarta.validation.Valid;
import java.net.URI;
import org.poc.urlshortener.link.application.CreateLinkCommand;
import org.poc.urlshortener.link.application.port.in.CreateLinkUseCase;
import org.poc.urlshortener.link.config.LinkProperties;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
class LinkController {

    private final CreateLinkUseCase createLink;
    private final LinkProperties properties;

    LinkController(final CreateLinkUseCase createLink, final LinkProperties properties) {
        this.createLink = createLink;
        this.properties = properties;
    }

    @PostMapping("/api/links")
    ResponseEntity<LinkResponse> create(@Valid @RequestBody final CreateLinkRequest request) {
        final var link = createLink.create(new CreateLinkCommand(request.url(), request.alias(), request.expiresAt()));
        final var shortUrl = properties.shortUrl(link.code().value());
        return ResponseEntity.created(URI.create(shortUrl))
                .body(new LinkResponse(link.code().value(), shortUrl, link.expiresAt()));
    }
}
