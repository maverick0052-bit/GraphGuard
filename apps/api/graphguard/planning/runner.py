"""Bounded local-model attempts with explicit usage and deterministic repair checks."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from uuid import uuid4

import httpx
from sqlalchemy.orm import Session

from graphguard.config import WorkspaceConfig
from graphguard.context.build import build_evidence_groups
from graphguard.context.select import ContextError, ContextSettings, estimate_tokens, select_context
from graphguard.db import EvidenceBundle, RetrievalRun
from graphguard.planning.expand import expand_compact_plan
from graphguard.planning.providers import OllamaPlanner, ProviderOutputError
from graphguard.planning.schemas import ChangePlan, CompactPlan
from graphguard.planning.validate import validate_plan

MAX_CALLS = 2
TOTAL_TOKEN_BUDGET = 10_000
INPUT_CEILING = 6_000
OUTPUT_RESERVE = 1_200
SAFETY_MARGIN = 256


@dataclass(frozen=True)
class PlanningOutcome:
    plan: ChangePlan | None
    validation: dict | None
    bundle: EvidenceBundle
    attempts: tuple[dict, ...]
    status: str
    error: str | None

    @property
    def usage(self) -> dict:
        values = [attempt.get("usage", {}) for attempt in self.attempts]
        def summed(key: str) -> int | None:
            reported = [value.get(key) for value in values]
            return sum(reported) if reported and all(isinstance(item, int) for item in reported) else None
        return {"input_tokens": summed("input_tokens"), "output_tokens": summed("output_tokens"),
                "total_tokens": summed("total_tokens"), "model_calls": len(self.attempts),
                "attempts": list(self.attempts)}


def _repair_prompt(rendered_input: str, original: CompactPlan | None, findings: list[dict],
                   malformed: bool) -> str:
    base = json.loads(rendered_input)
    if malformed:
        base["repair"] = {
            "instruction": "Previous output did not match the schema. Return one complete valid response using the same evidence. Do not omit essential work.",
            "findings": findings,
        }
        return json.dumps(base, ensure_ascii=False, separators=(",", ":"))
    assert original is not None
    failed_ids = {finding["claim_id"] for finding in findings}
    affected_refs = set()
    for fact in original.facts:
        if fact.claim_id in failed_ids:
            affected_refs.update(getattr(fact, "evidence_refs", []))
            if hasattr(fact, "relation_ref"):
                affected_refs.add(fact.relation_ref)
    evidence = [group for group in base["evidence"]
                if group["alias"] in affected_refs or affected_refs.intersection(group["evidence_refs"])]
    payload = {
        "system": "Repair only the failing claims. Keep every other claim ID and content unchanged. Do not delete required work. Return the complete compact plan as schema-valid JSON.",
        "schema": base["schema"], "issue": base["issue"],
        "original_plan": original.model_dump(mode="json"), "findings": findings,
        "relevant_evidence": evidence,
        "allowed_aliases": sorted({alias for group in base["evidence"] for alias in
                                   [group["alias"], *group["evidence_refs"]]}),
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _unchanged_valid_claims(original: CompactPlan, repaired: CompactPlan,
                            failing_ids: set[str]) -> bool:
    def by_id(plan: CompactPlan) -> dict[str, dict]:
        return {claim.claim_id: claim.model_dump(mode="json")
                for group in (plan.facts, plan.changes, plan.verification, plan.risks, plan.unknowns)
                for claim in group}
    before, after = by_id(original), by_id(repaired)
    return before.keys() <= after.keys() and all(
        after[claim_id] == value for claim_id, value in before.items()
        if claim_id not in failing_ids
    )


def _expanded_bundle(
    session: Session, initial: EvidenceBundle, issue: str, spent: int
) -> EvidenceBundle | None:
    run = session.get(RetrievalRun, initial.retrieval_run_id)
    if run is None or initial.rendered_input is None:
        return None
    original = json.loads(initial.rendered_input)
    groups = build_evidence_groups(session, initial.workspace_snapshot_id, issue, run.results)
    try:
        selected = select_context(
            issue, groups, system=original["system"], schema=original["schema"],
            mode=initial.mode,
            settings=ContextSettings(input_ceiling=INPUT_CEILING,
                                     remaining_issue_budget=TOTAL_TOKEN_BUDGET - spent,
                                     soft_evidence_target=4_000),
        )
    except ContextError:
        return None
    if not set(initial.accounting.get("selected_groups", [])) < set(selected.selected_groups):
        return None
    expanded = EvidenceBundle(
        id=uuid4().hex, retrieval_run_id=initial.retrieval_run_id,
        workspace_snapshot_id=initial.workspace_snapshot_id, mode=initial.mode,
        aliases=selected.aliases,
        evidence_ids=[value for alias, value in selected.aliases.items() if alias.startswith("E")],
        rendered_input_hash=hashlib.sha256(selected.rendered_input.encode()).hexdigest(),
        rendered_input=selected.rendered_input,
        accounting={"candidate_groups": len(groups), "selected_groups": selected.selected_groups,
                    "omitted_groups": selected.omitted_groups,
                    "estimated_input_tokens": selected.estimated_input_tokens,
                    "estimated_evidence_tokens": selected.estimated_evidence_tokens,
                    "available_input_tokens": selected.available_input_tokens,
                    "serialized_bytes": len(selected.rendered_input.encode()),
                    "counting_method": selected.counting_method,
                    "expanded_from_bundle_id": initial.id, "model_calls": 0},
    )
    session.add(expanded)
    session.commit()
    return expanded


def run_model_planning(
    planner: OllamaPlanner, bundle: EvidenceBundle, issue: str,
    session: Session, config: WorkspaceConfig,
    record_attempt: Callable[[dict], None] | None = None,
) -> PlanningOutcome:
    if bundle.rendered_input is None:
        return PlanningOutcome(None, None, bundle, (), "failed", "Bundle has no rendered input")
    attempts: list[dict] = []
    spent = 0
    prompt = bundle.rendered_input
    active_bundle = bundle
    followup_kind = "repair"
    initial_compact: CompactPlan | None = None
    first_plan: ChangePlan | None = None
    first_validation: dict | None = None
    failing_ids: set[str] = set()
    for call_number in range(1, MAX_CALLS + 1):
        estimate = estimate_tokens(prompt)
        available = min(INPUT_CEILING, 8192 - OUTPUT_RESERVE - SAFETY_MARGIN,
                        TOTAL_TOKEN_BUDGET - spent - OUTPUT_RESERVE - SAFETY_MARGIN)
        if estimate > available or len(prompt.encode()) > 24_000:
            return PlanningOutcome(first_plan, first_validation, bundle, tuple(attempts),
                                   "budget_exceeded", "Combined planning budget cannot fit the next attempt")
        try:
            result = planner.generate(prompt)
            if not isinstance(result.plan, CompactPlan):
                raise TypeError("Local model returned a non-compact plan")
            compact = result.plan
            raw, usage = result.raw_output, result.usage
            provider_error = None
        except ProviderOutputError as exc:
            compact = None
            raw, usage, provider_error = exc.raw_output, exc.usage, str(exc)
        except (ValueError, TypeError, httpx.HTTPError) as exc:
            compact = None
            raw, usage, provider_error = "", {"input_tokens": None, "output_tokens": None,
                                                "total_tokens": None}, str(exc)
        spent += usage.get("total_tokens") if isinstance(usage.get("total_tokens"), int) else estimate + OUTPUT_RESERVE
        attempt = {"number": call_number, "kind": "generation" if call_number == 1 else followup_kind,
                   "bundle_id": active_bundle.id, "estimated_input_tokens": estimate,
                   "usage": usage, "raw_output_sha256": hashlib.sha256(raw.encode()).hexdigest(),
                   "raw_output_bytes": len(raw.encode()), "error": provider_error}
        attempts.append(attempt)
        if record_attempt:
            record_attempt(dict(attempt))
        if compact is None:
            if call_number == 1 and raw and provider_error:
                prompt = _repair_prompt(bundle.rendered_input, None,
                                        [{"code": "INVALID_MODEL_JSON", "detail": provider_error}], True)
                continue
            return PlanningOutcome(first_plan, first_validation, bundle, tuple(attempts),
                                   "partial" if followup_kind == "expansion" and first_validation and first_validation["valid"] else "failed",
                                   provider_error)
        if initial_compact is not None and not _unchanged_valid_claims(initial_compact, compact, failing_ids):
            return PlanningOutcome(first_plan, first_validation, bundle, tuple(attempts),
                                   "failed", "Repair changed or removed unaffected claims")
        try:
            expanded = expand_compact_plan(compact, issue, active_bundle, session)
        except ValueError as exc:
            if call_number == 1:
                initial_compact = compact
                failing_ids = {claim.claim_id for claim in compact.facts}
                prompt = _repair_prompt(bundle.rendered_input, compact,
                                        [{"code": "INVALID_ALIAS", "claim_id": "plan", "detail": str(exc)}], False)
                continue
            return PlanningOutcome(first_plan, first_validation, bundle, tuple(attempts),
                                   "partial" if followup_kind == "expansion" and first_validation and first_validation["valid"] else "failed",
                                   str(exc))
        validation = validate_plan(session, expanded, active_bundle, config)
        attempt["validation_codes"] = [finding["code"] for finding in validation["findings"]]
        if call_number == 1:
            first_plan, first_validation = expanded, validation
        if validation["valid"]:
            if call_number == 1 and any(item.needs_more_evidence for item in compact.unknowns):
                expanded_context = _expanded_bundle(session, bundle, issue, spent)
                if expanded_context is not None:
                    active_bundle = expanded_context
                    prompt = expanded_context.rendered_input
                    followup_kind = "expansion"
                    continue
            return PlanningOutcome(expanded, validation, active_bundle, tuple(attempts),
                                   "succeeded", None)
        if call_number == 1 and validation["snapshot_current"]:
            initial_compact = compact
            failing_ids = {finding["claim_id"] for finding in validation["findings"]}
            prompt = _repair_prompt(bundle.rendered_input, compact, validation["findings"], False)
            continue
        if followup_kind == "expansion" and first_validation and first_validation["valid"]:
            return PlanningOutcome(first_plan, first_validation, bundle, tuple(attempts),
                                   "partial", "Expanded model plan failed validation; original kept")
        return PlanningOutcome(expanded, validation, active_bundle, tuple(attempts),
                               "invalid", "Model plan failed deterministic validation")
    return PlanningOutcome(first_plan, first_validation, bundle, tuple(attempts),
                           "failed", "No valid model output")
