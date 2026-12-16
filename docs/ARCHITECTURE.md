# Architecture and decisions

## Data flow

Operator configuration → bounded committed Git scan → Python/TypeScript/SQL facts → source/configuration evidence and resolved graph edges → immutable PostgreSQL snapshot → persisted source chunks → exact/BM25 retrieval with bounded graph expansion → source-verified atomic context groups → immutable evidence bundle → fixture or local Ollama planner → independent deterministic validation → saved plan and result.

## Snapshot and provenance

Snapshot identity includes repository revisions, configuration hash, and extractor version. Source file IDs include the workspace snapshot, preventing collisions across revisions. Ingestion reads Git tree/blob objects with argument-list commands; it does not run target code. Source evidence stores one-based line coordinates and extractor rule/version. Trusted service mappings are hashed configuration evidence. Every edge has provenance IDs. The source viewer verifies stored bytes against SHA-256 before showing bounded lines.

The indexer prepares repositories before publishing. PostgreSQL transactions keep the previous active snapshot when preparation/publication fails, and a transaction-scoped advisory lock serializes competing publication. Repeated identities reuse the existing snapshot. Real PostgreSQL integration tests cover reuse, failed jobs, and concurrent jobs. The initial Alembic migration is frozen DDL; 0002 and 0003 extend it.

## Static analysis

The extractors recognize documented narrow patterns. Python AST and the TypeScript compiler identify declarations, routes, static calls/imports, and local cross-file calls. SQLGlot identifies literal SQL relationships. HTTP resolution requires configured destination service, method, and matching route shape; ambiguous/dynamic cases remain unresolved. Database entity identity includes configured database namespace and schema so equal table names cannot join across services. See [supported patterns](SUPPORTED_PATTERNS.md).

## Retrieval, context, and planning

Chunks retain file, line range, source hash, and optional symbol scope. Retrieval combines exact identifier/path signals with BM25S and bounded two-hop graph expansion. Disk BM25 cache keys include snapshot/content fingerprint. Results and reasons persist in retrieval runs. Context construction checks hashes/coordinates, forms atomic relationship groups, and the selector reserves essential groups before packing optional evidence. `R*` and `E*` aliases resolve to stored edge/group and evidence IDs. The exact rendered input and hash persist with estimated accounting.

The model's compact response schema is included in input accounting. It cites `E` file evidence and `R` relationships; `expand.py` derives repository/path and edge endpoints from the stored bundle rather than trusting generated long IDs. The full plan schema remains the persisted and validated contract. The fixture provider is a visibly generic zero-model demo. Ollama is opt-in and loopback-only; no actual model run has been verified. The validator rechecks bundle/snapshot scope, source hashes and coordinates, file/node/edge identity, citation associations, change paths, and configured command IDs. It returns basic per-claim status and distinct validity flags, with broader reason-code coverage still needed. Semantic correctness still requires review. The Next.js UI consumes these API records and makes no model call for source viewing, exports, graph interaction, or edited-plan validation.

## Runtime boundaries

PostgreSQL is the only application database. The API binds locally by default and uses controlled CORS. Source content is treated as data; only operator configuration grants roots and model endpoint control. The current scanner is best effort, not a guarantee that all sensitive content is excluded. See [security](SECURITY.md) and [build status](BUILD_STATUS.md).
