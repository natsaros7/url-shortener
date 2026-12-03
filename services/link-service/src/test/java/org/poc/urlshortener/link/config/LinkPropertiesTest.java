package org.poc.urlshortener.link.config;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import org.junit.jupiter.api.Test;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.boot.test.context.runner.ApplicationContextRunner;
import org.springframework.boot.validation.autoconfigure.ValidationAutoConfiguration;
import org.springframework.boot.autoconfigure.AutoConfigurations;

class LinkPropertiesTest {

    private final ApplicationContextRunner runner = new ApplicationContextRunner()
            .withConfiguration(AutoConfigurations.of(ValidationAutoConfiguration.class))
            .withUserConfiguration(Props.class);

    @EnableConfigurationProperties(LinkProperties.class)
    static class Props {
    }

    @Test
    void should_failStartup_when_baseUrlMissing() {
        runner.run(ctx -> assertThat(ctx).hasFailed().getFailure().hasStackTraceContaining("publicBaseUrl"));
    }

    @Test
    void should_failStartup_when_baseUrlHasNoHost() {
        runner.withPropertyValues("app.public-base-url=localhost:8080")
                .run(ctx -> assertThat(ctx).hasFailed().getFailure().hasStackTraceContaining("publicBaseUrl"));
    }

    @Test
    void should_failStartup_when_baseUrlBlank() {
        runner.withPropertyValues("app.public-base-url=")
                .run(ctx -> assertThat(ctx).hasFailed().getFailure().hasStackTraceContaining("publicBaseUrl"));
    }

    @Test
    void should_start_when_baseUrlValid() {
        runner.withPropertyValues("app.public-base-url=http://Short.test:8080/")
                .run(ctx -> {
                    final var props = ctx.getBean(LinkProperties.class);
                    assertThat(props.ownHost()).isEqualTo("Short.test");
                    assertThat(props.shortUrl("abcd")).isEqualTo("http://Short.test:8080/abcd");
                });
    }

    @Test
    void should_joinWithoutDoubleSlash_when_baseHasNoTrailingSlash() {
        assertThat(new LinkProperties(URI.create("http://h")).shortUrl("abcd")).isEqualTo("http://h/abcd");
    }
}
