package org.poc.urlshortener.link.adapter.in.web;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.time.Instant;
import org.junit.jupiter.api.Test;
import org.poc.urlshortener.link.application.AliasTakenException;
import org.poc.urlshortener.link.application.CodeGenerationFailedException;
import org.poc.urlshortener.link.application.CreateLinkCommand;
import org.poc.urlshortener.link.application.port.in.CreateLinkUseCase;
import org.poc.urlshortener.link.application.port.in.ResolveLinkUseCase;
import org.poc.urlshortener.link.domain.CodeOrigin;
import org.poc.urlshortener.link.domain.InvalidLinkException;
import org.poc.urlshortener.link.domain.Link;
import org.poc.urlshortener.link.domain.ShortCode;
import org.poc.urlshortener.link.domain.TargetUrl;
import org.poc.urlshortener.link.config.LinkProperties;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;

@EnableConfigurationProperties(LinkProperties.class)
@WebMvcTest({LinkController.class, RedirectController.class})
@TestPropertySource(properties = "app.public-base-url=http://localhost:8080")
class LinkControllerTest {

    @Autowired
    MockMvc mvc;
    @MockitoBean
    CreateLinkUseCase create;
    @MockitoBean
    ResolveLinkUseCase resolve;

    private ResultActions postJson(final String body) throws Exception {
        return mvc.perform(post("/api/links").contentType(MediaType.APPLICATION_JSON).content(body));
    }

    @Test
    void should_return201WithLocation_when_validRequest() throws Exception {
        final var link = new Link(ShortCode.alias("abcd"), TargetUrl.of("https://example.com/x", "short.test"),
                CodeOrigin.CUSTOM, Instant.parse("2026-01-01T00:00:00Z"), null);
        when(create.create(any(CreateLinkCommand.class))).thenReturn(link);

        postJson("{\"url\":\"https://example.com/x\",\"alias\":\"abcd\"}")
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "http://localhost:8080/abcd"))
                .andExpect(jsonPath("$.code").value("abcd"))
                .andExpect(jsonPath("$.shortUrl").value("http://localhost:8080/abcd"));
    }

    @Test
    void should_return400Problem_when_bodyNotJson() throws Exception {
        postJson("not json").andExpect(status().isBadRequest())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON));
    }

    @Test
    void should_return400Problem_when_urlMissing() throws Exception {
        postJson("{}").andExpect(status().isBadRequest())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON));
    }

    @Test
    void should_return400Problem_when_urlBlank() throws Exception {
        postJson("{\"url\":\"  \"}").andExpect(status().isBadRequest())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON));
    }

    @Test
    void should_return409_when_aliasTaken() throws Exception {
        when(create.create(any())).thenThrow(new AliasTakenException("abcd"));

        postJson("{\"url\":\"https://example.com\",\"alias\":\"abcd\"}").andExpect(status().isConflict())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON));
    }

    @Test
    void should_return400Problem_when_linkInvalid() throws Exception {
        when(create.create(any())).thenThrow(new InvalidLinkException("bad url"));

        postJson("{\"url\":\"ftp://x\"}").andExpect(status().isBadRequest())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.detail").value("bad url"));
    }

    @Test
    void should_return503_when_generationFailed() throws Exception {
        when(create.create(any())).thenThrow(new CodeGenerationFailedException(5));

        postJson("{\"url\":\"https://example.com\"}").andExpect(status().isServiceUnavailable());
    }

}
