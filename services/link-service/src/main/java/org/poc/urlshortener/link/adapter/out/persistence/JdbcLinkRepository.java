package org.poc.urlshortener.link.adapter.out.persistence;

import java.net.URI;
import java.sql.Types;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.Optional;
import org.poc.urlshortener.link.application.port.out.LinkRepository;
import org.poc.urlshortener.link.domain.CodeOrigin;
import org.poc.urlshortener.link.domain.Link;
import org.poc.urlshortener.link.domain.ShortCode;
import org.poc.urlshortener.link.domain.TargetUrl;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
class JdbcLinkRepository implements LinkRepository {

    private final JdbcClient jdbc;

    JdbcLinkRepository(final JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    // ON CONFLICT, not catch: a failed insert would abort the surrounding Postgres transaction
    @Override
    public boolean insert(final Link link) {
        return jdbc.sql("""
                INSERT INTO links (short_code, target_url, origin, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?) ON CONFLICT (short_code) DO NOTHING""")
                .param(1, link.code().value())
                .param(2, link.target().value().toString())
                .param(3, link.origin().name())
                .param(4, link.createdAt().atOffset(ZoneOffset.UTC))
                .param(5, link.expiresAt() == null ? null : link.expiresAt().atOffset(ZoneOffset.UTC),
                        Types.TIMESTAMP_WITH_TIMEZONE)
                .update() == 1;
    }

    @Override
    public Optional<Link> findByCode(final ShortCode code) {
        return jdbc.sql("SELECT * FROM links WHERE short_code = ?").param(code.value())
                .query((rs, n) -> new Link(
                        new ShortCode(rs.getString("short_code")),
                        new TargetUrl(URI.create(rs.getString("target_url"))),
                        CodeOrigin.valueOf(rs.getString("origin")),
                        rs.getObject("created_at", OffsetDateTime.class).toInstant(),
                        Optional.ofNullable(rs.getObject("expires_at", OffsetDateTime.class))
                                .map(OffsetDateTime::toInstant).orElse(null)))
                .optional();
    }
}
