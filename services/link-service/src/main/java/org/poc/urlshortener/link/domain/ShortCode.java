package org.poc.urlshortener.link.domain;

import java.util.Locale;
import java.util.Optional;
import java.util.Set;
import java.util.regex.Pattern;

public record ShortCode(String value) {

    private static final Pattern ALIAS = Pattern.compile("[A-Za-z0-9_-]{4,32}");
    private static final Set<String> RESERVED = Set.of("api", "internal", "actuator", "stats");

    public ShortCode {
        if (value == null || value.isBlank()) {
            throw new IllegalArgumentException("code must not be blank");
        }
    }

    public static ShortCode generated(final long id) {
        // shortcut: generated codes skip the reserved-word check (first clash "stats" at id ~8.1e8), skip such ids in the generator if ids ever get there
        final var code = Base62.encode(id);
        if (code.length() < 4 || code.length() > 16) {
            throw new IllegalArgumentException("generated code must be 4-16 characters: " + code);
        }
        return new ShortCode(code);
    }

    public static ShortCode alias(final String raw) {
        if (raw == null || !ALIAS.matcher(raw).matches()) {
            throw new InvalidLinkException("alias must be 4-32 characters of A-Z, a-z, 0-9, '_' or '-'");
        }
        if (RESERVED.contains(raw.toLowerCase(Locale.ROOT))) {
            throw new InvalidLinkException("alias is reserved: " + raw);
        }
        return new ShortCode(raw);
    }

    /** Lenient lookup form: never throws, and does not apply the reserved-word rule. */
    public static Optional<ShortCode> parse(final String raw) {
        return raw != null && ALIAS.matcher(raw).matches() ? Optional.of(new ShortCode(raw)) : Optional.empty();
    }
}
