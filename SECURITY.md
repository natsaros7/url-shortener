# Security policy

## Supported versions

Only the latest train on `main` gets fixes. Older trains in `releases/` are kept so a stage can be measured again; they
are not patched.

## Reporting a vulnerability

Report privately: GitHub Security → Report a vulnerability (private vulnerability reporting) on this repository. Please
don't open a public issue for it. Expect a first reply within a week.

These count as a vulnerability:

- Any way to reach `/internal` or `/actuator` on a service through the edge.
- A short link that redirects to anything other than an http or https URL.
- Secrets in a published image, a train folder or the compose files.

These are known and documented, so they are not vulnerabilities: the local default Postgres credentials (every port is
bound to 127.0.0.1), and cAdvisor being root-equivalent on the Docker host (local observability profile only, see the
comment in `releases/compose.template.yml`). Redirecting to any public http or https URL is the product's purpose, and
generated codes are guessable by design (see the README).

A bug that only makes the project stricter than it should be is an ordinary issue.
