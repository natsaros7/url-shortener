package org.poc.urlshortener.link.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.Locale;
import java.util.Optional;
import java.util.Set;
import net.jqwik.api.Arbitraries;
import net.jqwik.api.Arbitrary;
import net.jqwik.api.ForAll;
import net.jqwik.api.Property;
import net.jqwik.api.Provide;
import net.jqwik.api.constraints.AlphaChars;
import net.jqwik.api.constraints.Chars;
import net.jqwik.api.constraints.NumericChars;
import net.jqwik.api.constraints.StringLength;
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

    @Property
    void should_matchAliasRule_when_aliasAlphabetString(
            @ForAll @AlphaChars @NumericChars @Chars({'_', '-'}) @StringLength(max = 40) final String raw) {
        assertAliasRule(raw);
    }

    @Property
    void should_matchAliasRule_when_anyString(@ForAll final String raw) {
        assertAliasRule(raw);
    }

    @Property
    void should_rejectAliasButParse_when_reservedWordAnyCase(@ForAll("reservedAnyCase") final String raw) {
        assertThatThrownBy(() -> ShortCode.alias(raw)).isInstanceOf(InvalidLinkException.class);
        assertThat(ShortCode.parse(raw).isPresent()).isEqualTo(aliasShape(raw));
    }

    @Provide
    Arbitrary<String> reservedAnyCase() {
        return Arbitraries.of("api", "internal", "actuator", "stats").flatMap(word ->
                Arbitraries.integers().between(0, (1 << word.length()) - 1).map(mask -> {
                    final char[] chars = word.toCharArray();
                    for (int i = 0; i < chars.length; i++) {
                        if ((mask & (1 << i)) != 0) {
                            chars[i] = Character.toUpperCase(chars[i]);
                        }
                    }
                    return new String(chars);
                }));
    }

    private static void assertAliasRule(final String raw) {
        if (aliasShape(raw) && !reservedWord(raw)) {
            assertThat(ShortCode.alias(raw).value()).isEqualTo(raw);
        } else {
            assertThatThrownBy(() -> ShortCode.alias(raw)).isInstanceOf(InvalidLinkException.class);
        }
        assertThatCode(() -> ShortCode.parse(raw)).doesNotThrowAnyException();
        final Optional<ShortCode> parsed = ShortCode.parse(raw);
        if (aliasShape(raw)) {
            assertThat(parsed).contains(new ShortCode(raw));
        } else {
            assertThat(parsed).isEmpty();
        }
    }

    /** Test-side oracle: the alias rule written out char by char, independent of production code. */
    private static boolean aliasShape(final String s) {
        if (s.length() < 4 || s.length() > 32) {
            return false;
        }
        for (int i = 0; i < s.length(); i++) {
            final char c = s.charAt(i);
            final boolean allowed = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')
                    || c == '_' || c == '-';
            if (!allowed) {
                return false;
            }
        }
        return true;
    }

    /** Test-side oracle: the reserved words, as a literal set independent of {@link ShortCode}. */
    private static boolean reservedWord(final String s) {
        return Set.of("api", "internal", "actuator", "stats").contains(s.toLowerCase(Locale.ROOT));
    }
}
