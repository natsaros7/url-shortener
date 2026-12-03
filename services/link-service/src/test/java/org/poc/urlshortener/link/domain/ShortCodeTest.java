package org.poc.urlshortener.link.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.NullAndEmptySource;
import org.junit.jupiter.params.provider.ValueSource;

class ShortCodeTest {

    @Test
    void should_acceptAlias_when_validChars() {
        assertThat(ShortCode.alias("my-link_01").value()).isEqualTo("my-link_01");
    }

    @Test
    void should_rejectAlias_when_tooShort() {
        assertThatThrownBy(() -> ShortCode.alias("abc")).isInstanceOf(InvalidLinkException.class);
    }

    @Test
    void should_rejectAlias_when_tooLong() {
        assertThatThrownBy(() -> ShortCode.alias("a".repeat(33))).isInstanceOf(InvalidLinkException.class);
    }

    @ParameterizedTest
    @ValueSource(strings = {"a b c d", "abc$"})
    void should_rejectAlias_when_invalidChar(final String raw) {
        assertThatThrownBy(() -> ShortCode.alias(raw)).isInstanceOf(InvalidLinkException.class);
    }

    @ParameterizedTest
    @ValueSource(strings = {"API", "Actuator", "stats", "internal"})
    void should_rejectAlias_when_reservedWordAnyCase(final String raw) {
        assertThatThrownBy(() -> ShortCode.alias(raw)).isInstanceOf(InvalidLinkException.class);
    }

    @ParameterizedTest
    @ValueSource(strings = {"ab", "😀😀😀😀"})
    void should_returnEmpty_when_parsingInvalid(final String raw) {
        assertThat(ShortCode.parse(raw)).isEmpty();
    }

    @Test
    void should_returnEmpty_when_parsingTooLong() {
        assertThat(ShortCode.parse("a".repeat(100))).isEmpty();
    }

    @Test
    void should_returnEmpty_when_parsingNull() {
        assertThat(ShortCode.parse(null)).isEmpty();
    }

    @Test
    void should_parse_when_validForm() {
        assertThat(ShortCode.parse("Ab-_1234")).contains(new ShortCode("Ab-_1234"));
    }

    @Test
    void should_encodeGenerated_when_idGiven() {
        assertThat(ShortCode.generated(238_328L).value()).isEqualTo("1000");
    }

    @Test
    void should_throw_when_generatedCodeTooShort() {
        assertThatThrownBy(() -> ShortCode.generated(1)).isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void should_acceptBoundaryLengths_when_aliasAndParse() {
        final var max = "a".repeat(32);
        assertThat(ShortCode.alias("abcd").value()).isEqualTo("abcd");
        assertThat(ShortCode.alias(max).value()).isEqualTo(max);
        assertThat(ShortCode.parse("abcd")).isPresent();
        assertThat(ShortCode.parse(max)).isPresent();
    }

    @ParameterizedTest
    @NullAndEmptySource
    @ValueSource(strings = {"  "})
    void should_throw_when_constructedWithNullOrBlank(final String raw) {
        assertThatThrownBy(() -> new ShortCode(raw)).isInstanceOf(IllegalArgumentException.class);
    }
}
