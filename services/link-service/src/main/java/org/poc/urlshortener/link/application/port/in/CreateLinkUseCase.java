package org.poc.urlshortener.link.application.port.in;

import org.poc.urlshortener.link.application.CreateLinkCommand;
import org.poc.urlshortener.link.domain.Link;

public interface CreateLinkUseCase {

    Link create(CreateLinkCommand command);
}
