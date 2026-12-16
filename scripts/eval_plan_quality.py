"""Measure fixture-plan file coverage separately from structural evidence validity."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from statistics import mean

from graphguard import api
from graphguard.config import load_workspace
from graphguard.db import EvidenceBundle
from graphguard.ingestion.indexer import workspace_id
from graphguard.planning.providers import FixturePlanner
from graphguard.planning.validate import validate_plan
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    config = load_workspace(api.settings.workspace_config)
    workspace = workspace_id(config)
    labels = json.loads((ROOT / "fixtures" / "evaluation_cases.json").read_text(encoding="utf-8"))
    rows = []
    with Session(api.engine) as session:
        for case in labels["cases"]:
            retrieved = api.retrieve_workspace(workspace, api.RetrieveRequest(issue=case["issue"]), session)
            preview = api.context_preview(workspace, api.ContextPreviewRequest(
                retrieval_run_id=retrieved["retrieval_run_id"], issue=case["issue"], mode="compact"), session)
            bundle = session.get(EvidenceBundle, preview["bundle_id"])
            generated = FixturePlanner().generate(case["issue"], bundle, session, config)
            validation = validate_plan(session, generated.plan, bundle, config)
            planned = {f"{change.repository}:{change.path}" for change in generated.plan.changes}
            relevant = set(case["relevant_files"])
            matched = planned & relevant
            rows.append({"id": case["id"], "split": case["split"],
                         "structural_valid": validation["valid"],
                         "planned_files": sorted(planned), "gold_relevant_files": sorted(relevant),
                         "file_precision": len(matched) / len(planned) if planned else 0.0,
                         "file_recall": len(matched) / len(relevant),
                         "answerable_nonempty": bool(planned),
                         "unsupported_claims": sum(item["status"] == "unsupported" for item in validation["claims"]),
                         "semantic_issue_satisfaction": None,
                         "semantic_edit_adequacy": None,
                         "verification_adequacy": None,
                         "provider_model_calls": generated.usage["model_calls"]})
    aggregates = {}
    for split in ("development", "heldout"):
        subset = [row for row in rows if row["split"] == split]
        aggregates[split] = {"cases": len(subset), "mean_file_precision": mean(row["file_precision"] for row in subset),
                             "mean_file_recall": mean(row["file_recall"] for row in subset),
                             "structurally_valid": sum(row["structural_valid"] for row in subset),
                             "nonempty_plans": sum(row["answerable_nonempty"] for row in subset),
                             "semantic_quality_rated": 0}
    report = {"protocol": "fixture provider only; file localization proxy, not plan correctness",
              "snapshot_id": retrieved["snapshot_id"], "aggregates": aggregates, "cases": rows}
    destination = ROOT / ".local" / "eval"
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "plan_quality.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    with (destination / "plan_quality.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=["id", "split", "structural_valid", "file_precision",
                                                     "file_recall", "answerable_nonempty", "unsupported_claims"])
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row[key] for key in writer.fieldnames})
    print(json.dumps(aggregates, indent=2))


if __name__ == "__main__":
    main()
