from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError
from sqlalchemy.orm import Session

from graphguard.config import WorkspaceConfig
from graphguard.db import (
    Evidence,
    EvidenceBundle,
    GraphEdge,
    Repository,
    RepositorySnapshot,
    SourceFile,
)
from graphguard.planning.schemas import (
    ChangePlan,
    CompactPlan,
    FileFact,
    ModifyFile,
    RelationshipFact,
    Unknown,
)


@dataclass(frozen=True)
class ProviderResult:
    plan: ChangePlan | CompactPlan
    provider_label: str
    usage: dict
    raw_output: str


class ProviderOutputError(ValueError):
    def __init__(self, message: str, raw_output: str, usage: dict):
        super().__init__(message)
        self.raw_output = raw_output
        self.usage = usage


class FixturePlanner:
    label = "Fixture/demo provider"

    def generate(self, issue: str, bundle: EvidenceBundle, session: Session, config: WorkspaceConfig) -> ProviderResult:
        if bundle.rendered_input is None:
            raise ValueError("Bundle has no rendered input")
        aliases = bundle.aliases
        evidence_aliases = [(alias, value) for alias, value in aliases.items() if alias.startswith("E")]
        facts = []
        changes = []
        seen_files: set[str] = set()
        for alias, evidence_id in evidence_aliases:
            evidence = session.get(Evidence, evidence_id)
            if evidence is None or evidence.workspace_snapshot_id != bundle.workspace_snapshot_id or evidence.file_id is None or evidence.file_id in seen_files:
                continue
            source = session.get(SourceFile, evidence.file_id)
            repo_snapshot = session.get(RepositorySnapshot, source.repository_snapshot_id)
            repository = session.get(Repository, repo_snapshot.repository_id)
            if repository.slug not in {item.slug for item in config.repositories}:
                continue
            seen_files.add(source.id)
            claim_id = f"F{len(facts) + 1}"
            facts.append(FileFact(claim_id=claim_id, repository=repository.slug, path=source.path, evidence_refs=[alias]))
            changes.append(ModifyFile(claim_id=f"C{len(changes) + 1}", repository=repository.slug, path=source.path, action="Review and update the cited source boundary for the issue", rationale="The selected source evidence identifies this file as relevant; exact implementation requires semantic review", supporting_fact_ids=[claim_id], order=len(changes) + 1))
        for alias, edge_id in aliases.items():
            if not alias.startswith("R"):
                continue
            edge = session.get(GraphEdge, edge_id)
            if edge is None or edge.workspace_snapshot_id != bundle.workspace_snapshot_id:
                continue
            refs = [candidate for candidate, evidence_id in evidence_aliases if evidence_id in edge.evidence_ids]
            if len(refs) != len(edge.evidence_ids):
                continue
            facts.append(RelationshipFact(claim_id=f"F{len(facts) + 1}", source_node_id=edge.source_id, target_node_id=edge.target_id, edge_id=edge.id, relation=edge.kind, evidence_refs=refs))
        plan = ChangePlan(workspace_snapshot_id=bundle.workspace_snapshot_id, evidence_bundle_id=bundle.id, issue=issue, summary="Fixture-generated source review plan; implementation details require engineering judgment", facts=facts, changes=changes, verification=[], risks=[], unknowns=[Unknown(claim_id="U1", description="Confirm exact behavior, compatibility requirements, and verification steps before implementation")])
        raw = plan.model_dump_json()
        return ProviderResult(plan, self.label, {"input_tokens": None, "output_tokens": None, "total_tokens": None, "model_calls": 0}, raw)


class OllamaPlanner:
    label = "Ollama local model"

    def __init__(self, model: str, base_url: str = "http://127.0.0.1:11434", *, transport: httpx.BaseTransport | None = None, timeout_seconds: float = 120):
        parsed = urlsplit(base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.username or parsed.password:
            raise ValueError("Ollama endpoint must be loopback HTTP")
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.transport = transport
        self.timeout_seconds = timeout_seconds

    def generate(self, rendered_input: str) -> ProviderResult:
        request = {"model": self.model, "prompt": rendered_input, "stream": False, "format": "json", "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 1200}}
        started = perf_counter()
        with httpx.Client(timeout=self.timeout_seconds, trust_env=False, transport=self.transport) as client:
            response = client.post(f"{self.base_url}/api/generate", json=request)
            response.raise_for_status()
            payload = response.json()
        raw = payload.get("response")
        input_tokens = payload.get("prompt_eval_count")
        output_tokens = payload.get("eval_count")
        usage = {"input_tokens": input_tokens if isinstance(input_tokens, int) else None, "output_tokens": output_tokens if isinstance(output_tokens, int) else None, "total_tokens": input_tokens + output_tokens if isinstance(input_tokens, int) and isinstance(output_tokens, int) else None, "model_calls": 1, "model": self.model, "total_duration_ns": payload.get("total_duration"), "latency_ms": round((perf_counter() - started) * 1000, 3)}
        if not isinstance(raw, str):
            raise ProviderOutputError("Ollama response has no text", "", usage)
        try:
            plan = CompactPlan.model_validate_json(raw)
        except ValidationError as exc:
            raise ProviderOutputError("Ollama response does not match the compact plan schema", raw, usage) from exc
        return ProviderResult(plan, f"{self.label}: {self.model}", usage, raw)
