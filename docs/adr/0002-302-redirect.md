# 0002. Redirect with 302, not 301

- Status: Accepted
- Date: 2026-12-03

## Context

`GET /{code}` answers with a redirect to the target URL. The status code decides who remembers the answer. This system
counts clicks per link from v4 on, and the redirect is the hot path that the load suite measures.

## Options

| Option | Why it lost or won |
|---|---|
| 301 Moved Permanently | Browsers and intermediaries cache it, so repeat visits never reach the service. That saves load, but those clicks are invisible to analytics, and a target that changes or expires is still served from the cache. Rejected for tracked links. |
| 307/308 | Keep the HTTP method, which a link opened with GET does not need. They add no benefit here, and 308 is cached like 301. Rejected. |
| 302 Found | Not cached by default, so every click reaches the service, counts are exact, and expiry (410) and deletion take effect at once. Chosen. |

## Decision

Redirects answer 302 with a `Location` header. Unknown code: 404. Expired link: 410. Errors are `ProblemDetail`.

## Consequences

- Every click costs a request to the service. That is the load the measurements show, and it is why a cache is the
  first thing the stages add after v1.
- A 301 stays an option for links that need no tracking or expiry, for example static pages served from a CDN edge.
  That belongs to the "beyond one machine" discussion and is not built.
