# GraphGuard agent entry point

GraphGuard indexes committed local Git source, builds a provenance-backed dependency graph in PostgreSQL, retrieves bounded evidence, generates a structured plan, and validates citations independently of the planner. **P0 is in progress.** The [primary specification](GraphGuard_Codex_Kickoff_Prompt.md) is the acceptance authority; read its relevant sections for cross-cutting or acceptance work. For a focused issue, start with this file, [build status](docs/BUILD_STATUS.md), and only the subsystem documentation/source needed.

## Map and boundaries

| Area | Start here |
| --- | --- |
| Configuration, ingestion, snapshots | `apps/api/graphguard/config.py`, `ingestion/`; [architecture](docs/ARCHITECTURE.md) |
| Static graph | `extractors/`, `graph/`, `packages/ts-analyzer/`; [supported patterns](docs/SUPPORTED_PATTERNS.md) |
| Retrieval and context | `retrieval/`, `context/`; [context accounting](docs/CONTEXT_EFFICIENCY.md) |
| Planning and validation | `planning/`; [security model](docs/SECURITY.md) |
| UI | `apps/web/src/app/`, `apps/web/e2e.cjs` |
| Evaluation | `scripts/eval_*.py`, `fixtures/`; [protocol](docs/EVALUATION.md), [results](docs/RESULTS.md) |

For exact current behavior, limitations, and resumption steps, read [agent handoff](docs/AGENT_HANDOFF.md). [Documentation index](docs/INDEX.md) links the remaining guides.

## Invariants

- Index only operator-registered allowed roots and committed Git objects. Never execute imported repository code during ingestion. Keep ignored/local data out of commits and model input.
- Every resolved edge must have source or trusted-configuration evidence. Dynamic or ambiguous relationships stay unresolved. Never hardcode demo relationships.
- Bind bundles, plans, and validation to a workspace snapshot. Validate exact delivered aliases, source hashes/lines, entity identity, and edge provenance server-side. Structural validity does **not** establish semantic plan quality.
- Keep reference and compact context comparisons at equal evidence coverage and budget. Label byte-based estimates separately from provider-reported tokens. No paid/remote model calls without explicit authorization.
- Preserve existing changes. Search symbols with `rg`, inspect focused files/diffs, run necessary tests, and update docs only after meaningful changes. Do not repeatedly load unchanged large files.

## Work and verify

Choose a scoped item from [ROADMAP](docs/ROADMAP.md) or GitHub issues, inspect its tests and relevant docs, implement with focused tests, then run:

```powershell
./scripts/gg.ps1 db-local-up
./scripts/gg.ps1 test-pg       # isolated real PostgreSQL, TypeScript analyzer, Ruff
./scripts/gg.ps1 web-build     # typecheck and Next.js production build
# with API and web dev servers running:
./scripts/gg.ps1 web-e2e
```

Setup and evaluation commands are in [README](README.md) and [EVALUATION](docs/EVALUATION.md). Update [BUILD_STATUS](docs/BUILD_STATUS.md), [AGENT_HANDOFF](docs/AGENT_HANDOFF.md), and [RESULTS](docs/RESULTS.md) when behavior or measurements change. Report unrun checks and blockers honestly. Do not mark P0 complete until the specification's acceptance criteria pass.
