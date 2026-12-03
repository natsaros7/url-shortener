package org.poc.urlshortener.link.adapter.out.persistence;

import org.poc.urlshortener.link.application.port.out.IdGenerator;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Component;

@Component
class SequenceIdGenerator implements IdGenerator {

    private final JdbcClient jdbc;

    SequenceIdGenerator(final JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    @Override
    public long nextId() {
        return jdbc.sql("SELECT nextval('link_id_seq')").query(Long.class).single();
    }
}
