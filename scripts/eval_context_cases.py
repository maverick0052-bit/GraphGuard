"""Compare fixed evidence groups across all labeled issues without model calls."""

from __future__ import annotations

import json
from pathlib import Path

from graphguard import api
from graphguard.config import load_workspace
from graphguard.context.build import build_evidence_groups
from graphguard.context.select import ContextError, ContextSettings, render_fixed_context
from graphguard.db import Evidence, Repository, RepositorySnapshot, RetrievalRun, SourceFile
from graphguard.ingestion.indexer import workspace_id
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    config = load_workspace(api.settings.workspace_config)
    workspace = workspace_id(config)
    labels = json.loads((ROOT / "fixtures" / "evaluation_cases.json").read_text(encoding="utf-8"))
    rows = []
    with Session(api.engine) as session:
        for case in labels["cases"]:
            issue = case["issue"]
            retrieved = api.retrieve_workspace(workspace, api.RetrieveRequest(issue=issue), session)
            preview = api.context_preview(workspace, api.ContextPreviewRequest(
                retrieval_run_id=retrieved["retrieval_run_id"], issue=issue, mode="reference"), session)
            run = session.get(RetrievalRun, retrieved["retrieval_run_id"])
            groups = build_evidence_groups(session, retrieved["snapshot_id"], issue, run.results)
            group_ids = preview["accounting"]["selected_groups"]
            group_map = {group.group_id: group for group in groups}
            essential = {group.group_id for group in groups if group.essential}
            if not essential <= set(group_ids):
                raise RuntimeError(f"Reference selection omitted essential groups for {case['id']}")
            envelope = json.loads(preview["rendered_input"])
            row = {"id": case["id"], "split": case["split"], "snapshot_id": retrieved["snapshot_id"],
                   "group_ids": group_ids, "essential_groups": len(essential), "model_calls": 0}
            try:
                fixed = {mode: render_fixed_context(issue, groups, group_ids,
                                                     system=envelope["system"], schema=envelope["schema"],
                                                     mode=mode, settings=ContextSettings(input_ceiling=6000))
                         for mode in ("reference", "compact")}
            except ContextError as exc:
                row["error"] = {"code": exc.code, "missing_groups": exc.missing_groups}
                rows.append(row)
                continue
            delivered_files = set()
            for group_id in group_ids:
                for evidence_id in group_map[group_id].evidence_ids:
                    evidence = session.get(Evidence, evidence_id)
                    if evidence is None or evidence.file_id is None:
                        continue
                    source = session.get(SourceFile, evidence.file_id)
                    repo_snapshot = session.get(RepositorySnapshot, source.repository_snapshot_id)
                    repository = session.get(Repository, repo_snapshot.repository_id)
                    delivered_files.add(f"{repository.slug}:{source.path}")
            relevant = set(case["relevant_files"])
            row.update({"groups": len(group_ids), "relevant_file_coverage": len(delivered_files & relevant) / len(relevant),
                        "missing_relevant_files": sorted(relevant - delivered_files),
                        "reference_estimated_tokens": fixed["reference"].estimated_input_tokens,
                        "compact_estimated_tokens": fixed["compact"].estimated_input_tokens,
                        "reference_bytes": len(fixed["reference"].rendered_input.encode()),
                        "compact_bytes": len(fixed["compact"].rendered_input.encode())})
            rows.append(row)
    result = {"protocol": "12-case offline equal-group comparison; 6000 estimated-token ceiling; no model calls",
              "cases": rows, "successful_cases": sum("error" not in row for row in rows),
              "model_calls": 0}
    destination = ROOT / ".local" / "eval"
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "context_cases.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"successful_cases": result["successful_cases"],
                      "failed_cases": [row["id"] for row in rows if "error" in row],
                      "case_count": len(rows), "model_calls": 0}, indent=2))


if __name__ == "__main__":
    main()
