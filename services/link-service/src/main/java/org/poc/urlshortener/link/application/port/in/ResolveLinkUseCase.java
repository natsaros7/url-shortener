package org.poc.urlshortener.link.application.port.in;

import org.poc.urlshortener.link.domain.TargetUrl;

public interface ResolveLinkUseCase {

    TargetUrl resolve(String rawCode);
}
