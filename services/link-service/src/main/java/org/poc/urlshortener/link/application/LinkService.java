package org.poc.urlshortener.link.application;

import org.poc.urlshortener.link.application.port.in.CreateLinkUseCase;
import org.poc.urlshortener.link.application.port.in.ResolveLinkUseCase;
import org.poc.urlshortener.link.application.port.out.IdGenerator;
import org.poc.urlshortener.link.application.port.out.LinkRepository;
import org.poc.urlshortener.link.domain.CodeOrigin;
import org.poc.urlshortener.link.domain.InvalidLinkException;
import org.poc.urlshortener.link.domain.Link;
import org.poc.urlshortener.link.domain.ShortCode;
import org.poc.urlshortener.link.domain.TargetUrl;
import java.time.Clock;
import org.springframework.transaction.annotation.Transactional;

public class LinkService implements CreateLinkUseCase, ResolveLinkUseCase {

    static final int MAX_CODE_ATTEMPTS = 5;

    private final LinkRepository repository;
    private final IdGenerator ids;
    private final Clock clock;
    private final String ownHost;

    public LinkService(final LinkRepository repository, final IdGenerator ids, final Clock clock,
            final String ownHost) {
        this.repository = repository;
        this.ids = ids;
        this.clock = clock;
        this.ownHost = ownHost;
    }

    @Override
    @Transactional
    public Link create(final CreateLinkCommand command) {
        final var now = clock.instant();
        final var expiresAt = command.expiresAt();
        if (expiresAt != null && !expiresAt.isAfter(now)) {
            throw new InvalidLinkException("expiresAt must be in the future");
        }
        final var target = TargetUrl.of(command.url(), ownHost);
        if (command.alias() != null) {
            final var link = new Link(ShortCode.alias(command.alias()), target, CodeOrigin.CUSTOM, now, expiresAt);
            if (!repository.insert(link)) {
                throw new AliasTakenException(command.alias());
            }
            return link;
        }
        for (int attempt = 0; attempt < MAX_CODE_ATTEMPTS; attempt++) {
            final var link = new Link(ShortCode.generated(ids.nextId()), target, CodeOrigin.GENERATED, now, expiresAt);
            if (repository.insert(link)) {
                return link;
            }
        }
        throw new CodeGenerationFailedException(MAX_CODE_ATTEMPTS);
    }

    @Override
    @Transactional(readOnly = true)
    public TargetUrl resolve(final String rawCode) {
        final var code = ShortCode.parse(rawCode).orElseThrow(() -> new LinkNotFoundException(rawCode));
        return repository.findByCode(code)
                .orElseThrow(() -> new LinkNotFoundException(rawCode))
                .resolve(clock.instant());
    }
}
