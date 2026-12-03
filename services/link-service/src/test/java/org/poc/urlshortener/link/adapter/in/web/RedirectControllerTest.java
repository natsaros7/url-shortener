package org.poc.urlshortener.link.adapter.in.web;

import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;
import org.poc.urlshortener.link.application.LinkNotFoundException;
import org.poc.urlshortener.link.application.port.in.CreateLinkUseCase;
import org.poc.urlshortener.link.application.port.in.ResolveLinkUseCase;
import org.poc.urlshortener.link.domain.LinkExpiredException;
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

@EnableConfigurationProperties(LinkProperties.class)
@WebMvcTest({LinkController.class, RedirectController.class})
@TestPropertySource(properties = "app.public-base-url=http://localhost:8080")
class RedirectControllerTest {

    @Autowired
    MockMvc mvc;
    @MockitoBean
    CreateLinkUseCase create;
    @MockitoBean
    ResolveLinkUseCase resolve;

    @Test
    void should_return302WithLocation_when_codeResolves() throws Exception {
        when(resolve.resolve("abcd")).thenReturn(TargetUrl.of("https://example.com/x?y=1", "short.test"));

        mvc.perform(get("/abcd")).andExpect(status().isFound())
                .andExpect(header().string("Location", "https://example.com/x?y=1"));
    }

    @Test
    void should_return404WithFixedDetail_when_notFound() throws Exception {
        when(resolve.resolve("abcd")).thenThrow(new LinkNotFoundException("abcd"));

        mvc.perform(get("/abcd")).andExpect(status().isNotFound())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.detail").value("Link not found"));
    }

    @Test
    void should_return410WithFixedDetail_when_expired() throws Exception {
        when(resolve.resolve("abcd")).thenThrow(new LinkExpiredException(ShortCode.alias("abcd")));

        mvc.perform(get("/abcd")).andExpect(status().isGone())
                .andExpect(jsonPath("$.detail").value("Link expired"));
    }

    @Test
    void should_return404_when_pathTooShort() throws Exception {
        mvc.perform(get("/ab")).andExpect(status().isNotFound())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.detail").value("Link not found"));
    }

    @Test
    void should_return404_when_codeLongerThan32() throws Exception {
        mvc.perform(get("/" + "a".repeat(100))).andExpect(status().isNotFound());
    }

    @Test
    void should_return404_when_emojiPath() throws Exception {
        mvc.perform(get("/%F0%9F%98%80")).andExpect(status().isNotFound());
    }

    @Test
    void should_notMatchRedirect_when_pathIsApiLinks() throws Exception {
        mvc.perform(get("/api/links")).andExpect(status().isMethodNotAllowed());
    }
}
