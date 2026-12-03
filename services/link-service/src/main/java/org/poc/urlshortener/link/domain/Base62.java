package org.poc.urlshortener.link.domain;

public final class Base62 {

    private static final String ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";

    private Base62() {
    }

    public static String encode(final long value) {
        if (value < 0) {
            throw new IllegalArgumentException("value must not be negative: " + value);
        }
        if (value == 0) {
            return "0";
        }
        final var sb = new StringBuilder();
        for (long v = value; v > 0; v /= 62) {
            sb.append(ALPHABET.charAt((int) (v % 62)));
        }
        return sb.reverse().toString();
    }

    public static long decode(final String code) {
        long result = 0;
        for (final char c : code.toCharArray()) {
            final int digit = ALPHABET.indexOf(c);
            if (digit < 0) {
                throw new IllegalArgumentException("not a base62 character: " + c);
            }
            result = Math.addExact(Math.multiplyExact(result, 62L), digit);
        }
        return result;
    }
}
