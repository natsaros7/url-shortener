package org.poc.urlshortener.link.config;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Duration;
import org.junit.jupiter.api.Test;
import org.springframework.boot.autoconfigure.AutoConfigurations;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.boot.test.context.runner.ApplicationContextRunner;
import org.springframework.boot.validation.autoconfigure.ValidationAutoConfiguration;

class CachePropertiesTest {

    private final ApplicationContextRunner runner = new ApplicationContextRunner()
            .withConfiguration(AutoConfigurations.of(ValidationAutoConfiguration.class))
            .withUserConfiguration(Props.class);

    @EnableConfigurationProperties(CacheProperties.class)
    static class Props {
    }

    @Test
    void should_useDefaults_when_nothingConfigured() {
        runner.run(ctx -> {
            final var props = ctx.getBean(CacheProperties.class);
            assertThat(props.ttl()).isEqualTo(Duration.ofHours(1));
            assertThat(props.negativeTtl()).isEqualTo(Duration.ofSeconds(5));
        });
    }

    @Test
    void should_failStartup_when_ttlZero() {
        runner.withPropertyValues("app.cache.ttl=0s")
                .run(ctx -> assertThat(ctx).hasFailed().getFailure().hasStackTraceContaining("ttl"));
    }

    @Test
    void should_failStartup_when_ttlNegative() {
        runner.withPropertyValues("app.cache.ttl=-1s")
                .run(ctx -> assertThat(ctx).hasFailed().getFailure().hasStackTraceContaining("ttl"));
    }

    @Test
    void should_failStartup_when_negativeTtlZero() {
        runner.withPropertyValues("app.cache.negative-ttl=0s")
                .run(ctx -> assertThat(ctx).hasFailed().getFailure().hasStackTraceContaining("negative"));
    }

    @Test
    void should_failStartup_when_negativeTtlNegative() {
        runner.withPropertyValues("app.cache.negative-ttl=-5s")
                .run(ctx -> assertThat(ctx).hasFailed().getFailure().hasStackTraceContaining("negative"));
    }

    @Test
    void should_start_when_ttlsPositive() {
        runner.withPropertyValues("app.cache.ttl=10m", "app.cache.negative-ttl=2s")
                .run(ctx -> {
                    final var props = ctx.getBean(CacheProperties.class);
                    assertThat(props.ttl()).isEqualTo(Duration.ofMinutes(10));
                    assertThat(props.negativeTtl()).isEqualTo(Duration.ofSeconds(2));
                });
    }
}
