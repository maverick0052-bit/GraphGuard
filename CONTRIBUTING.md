# Contributing to GraphGuard

GraphGuard is under active development. Start with a [scoped issue](https://github.com/ninadnaik03/GraphGuard/issues) or propose one before a broad architectural change. The [roadmap](docs/ROADMAP.md) identifies P0 gaps. Preserve the distinction between source-backed facts, proposed edits, and semantic judgment.

## Set up

1. Fork the repository, clone your fork, and create a branch such as `feat/router-mounts`, `fix/evidence-scope`, or `docs/evaluation-protocol`. Keep one independent change per pull request.
2. On the verified Windows path, install Python 3.12, uv, Node.js/npm, Git, and PostgreSQL 17 (Docker or `./scripts/gg.ps1 db-local-up`). Run `./scripts/gg.ps1 setup`, then `./scripts/gg.ps1 demo`. The first setup downloads dependencies and, if selected, PostgreSQL binaries. The fixture demo creates three ignored local Git repositories.
3. On Linux/macOS, use the direct Python/npm commands and a PostgreSQL instance described in [README](README.md). This path still needs contributor verification; report platform failures instead of assuming parity.
4. Copy `.env.example` to `.env` for local overrides. Never commit real credentials, local workspaces, generated repositories, databases, model outputs containing private code, or downloaded binaries.

## Make a change

- Inspect [AGENTS.md](AGENTS.md), [build status](docs/BUILD_STATUS.md), and the relevant subsystem guide. Use `rg` and focused source reads. Read the [primary specification](GraphGuard_Codex_Kickoff_Prompt.md) when changing acceptance criteria or cross-cutting contracts.
- Python uses type hints, Pydantic contracts, Ruff, and focused pytest tests. TypeScript extraction uses the compiler API with tests in `packages/ts-analyzer/test.cjs`. UI changes should preserve keyboard use, status labels, and source-linked evidence.
- New extraction rules need a positive case, an ambiguity/dynamic negative case, provenance, and a documented supported-pattern boundary. Bump `EXTRACTOR_VERSION` when persisted graph output changes so old snapshots cannot be reused.
- Validator changes need accepted true claims and rejected adversarial claims. Never make a fabricated relationship pass by loosening identity or citation checks.
- Evaluation labels belong outside indexed roots. Declare corpus, revision, split, authoring provenance, and protocol before scoring. Do not tune on held-out cases or present offline token estimates as model usage.
- AI coding agents are welcome. Contributors remain responsible for inspecting generated code, protecting private data, running checks, and identifying unverified claims. Do not submit model-generated source relationships or benchmark results without reproducing them.

## Verify

Run the focused test first, then the relevant full checks. For a backend, parser, or migration change, use real PostgreSQL:

```powershell
./scripts/gg.ps1 db-local-up
./scripts/gg.ps1 test-pg
./scripts/gg.ps1 web-build
# Start ./scripts/gg.ps1 dev and web-dev in separate terminals, then:
./scripts/gg.ps1 web-e2e
```

`test-pg` creates/drops an isolated test database. `web-e2e` uses installed Chrome on Windows; set `GRAPHGUARD_CHROME_PATH` if needed. Evaluation commands and output files are in [EVALUATION](docs/EVALUATION.md). CI runs deterministic checks without paid APIs or Ollama. Report every check actually run and its result; explain skipped checks.

## Submit a pull request

Open a PR against `main` using the template. Include the problem, behavior change, source/provenance implications, test evidence, documentation changes, and limitations. Update [BUILD_STATUS](docs/BUILD_STATUS.md), [AGENT_HANDOFF](docs/AGENT_HANDOFF.md), and [RESULTS](docs/RESULTS.md) only when their content changes meaningfully. Reviewers look for scoped changes, stable typed contracts, bounded work, security boundaries, real-source tests, and honest measurements. New dependencies or schema migrations need a clear reason and reproducible lockfile updates.

Use [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) in project spaces. Report vulnerabilities privately using [SECURITY.md](SECURITY.md).
