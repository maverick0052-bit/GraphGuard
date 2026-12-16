from __future__ import annotations

from sqlalchemy.orm import Session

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
    CreateFile,
    FileFact,
    ModifyFile,
    RelationshipFact,
)


def expand_compact_plan(
    compact: CompactPlan, issue: str, bundle: EvidenceBundle, session: Session
) -> ChangePlan:
    """Resolve model-selected aliases using trusted bundle and snapshot records."""
    aliases = bundle.aliases
    facts = []
    file_facts: dict[str, FileFact] = {}
    evidence_aliases = {
        evidence_id: alias for alias, evidence_id in aliases.items() if alias.startswith("E")
    }
    for item in compact.facts:
        if item.kind == "file":
            evidence_rows = []
            for alias in item.evidence_refs:
                evidence_id = aliases.get(alias) if alias.startswith("E") else None
                evidence = session.get(Evidence, evidence_id) if evidence_id else None
                if evidence is None or evidence.workspace_snapshot_id != bundle.workspace_snapshot_id or evidence.file_id is None:
                    raise ValueError(f"Invalid file evidence alias: {alias}")
                evidence_rows.append(evidence)
            file_ids = {evidence.file_id for evidence in evidence_rows}
            if len(file_ids) != 1:
                raise ValueError(f"File claim cites different files: {item.claim_id}")
            source = session.get(SourceFile, evidence_rows[0].file_id)
            repo_snapshot = session.get(RepositorySnapshot, source.repository_snapshot_id) if source else None
            repo = session.get(Repository, repo_snapshot.repository_id) if repo_snapshot else None
            if repo is None or repo_snapshot.workspace_snapshot_id != bundle.workspace_snapshot_id:
                raise ValueError(f"File alias is outside bundle snapshot: {item.claim_id}")
            fact = FileFact(claim_id=item.claim_id, repository=repo.slug, path=source.path,
                            evidence_refs=item.evidence_refs)
            facts.append(fact)
            file_facts[item.claim_id] = fact
        else:
            edge_id = aliases.get(item.relation_ref) if item.relation_ref.startswith("R") else None
            edge = session.get(GraphEdge, edge_id) if edge_id else None
            if edge is None or edge.workspace_snapshot_id != bundle.workspace_snapshot_id:
                raise ValueError(f"Invalid relationship alias: {item.relation_ref}")
            refs = [evidence_aliases.get(evidence_id) for evidence_id in edge.evidence_ids]
            if not refs or any(ref is None for ref in refs):
                raise ValueError(f"Relationship provenance missing from bundle: {item.relation_ref}")
            facts.append(RelationshipFact(
                claim_id=item.claim_id, source_node_id=edge.source_id, target_node_id=edge.target_id,
                edge_id=edge.id, relation=edge.kind, evidence_refs=refs,
            ))
    changes = []
    for item in compact.changes:
        if item.kind == "modify_file":
            file_fact = file_facts.get(item.file_fact_id)
            if file_fact is None or item.file_fact_id not in item.supporting_fact_ids:
                raise ValueError(f"Modify claim lacks a cited file fact: {item.claim_id}")
            changes.append(ModifyFile(
                claim_id=item.claim_id, repository=file_fact.repository, path=file_fact.path,
                action=item.action, rationale=item.rationale,
                supporting_fact_ids=item.supporting_fact_ids, order=item.order,
            ))
        else:
            changes.append(CreateFile(
                claim_id=item.claim_id, repository=item.repository, path=item.path,
                action=item.action, rationale=item.rationale,
                supporting_fact_ids=item.supporting_fact_ids, order=item.order,
            ))
    return ChangePlan(
        workspace_snapshot_id=bundle.workspace_snapshot_id, evidence_bundle_id=bundle.id,
        issue=issue, summary=compact.summary, facts=facts, changes=changes,
        verification=compact.verification, risks=compact.risks, unknowns=compact.unknowns,
    )
