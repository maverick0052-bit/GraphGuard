from __future__ import annotations

import hashlib
import json
from pathlib import PurePosixPath

from sqlalchemy import select
from sqlalchemy.orm import Session

from graphguard.config import WorkspaceConfig
from graphguard.db import (
    Evidence,
    EvidenceBundle,
    GraphEdge,
    GraphNode,
    Repository,
    RepositorySnapshot,
    SourceFile,
    Workspace,
    WorkspaceSnapshot,
)
from graphguard.planning.schemas import ChangePlan


def validate_plan(
    session: Session, plan: ChangePlan, bundle: EvidenceBundle, config: WorkspaceConfig
) -> dict:
    """Check claims against stored source and relationships, independently of the generator."""
    findings: list[dict[str, str]] = []

    def add(code: str, claim_id: str, detail: str) -> None:
        findings.append({"code": code, "claim_id": claim_id, "detail": detail})

    if plan.evidence_bundle_id != bundle.id or plan.workspace_snapshot_id != bundle.workspace_snapshot_id:
        add("WRONG_BUNDLE", "plan", "Plan identifiers differ from the supplied bundle")
    snapshot = bundle.workspace_snapshot_id
    # The active snapshot is resolved through the bundle's snapshot, never from model output.
    snapshot_row = session.get(WorkspaceSnapshot, snapshot)
    workspace = session.get(Workspace, snapshot_row.workspace_id) if snapshot_row else None
    if workspace is None or workspace.active_snapshot_id != snapshot:
        add("STALE_SNAPSHOT", "plan", "Bundle snapshot is no longer active")
    if bundle.rendered_input is None or hashlib.sha256(bundle.rendered_input.encode()).hexdigest() != bundle.rendered_input_hash:
        add("BUNDLE_INTEGRITY", "plan", "Stored model input does not match its hash")
    try:
        rendered_groups = json.loads(bundle.rendered_input or "")["evidence"]
        delivered_aliases = {
            alias
            for group in rendered_groups
            for alias in [group["alias"], *group["evidence_refs"]]
        }
    except (ValueError, KeyError, TypeError):
        delivered_aliases = set()
        add("BUNDLE_INTEGRITY", "plan", "Stored model input cannot be parsed")
    if delivered_aliases != set(bundle.aliases):
        add("BUNDLE_INTEGRITY", "plan", "Alias map differs from the exact delivered input")

    repository_names = {repo.slug for repo in config.repositories}
    aliases = bundle.aliases
    claim_ids: set[str] = set()
    valid_facts: set[str] = set()

    def evidence_for(ref: str, claim_id: str) -> Evidence | None:
        evidence_id = aliases.get(ref)
        if not ref.startswith("E") or evidence_id is None or ref not in delivered_aliases:
            add("UNKNOWN_EVIDENCE", claim_id, f"Unknown evidence alias {ref}")
            return None
        evidence = session.get(Evidence, evidence_id)
        if evidence is None or evidence.workspace_snapshot_id != snapshot:
            add("STALE_EVIDENCE", claim_id, f"Evidence {ref} is absent from the bundle snapshot")
            return None
        if evidence.origin_kind == "source":
            source = session.get(SourceFile, evidence.file_id)
            if source is None or hashlib.sha256(source.content).hexdigest() != source.content_hash:
                add("STALE_EVIDENCE", claim_id, f"Source bytes for {ref} changed")
                return None
            if evidence.start_line < 1 or evidence.end_line > source.line_count or evidence.start_line > evidence.end_line:
                add("INVALID_COORDINATES", claim_id, f"Evidence {ref} has invalid coordinates")
                return None
        elif evidence.config_hash != config.digest():
            add("STALE_EVIDENCE", claim_id, f"Configuration for {ref} changed")
            return None
        return evidence

    def file_for(repository: str, path: str) -> SourceFile | None:
        return session.scalar(
            select(SourceFile)
            .join(RepositorySnapshot, SourceFile.repository_snapshot_id == RepositorySnapshot.id)
            .join(Repository, RepositorySnapshot.repository_id == Repository.id)
            .where(RepositorySnapshot.workspace_snapshot_id == snapshot,
                   Repository.slug == repository, SourceFile.path == path)
        )

    def file_at_path(path: str) -> SourceFile | None:
        return session.scalar(
            select(SourceFile)
            .join(RepositorySnapshot, SourceFile.repository_snapshot_id == RepositorySnapshot.id)
            .where(RepositorySnapshot.workspace_snapshot_id == snapshot, SourceFile.path == path)
        )

    def service_for_file(file_id: str | None) -> str | None:
        if file_id is None:
            return None
        return session.scalar(
            select(Repository.service)
            .join(RepositorySnapshot, Repository.id == RepositorySnapshot.repository_id)
            .join(SourceFile, SourceFile.repository_snapshot_id == RepositorySnapshot.id)
            .where(SourceFile.id == file_id, RepositorySnapshot.workspace_snapshot_id == snapshot)
        )

    for fact in plan.facts:
        before = len(findings)
        if fact.claim_id in claim_ids:
            add("DUPLICATE_CLAIM", fact.claim_id, "Claim ID is repeated")
        claim_ids.add(fact.claim_id)
        refs = [evidence_for(ref, fact.claim_id) for ref in fact.evidence_refs]
        evidences = [e for e in refs if e is not None]
        if fact.kind == "file":
            source = file_for(fact.repository, fact.path)
            if source is None:
                add(
                    "WRONG_REPOSITORY" if file_at_path(fact.path) is not None else "FILE_NOT_FOUND",
                    fact.claim_id,
                    "Claimed file is absent from this repository in the bundle snapshot",
                )
            if source is None or not evidences or not any(e.file_id == source.id for e in evidences):
                add("UNRELATED_EVIDENCE", fact.claim_id, "Citations do not prove this file")
            if source is not None and any(e.file_id != source.id for e in evidences):
                add("UNRELATED_EVIDENCE", fact.claim_id, "Citation points to another file")
        elif fact.kind == "depends_on":
            edge = session.get(GraphEdge, fact.edge_id)
            if (edge is None or edge.workspace_snapshot_id != snapshot or
                edge.source_id != fact.source_node_id or edge.target_id != fact.target_node_id or
                edge.kind != fact.relation or edge.resolution_status != "resolved"):
                add("FABRICATED_RELATIONSHIP", fact.claim_id, "No matching resolved edge")
            elif {e.id for e in evidences} != set(edge.evidence_ids):
                add("UNRELATED_EVIDENCE", fact.claim_id, "Citations differ from edge provenance")
            if not any(
                alias.startswith("R") and alias in delivered_aliases and value == fact.edge_id
                for alias, value in aliases.items()
            ):
                add("RELATION_NOT_IN_BUNDLE", fact.claim_id, "Relationship was not supplied to planner")
        else:
            node = session.get(GraphNode, fact.node_id)
            if node is None or node.workspace_snapshot_id != snapshot:
                add("FABRICATED_NODE", fact.claim_id, "Node is absent from the snapshot")
            elif not evidences or node.evidence_id not in {e.id for e in evidences}:
                add("UNRELATED_EVIDENCE", fact.claim_id, "Citations do not prove this node")
            if fact.kind == "symbol" and node is not None:
                source = file_for(fact.repository, fact.path)
                if node.kind not in {"function", "class"}:
                    add("SYMBOL_NOT_FOUND", fact.claim_id, "Node is not a supported symbol kind")
                if source is None:
                    add("WRONG_REPOSITORY" if file_at_path(fact.path) else "FILE_NOT_FOUND",
                        fact.claim_id, "Symbol file is absent from the claimed repository")
                elif node.file_id != source.id:
                    add("WRONG_REPOSITORY", fact.claim_id, "Symbol belongs to another file")
            if fact.kind == "route" and node is not None:
                attrs = node.attributes
                if node.kind != "route" or attrs.get("path") != fact.path_template:
                    add("ROUTE_NOT_FOUND", fact.claim_id, "Route identity differs")
                if attrs.get("method") != fact.method:
                    add("ROUTE_METHOD_MISMATCH", fact.claim_id, "Route method differs")
                if service_for_file(node.file_id) != fact.service:
                    add("WRONG_SERVICE", fact.claim_id, "Route service differs")
            if fact.kind == "database_entity" and node is not None:
                attrs = node.attributes
                if node.kind != "database_entity" or attrs.get("table") != fact.table:
                    add("DATABASE_ENTITY_NOT_FOUND", fact.claim_id, "Database table identity differs")
                if attrs.get("database") != fact.database or attrs.get("schema") != fact.schema_name:
                    add("DATABASE_NAMESPACE_MISMATCH", fact.claim_id, "Database or schema differs")
        if len(findings) == before and all(refs):
            valid_facts.add(fact.claim_id)

    for change in plan.changes:
        if change.claim_id in claim_ids:
            add("DUPLICATE_CLAIM", change.claim_id, "Claim ID is repeated")
        claim_ids.add(change.claim_id)
        path = PurePosixPath(change.path)
        if (change.repository not in repository_names or not change.path or path.is_absolute() or
            "\\" in change.path or ":" in change.path or
            any(part in {"", ".", "..", ".git"} for part in change.path.split("/"))):
            add("UNSAFE_PATH", change.claim_id, "Change path is outside a configured repository")
        elif change.kind == "modify_file" and file_for(change.repository, change.path) is None:
            add("FABRICATED_FILE", change.claim_id, "Modified file is absent from the snapshot")
        elif change.kind == "create_file" and file_for(change.repository, change.path) is not None:
            add("FILE_ALREADY_EXISTS", change.claim_id, "Created file already exists")
        if any(fact_id not in valid_facts for fact_id in change.supporting_fact_ids):
            add("UNSUPPORTED_CHANGE", change.claim_id, "Supporting facts are missing or invalid")
        if change.kind == "modify_file" and not any(
            fact.claim_id in valid_facts and fact.claim_id in change.supporting_fact_ids
            and fact.kind in {"file", "symbol"}
            and fact.repository == change.repository and fact.path == change.path
            for fact in plan.facts
        ):
            add("UNRELATED_EVIDENCE", change.claim_id, "No supporting fact identifies the modified file")

    for command in plan.verification:
        if command.claim_id in claim_ids:
            add("DUPLICATE_CLAIM", command.claim_id, "Claim ID is repeated")
        claim_ids.add(command.claim_id)
        if command.command_id not in {item.get("id") for item in config.verification_commands}:
            add("UNAPPROVED_COMMAND", command.claim_id, "Command ID is not configured")
        if any(fact_id not in valid_facts for fact_id in command.supporting_fact_ids):
            add("UNSUPPORTED_VERIFICATION", command.claim_id, "Supporting facts are missing or invalid")

    for risk in plan.risks:
        if risk.claim_id in claim_ids:
            add("DUPLICATE_CLAIM", risk.claim_id, "Claim ID is repeated")
        claim_ids.add(risk.claim_id)
        for ref in risk.evidence_refs:
            evidence_for(ref, risk.claim_id)
    for unknown in plan.unknowns:
        if unknown.claim_id in claim_ids:
            add("DUPLICATE_CLAIM", unknown.claim_id, "Claim ID is repeated")
        claim_ids.add(unknown.claim_id)
    claims = [*plan.facts, *plan.changes, *plan.verification, *plan.risks, *plan.unknowns]
    by_claim: dict[str, list[dict[str, str]]] = {}
    for finding in findings:
        by_claim.setdefault(finding["claim_id"], []).append(finding)
    claim_results = [
        {
            "claim_id": claim.claim_id,
            "status": (
                "stale" if any(item["code"].startswith("STALE") for item in by_claim.get(claim.claim_id, [])) or
                any(item["code"] == "STALE_SNAPSHOT" for item in by_claim.get("plan", []))
                else "unsupported" if by_claim.get(claim.claim_id)
                else "unverifiable" if claim.kind in {"risk", "unknown"}
                else "supported"
            ),
            "findings": by_claim.get(claim.claim_id, []),
        }
        for claim in claims
    ]
    codes = {finding["code"] for finding in findings}
    return {
        "valid": not findings,
        "schema_valid": True,
        "references_valid": not bool(codes & {"UNKNOWN_EVIDENCE", "STALE_EVIDENCE", "WRONG_BUNDLE", "UNSUPPORTED_CHANGE", "UNSUPPORTED_VERIFICATION", "FILE_NOT_FOUND", "SYMBOL_NOT_FOUND", "WRONG_REPOSITORY"}),
        "relationships_valid": not bool(codes & {"FABRICATED_RELATIONSHIP", "RELATION_NOT_IN_BUNDLE", "ROUTE_NOT_FOUND", "ROUTE_METHOD_MISMATCH", "WRONG_SERVICE", "DATABASE_ENTITY_NOT_FOUND", "DATABASE_NAMESPACE_MISMATCH"}),
        "provenance_valid": not bool(codes & {"UNRELATED_EVIDENCE", "INVALID_COORDINATES", "BUNDLE_INTEGRITY"}),
        "snapshot_current": "STALE_SNAPSHOT" not in codes,
        "commands_allowed": "UNAPPROVED_COMMAND" not in codes,
        "semantic_review_required": True,
        "claims": claim_results,
        "findings": findings,
        "checked_facts": len(plan.facts),
        "checked_changes": len(plan.changes),
        "model_calls": 0,
    }
