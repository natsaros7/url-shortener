package org.poc.urlshortener.link.application;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.net.URI;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.Optional;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.poc.urlshortener.link.application.port.out.IdGenerator;
import org.poc.urlshortener.link.application.port.out.LinkRepository;
import org.poc.urlshortener.link.domain.Base62;
import org.poc.urlshortener.link.domain.CodeOrigin;
import org.poc.urlshortener.link.domain.InvalidLinkException;
import org.poc.urlshortener.link.domain.Link;
import org.poc.urlshortener.link.domain.LinkExpiredException;
import org.poc.urlshortener.link.domain.ShortCode;
import org.poc.urlshortener.link.domain.TargetUrl;

@ExtendWith(MockitoExtension.class)
class LinkServiceTest {

    private static final Instant NOW = Instant.parse("2026-12-03T10:00:00Z");
    private static final String URL = "https://example.com/page";

    @Mock
    private LinkRepository repository;

    @Mock
    private IdGenerator ids;

    private LinkService service() {
        return new LinkService(repository, ids, Clock.fixed(NOW, ZoneOffset.UTC), "short.test");
    }

    @Test
    void should_createGeneratedLink_when_noAlias() {
        when(ids.nextId()).thenReturn(14_776_336L);
        when(repository.insert(any())).thenReturn(true);

        final var link = service().create(new CreateLinkCommand(URL, null, null));

        assertThat(link.code().value()).isEqualTo(Base62.encode(14_776_336L));
        assertThat(link.origin()).isEqualTo(CodeOrigin.GENERATED);
        assertThat(link.createdAt()).isEqualTo(NOW);
        assertThat(link.target().value()).isEqualTo(URI.create(URL));
        verify(repository).insert(link);
    }

    @Test
    void should_createCustomLink_when_aliasGiven() {
        when(repository.insert(any())).thenReturn(true);

        final var link = service().create(new CreateLinkCommand(URL, "my-alias", null));

        assertThat(link.code().value()).isEqualTo("my-alias");
        assertThat(link.origin()).isEqualTo(CodeOrigin.CUSTOM);
        verifyNoInteractions(ids);
    }

    @Test
    void should_throwAliasTaken_when_aliasInsertConflicts() {
        when(repository.insert(any())).thenReturn(false);

        assertThatThrownBy(() -> service().create(new CreateLinkCommand(URL, "my-alias", null)))
                .isInstanceOf(AliasTakenException.class);
        verify(repository, times(1)).insert(any());
        verifyNoInteractions(ids);
    }

    @Test
    void should_skipTakenCode_when_generatedCodeCollides() {
        when(ids.nextId()).thenReturn(14_776_336L, 14_776_337L);
        when(repository.insert(any())).thenReturn(false, true);

        final var link = service().create(new CreateLinkCommand(URL, null, null));

        assertThat(link.code().value()).isEqualTo(Base62.encode(14_776_337L));
        verify(ids, times(2)).nextId();
    }

    @Test
    void should_throwGenerationFailed_when_fiveCollisionsInARow() {
        when(ids.nextId()).thenReturn(14_776_336L);
        when(repository.insert(any())).thenReturn(false);

        assertThatThrownBy(() -> service().create(new CreateLinkCommand(URL, null, null)))
                .isInstanceOf(CodeGenerationFailedException.class);
        verify(ids, times(5)).nextId();
    }

    @Test
    void should_throwInvalid_when_expiryNotInFuture() {
        assertThatThrownBy(() -> service().create(new CreateLinkCommand(URL, null, NOW)))
                .isInstanceOf(InvalidLinkException.class);
        assertThatThrownBy(() -> service().create(new CreateLinkCommand(URL, null, NOW.minusSeconds(1))))
                .isInstanceOf(InvalidLinkException.class);
        verify(repository, never()).insert(any());
    }

    @Test
    void should_throwInvalid_when_expiryBeyondYear9999() {
        final var tooFar = Instant.parse("+300000-01-01T00:00:00Z");
        assertThatThrownBy(() -> service().create(new CreateLinkCommand(URL, null, tooFar)))
                .isInstanceOf(InvalidLinkException.class);
        verify(repository, never()).insert(any());
    }

    @Test
    void should_throwInvalid_when_urlPointsToOwnHost() {
        assertThatThrownBy(() -> service().create(new CreateLinkCommand("https://SHORT.test/x", null, null)))
                .isInstanceOf(InvalidLinkException.class);
        verify(repository, never()).insert(any());
    }

    @Test
    void should_returnTarget_when_codeExistsAndNotExpired() {
        final var target = new TargetUrl(URI.create(URL));
        final var code = new ShortCode("abcd");
        when(repository.findByCode(code)).thenReturn(
                Optional.of(new Link(code, target, CodeOrigin.GENERATED, NOW, NOW.plusSeconds(1))));

        assertThat(service().resolve("abcd")).isEqualTo(target);
    }

    @Test
    void should_throwNotFound_when_codeUnknown() {
        when(repository.findByCode(new ShortCode("abcd"))).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service().resolve("abcd")).isInstanceOf(LinkNotFoundException.class);
    }

    @Test
    void should_throwNotFound_when_codeUnparseable() {
        assertThatThrownBy(() -> service().resolve("a b")).isInstanceOf(LinkNotFoundException.class);
        verifyNoInteractions(repository);
    }

    @Test
    void should_throwExpired_when_linkExpired() {
        final var code = new ShortCode("abcd");
        when(repository.findByCode(code)).thenReturn(Optional.of(
                new Link(code, new TargetUrl(URI.create(URL)), CodeOrigin.GENERATED, NOW.minusSeconds(9), NOW)));

        assertThatThrownBy(() -> service().resolve("abcd")).isInstanceOf(LinkExpiredException.class);
    }
}
