package org.poc.urlshortener.link.adapter.out.persistence;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.poc.urlshortener.link.TestcontainersConfiguration;
import org.poc.urlshortener.link.application.port.out.LinkRepository;
import org.poc.urlshortener.link.domain.CodeOrigin;
import org.poc.urlshortener.link.domain.Link;
import org.poc.urlshortener.link.domain.ShortCode;
import org.poc.urlshortener.link.domain.TargetUrl;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.transaction.support.TransactionTemplate;

@SpringBootTest
@Import(TestcontainersConfiguration.class)
class JdbcLinkRepositoryIT {

    @Autowired
    private LinkRepository repository;

    @Autowired
    private TransactionTemplate tx;

    private static String suffix() {
        return UUID.randomUUID().toString().substring(0, 8);
    }

    private static Link link(final String code, final Instant expiresAt) {
        return new Link(new ShortCode(code), new TargetUrl(URI.create("https://example.com/a?b=1")),
                CodeOrigin.CUSTOM, Instant.now().truncatedTo(ChronoUnit.MICROS).plusNanos(123_000), expiresAt);
    }

    @Test
    void should_findInsertedLink_when_codeExists() {
        final var withExpiry = link("rt-exp-" + suffix(), Instant.now().truncatedTo(ChronoUnit.MICROS).plusSeconds(60));
        final var noExpiry = link("rt-noexp-" + suffix(), null);

        assertThat(repository.insert(withExpiry)).isTrue();
        assertThat(repository.insert(noExpiry)).isTrue();

        assertThat(repository.findByCode(withExpiry.code())).contains(withExpiry);
        assertThat(repository.findByCode(noExpiry.code())).contains(noExpiry);
    }

    @Test
    void should_returnFalse_when_codeAlreadyExists() {
        final var dup = "dup-" + suffix();
        assertThat(repository.insert(link(dup, null))).isTrue();

        assertThat(repository.insert(link(dup, null))).isFalse();
    }

    @Test
    void should_keepTransactionUsable_when_conflictOccurred() {
        final var taken = "tx-taken-" + suffix();
        final var fresh = "tx-fresh-" + suffix();
        assertThat(repository.insert(link(taken, null))).isTrue();

        final var results = tx.execute(status -> new boolean[] {
                repository.insert(link(taken, null)),
                repository.insert(link(fresh, null))});

        assertThat(results).containsExactly(false, true);
        assertThat(repository.findByCode(new ShortCode(fresh))).isPresent();
    }

    @Test
    void should_returnEmpty_when_codeUnknown() {
        assertThat(repository.findByCode(new ShortCode("unknown-" + suffix()))).isEmpty();
    }
}
