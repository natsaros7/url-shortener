package org.poc.urlshortener.link;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;

@SpringBootApplication
@ConfigurationPropertiesScan
public class LinkServiceApplication {

    public static void main(final String[] args) {
        SpringApplication.run(LinkServiceApplication.class, args);
    }
}
