package org.poc.urlshortener.link.adapter.out.persistence;

import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.Test;
import org.poc.urlshortener.link.TestcontainersConfiguration;
import org.poc.urlshortener.link.application.port.out.IdGenerator;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;

@SpringBootTest
@Import(TestcontainersConfiguration.class)
class SequenceIdGeneratorIT {

    @Autowired
    private IdGenerator ids;

    @Test
    void should_returnIncreasingIdsStartingAtOrAbove238328_when_calledTwice() {
        final long first = ids.nextId();
        final long second = ids.nextId();

        assertThat(first).isGreaterThanOrEqualTo(238_328L);
        assertThat(second).isGreaterThan(first);
    }
}
