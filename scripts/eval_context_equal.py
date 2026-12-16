"""Compare reference/compact serialization for identical source-backed groups."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from graphguard import api
from graphguard.config import load_workspace
from graphguard.context.build import build_evidence_groups
from graphguard.context.select import ContextSettings, render_fixed_context
from graphguard.db import RetrievalRun
from graphguard.ingestion.indexer import workspace_id
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
ISSUE = "Add currency support to checkout"


def main() -> None:
    config = load_workspace(api.settings.workspace_config)
    ws_id = workspace_id(config)
    with Session(api.engine) as session:
        retrieved = api.retrieve_workspace(ws_id, api.RetrieveRequest(issue=ISSUE), session)
        previews = {
            mode: api.context_preview(
                ws_id, api.ContextPreviewRequest(retrieval_run_id=retrieved["retrieval_run_id"],
                                                 issue=ISSUE, mode=mode), session,
            )
            for mode in ("reference", "compact")
        }
        run = session.get(RetrievalRun, retrieved["retrieval_run_id"])
        groups = build_evidence_groups(session, retrieved["snapshot_id"], ISSUE, run.results)
        selected_reference = previews["reference"]["accounting"]["selected_groups"]
        selected_compact = set(previews["compact"]["accounting"]["selected_groups"])
        common = tuple(group_id for group_id in selected_reference if group_id in selected_compact)
        essential = {group.group_id for group in groups if group.essential}
        if not essential <= set(common):
            raise RuntimeError(f"Common coverage loses required groups: {sorted(essential - set(common))}")
        envelope = json.loads(previews["reference"]["rendered_input"])
        fixed = {
            mode: render_fixed_context(
                ISSUE, groups, common, system=envelope["system"], schema=envelope["schema"],
                mode=mode, settings=ContextSettings(input_ceiling=6000),
            )
            for mode in ("reference", "compact")
        }
    result = {
        "protocol": "offline equal-group context comparison; no model calls",
        "snapshot_id": retrieved["snapshot_id"], "issue": ISSUE,
        "candidate_groups": len(groups), "common_group_ids": common,
        "essential_group_ids": sorted(essential), "input_ceiling_estimated_tokens": 6000,
        "independent_selection": {
            mode: {"groups": len(previews[mode]["accounting"]["selected_groups"]),
                   "estimated_input_tokens": previews[mode]["accounting"]["estimated_input_tokens"],
                   "serialized_bytes": previews[mode]["accounting"]["serialized_bytes"]}
            for mode in previews
        },
        "equal_coverage": {
            mode: {"groups": len(common), "estimated_input_tokens": fixed[mode].estimated_input_tokens,
                   "serialized_bytes": len(fixed[mode].rendered_input.encode()),
                   "input_sha256": hashlib.sha256(fixed[mode].rendered_input.encode()).hexdigest()}
            for mode in fixed
        },
        "model_calls": 0,
    }
    target = ROOT / ".local" / "eval"
    target.mkdir(parents=True, exist_ok=True)
    (target / "context_equal.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["equal_coverage"], indent=2))
    print(f"Detailed result: {target / 'context_equal.json'}")


if __name__ == "__main__":
    main()
