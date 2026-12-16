# Security boundary

Ingestion accepts only operator-registered Git repositories under configured roots. It reads committed objects with argument-array Git calls and never executes imported repository code, hooks, or tests. The browser receives bounded evidence excerpts by ID. Secret path exclusions and marker screening run before storage, but cannot guarantee that all secrets are detected. Operators should review allowed roots before indexing.

Model transmission and command execution are not implemented. No source is sent to a model by the current backend. PostgreSQL uses local development credentials in `compose.yaml`; production credentials belong in environment configuration outside indexed roots.
