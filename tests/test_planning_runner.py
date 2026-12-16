from __future__ import annotations

import json

from graphguard.db import EvidenceBundle
from graphguard.planning.providers import ProviderOutputError
from graphguard.planning.runner import _unchanged_valid_claims, run_model_planning
from graphguard.planning.schemas import CompactFileFact, CompactPlan


def bundle(prompt: str) -> EvidenceBundle:
    return EvidenceBundle(id="bundle", retrieval_run_id="run", workspace_snapshot_id="snapshot",
                          mode="compact", aliases={}, evidence_ids=[], rendered_input_hash="",
                          accounting={}, rendered_input=prompt)


class InvalidJsonPlanner:
    def __init__(self, total_tokens: int = 120):
        self.calls = 0
        self.total_tokens = total_tokens

    def generate(self, prompt):
        self.calls += 1
        raise ProviderOutputError("Invalid schema", "{}", {"input_tokens": self.total_tokens - 20,
                                                             "output_tokens": 20,
                                                             "total_tokens": self.total_tokens,
                                                             "model_calls": 1})


def test_malformed_output_gets_at_most_one_bounded_followup():
    planner = InvalidJsonPlanner()
    prompt = json.dumps({"schema": {}, "issue": "change", "evidence": []})
    outcome = run_model_planning(planner, bundle(prompt), "change", None, None)
    assert planner.calls == 2
    assert outcome.status == "failed"
    assert outcome.usage["total_tokens"] == 240
    assert len(outcome.attempts) == 2


def test_combined_budget_blocks_followup_before_dispatch():
    planner = InvalidJsonPlanner(6_000)
    prompt = json.dumps({"schema": {}, "issue": "change", "evidence": [],
                         "padding": "x" * 13_000})
    outcome = run_model_planning(planner, bundle(prompt), "change", None, None)
    assert planner.calls == 1
    assert outcome.status == "budget_exceeded"
    assert outcome.usage["model_calls"] == 1


def test_repair_cannot_delete_or_rewrite_unaffected_claims():
    original = CompactPlan(summary="Review", facts=[
        CompactFileFact(claim_id="F1", evidence_refs=["E1"]),
        CompactFileFact(claim_id="F2", evidence_refs=["E2"]),
    ], changes=[], verification=[], risks=[], unknowns=[])
    deleted = original.model_copy(update={"facts": original.facts[:1]})
    rewritten = original.model_copy(update={"facts": [
        original.facts[0], CompactFileFact(claim_id="F2", evidence_refs=["E3"]),
    ]})
    fixed = original.model_copy(update={"facts": [
        CompactFileFact(claim_id="F1", evidence_refs=["E4"]), original.facts[1],
    ]})
    assert not _unchanged_valid_claims(original, deleted, {"F1"})
    assert not _unchanged_valid_claims(original, rewritten, {"F1"})
    assert _unchanged_valid_claims(original, fixed, {"F1"})
