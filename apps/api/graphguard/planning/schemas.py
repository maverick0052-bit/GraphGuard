from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FileFact(StrictModel):
    kind: Literal["file"] = "file"
    claim_id: str
    repository: str
    path: str
    evidence_refs: list[str] = Field(min_length=1)


class SymbolFact(StrictModel):
    kind: Literal["symbol"] = "symbol"
    claim_id: str
    node_id: str
    repository: str
    path: str
    evidence_refs: list[str] = Field(min_length=1)


class RelationshipFact(StrictModel):
    kind: Literal["depends_on"] = "depends_on"
    claim_id: str
    source_node_id: str
    target_node_id: str
    edge_id: str
    relation: str
    evidence_refs: list[str] = Field(min_length=1)


class RouteFact(StrictModel):
    kind: Literal["route"] = "route"
    claim_id: str
    node_id: str
    service: str
    method: str
    path_template: str
    evidence_refs: list[str] = Field(min_length=1)


class DatabaseFact(StrictModel):
    kind: Literal["database_entity"] = "database_entity"
    claim_id: str
    node_id: str
    database: str
    schema_name: str
    table: str
    evidence_refs: list[str] = Field(min_length=1)


Fact = Annotated[
    FileFact | SymbolFact | RelationshipFact | RouteFact | DatabaseFact,
    Field(discriminator="kind"),
]


class ModifyFile(StrictModel):
    kind: Literal["modify_file"] = "modify_file"
    claim_id: str
    repository: str
    path: str
    action: str
    rationale: str
    supporting_fact_ids: list[str] = Field(min_length=1)
    order: int = Field(ge=1)


class CreateFile(StrictModel):
    kind: Literal["create_file"] = "create_file"
    claim_id: str
    repository: str
    path: str
    action: str
    rationale: str
    supporting_fact_ids: list[str]
    order: int = Field(ge=1)


Change = Annotated[ModifyFile | CreateFile, Field(discriminator="kind")]


class VerificationCommand(StrictModel):
    kind: Literal["verification_command"] = "verification_command"
    claim_id: str
    command_id: str
    rationale: str
    supporting_fact_ids: list[str]


class Risk(StrictModel):
    kind: Literal["risk"] = "risk"
    claim_id: str
    assessment: str
    evidence_refs: list[str] = Field(default_factory=list)


class Unknown(StrictModel):
    kind: Literal["unknown"] = "unknown"
    claim_id: str
    description: str
    needs_more_evidence: bool = False


class ChangePlan(StrictModel):
    schema_version: Literal["1"] = "1"
    workspace_snapshot_id: str
    evidence_bundle_id: str
    issue: str
    summary: str
    facts: list[Fact]
    changes: list[Change]
    verification: list[VerificationCommand]
    risks: list[Risk]
    unknowns: list[Unknown]


class CompactFileFact(StrictModel):
    kind: Literal["file"] = "file"
    claim_id: str
    evidence_refs: list[str] = Field(min_length=1)


class CompactRelationshipFact(StrictModel):
    kind: Literal["depends_on"] = "depends_on"
    claim_id: str
    relation_ref: str


CompactFact = Annotated[
    CompactFileFact | CompactRelationshipFact, Field(discriminator="kind")
]


class CompactModifyFile(StrictModel):
    kind: Literal["modify_file"] = "modify_file"
    claim_id: str
    file_fact_id: str
    action: str
    rationale: str
    supporting_fact_ids: list[str] = Field(min_length=1)
    order: int = Field(ge=1)


class CompactCreateFile(StrictModel):
    kind: Literal["create_file"] = "create_file"
    claim_id: str
    repository: str
    path: str
    action: str
    rationale: str
    supporting_fact_ids: list[str]
    order: int = Field(ge=1)


CompactChange = Annotated[
    CompactModifyFile | CompactCreateFile, Field(discriminator="kind")
]


class CompactPlan(StrictModel):
    schema_version: Literal["1"] = "1"
    summary: str
    facts: list[CompactFact]
    changes: list[CompactChange]
    verification: list[VerificationCommand]
    risks: list[Risk]
    unknowns: list[Unknown]
