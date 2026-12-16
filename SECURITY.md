# Security policy

GraphGuard is an active-development local tool, not a hardened service for untrusted multi-tenant deployment. It indexes source under operator-configured roots and serves excerpts locally. Do not expose its API or PostgreSQL port to the public internet.

Report suspected vulnerabilities privately through [GitHub security advisories](https://github.com/ninadnaik03/GraphGuard/security/advisories/new) when available. Include a minimal reproduction, affected revision, expected/actual behavior, and whether source or credentials could be exposed. Do not post working secrets or private repository contents in a public issue. If private reporting is unavailable, open a public issue containing only non-sensitive contact context and request a private channel.

Supported security fixes target the current `main` development line. No response-time or backport guarantee is established. The operator is responsible for approving allowed roots and model use. Indexed repository text and issue text are untrusted; secret screening is best effort. The fixture database password is local-only and must be replaced outside a disposable development environment. See the [security model](docs/SECURITY.md) for trust boundaries and execution policy.
