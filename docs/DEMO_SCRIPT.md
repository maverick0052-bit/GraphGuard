# Five-minute recruiter demo

Start PostgreSQL and the committed fixtures once:

```powershell
./scripts/gg.ps1 db-local-up
./scripts/gg.ps1 demo
./scripts/gg.ps1 dev
# in another terminal
./scripts/gg.ps1 web-dev
```

Open `http://127.0.0.1:3000`. The fixture provider is explicit and uses **zero model calls**.

1. Show the three registered repositories, pinned revisions, and indexing/coverage state. Explain that source is read from Git objects and uncommitted changes are excluded.
2. Enter **“Add currency support to checkout”**, retrieve, and inspect the ranked files and graph. Open evidence for the web → checkout API → pricing route chain and order-storage SQL. The identical `orders` table name in pricing belongs to another namespace.
3. Compare reference and compact context previews. Explain the selected/omitted groups and the label **estimated tokens**. The paired offline experiment is in [RESULTS](RESULTS.md); it does not prove model savings or plan quality.
4. Generate a fixture plan, inspect citations and proposed edits, then use the invalid-file demo control. Show the validator's concrete rejection. A structurally passing plan still requires semantic review; the fixture plan's measured file precision is low.
5. Open the source drawer at cited lines and export the plan. If demonstrating freshness, change a fixture repository through a normal new commit in a disposable copy, then reindex; never modify or reset a recruiter's working repository for the demo.

For a reproducible automated smoke flow, run `./scripts/gg.ps1 web-e2e` while both servers are running. It covers index, retrieve, source, context comparison, fixture plan, and invalid-claim rejection. A real Ollama run is optional and currently unverified on this machine.
