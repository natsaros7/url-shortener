package org.poc.urlshortener.link.application.port.out;

import java.util.Optional;
import org.poc.urlshortener.link.domain.Link;
import org.poc.urlshortener.link.domain.ShortCode;

public interface LinkRepository {

    /** Returns false, without throwing, when the short code is already taken. */
    boolean insert(Link link);

    Optional<Link> findByCode(ShortCode code);
}
