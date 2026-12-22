package org.poc.urlshortener.link.application;

import org.poc.urlshortener.link.application.port.in.CreateLinkUseCase;
import org.poc.urlshortener.link.application.port.in.ResolveLinkUseCase;
import org.poc.urlshortener.link.application.port.out.CachedLink;
import org.poc.urlshortener.link.application.port.out.IdGenerator;
import org.poc.urlshortener.link.application.port.out.LinkCache;
import org.poc.urlshortener.link.application.port.out.LinkRepository;
import org.poc.urlshortener.link.domain.CodeOrigin;
import org.poc.urlshortener.link.domain.InvalidLinkException;
import org.poc.urlshortener.link.domain.Link;
import org.poc.urlshortener.link.domain.LinkExpiredException;
import org.poc.urlshortener.link.domain.ShortCode;
import org.poc.urlshortener.link.domain.TargetUrl;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import org.springframework.transaction.annotation.Transactional;

public class LinkService implements CreateLinkUseCase, ResolveLinkUseCase {

    static final int MAX_CODE_ATTEMPTS = 5;
    // Postgres timestamptz overflows past year 294276; cap at the last instant of 9999
    private static final Instant MAX_EXPIRY = Instant.parse("9999-12-31T23:59:59Z");

    private final LinkRepository repository;
    private final IdGenerator ids;
    private final Clock clock;
    private final String ownHost;
    private final LinkCache cache;
    private final Duration cacheTtl;
    private final Duration negativeCacheTtl;

    public LinkService(final LinkRepository repository, final IdGenerator ids, final Clock clock,
            final String ownHost, final LinkCache cache, final Duration cacheTtl, final Duration negativeCacheTtl) {
        this.repository = repository;
        this.ids = ids;
        this.clock = clock;
        this.ownHost = ownHost;
        this.cache = cache;
        this.cacheTtl = cacheTtl;
        this.negativeCacheTtl = negativeCacheTtl;
    }

    @Override
    @Transactional
    public Link create(final CreateLinkCommand command) {
        final var now = clock.instant();
        final var expiresAt = command.expiresAt();
        if (expiresAt != null && !expiresAt.isAfter(now)) {
            throw new InvalidLinkException("expiresAt must be in the future");
        }
        if (expiresAt != null && expiresAt.isAfter(MAX_EXPIRY)) {
            throw new InvalidLinkException("expiresAt must not be after 9999-12-31T23:59:59Z");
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

    /**
     * Cache-aside, with no transaction (REQ-CACHE-01, ADR 0005): a hit never borrows a connection. A miss runs one
     * autocommit read. The cache never throws (a Redis error is a miss), so a Redis outage falls back to Postgres.
     */
    @Override
    public TargetUrl resolve(final String rawCode) {
        final var code = ShortCode.parse(rawCode).orElseThrow(() -> new LinkNotFoundException(rawCode));
        final var now = clock.instant();
        final var cached = cache.get(code);
        if (cached.isPresent()) {
            return resolveCached(code, cached.get(), now);
        }
        final var found = repository.findByCode(code);
        if (found.isEmpty()) {
            cache.putAbsent(code, negativeCacheTtl);
            throw new LinkNotFoundException(rawCode);
        }
        final var link = found.get();
        final var target = link.resolve(now); // 410 when due: nothing is cached for it
        final var expiresAt = link.expiry().orElse(null);
        cache.put(code, target, expiresAt, ttlFor(expiresAt, now));
        return target;
    }

    private TargetUrl resolveCached(final ShortCode code, final CachedLink cached, final Instant now) {
        return switch (cached) {
            case CachedLink.Absent absent -> throw new LinkNotFoundException(code.value());
            case CachedLink.Found found -> {
                // same rule as Link#resolve, checked on the service clock on every hit (REQ-CACHE-03)
                if (found.expiresAt() != null && !now.isBefore(found.expiresAt())) {
                    throw new LinkExpiredException(code);
                }
                yield found.target();
            }
        };
    }

    /** min(configured TTL, time left until expiry); null expiry means no bound from the link. */
    private Duration ttlFor(final Instant expiresAt, final Instant now) {
        if (expiresAt == null) {
            return cacheTtl;
        }
        final var untilExpiry = Duration.between(now, expiresAt);
        return untilExpiry.compareTo(cacheTtl) < 0 ? untilExpiry : cacheTtl;
    }
}
