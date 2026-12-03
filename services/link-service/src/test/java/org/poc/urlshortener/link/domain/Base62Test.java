package org.poc.urlshortener.link.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import net.jqwik.api.ForAll;
import net.jqwik.api.Property;
import net.jqwik.api.constraints.LongRange;
import org.junit.jupiter.api.Test;

class Base62Test {

    @Test
    void should_encodeToFourChars_when_idIs238328() {
        assertThat(Base62.encode(238_328L)).isEqualTo("1000");
    }

    @Property
    void should_roundTrip_when_anyNonNegativeLong(@ForAll @LongRange(min = 0) final long value) {
        assertThat(Base62.decode(Base62.encode(value))).isEqualTo(value);
    }

    @Test
    void should_reject_when_negative() {
        assertThatThrownBy(() -> Base62.encode(-1)).isInstanceOf(IllegalArgumentException.class);
    }
}
