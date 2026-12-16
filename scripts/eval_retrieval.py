"""Run file-level retrieval ablations on the hand-labeled synthetic fixtures."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from statistics import mean

from graphguard.config import Settings, load_workspace
from graphguard.db import (
    Chunk,
    GraphEdge,
    GraphNode,
    Repository,
    RepositorySnapshot,
    SourceFile,
    Workspace,
)
from graphguard.ingestion.indexer import workspace_id
from graphguard.retrieval.chunk_index import ChunkDocument, retrieve_chunks
from graphguard.retrieval.rank import GraphLink
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
VARIANTS = {
    "bm25": {"use_exact": False, "use_graph": False},
    "bm25_exact": {"use_exact": True, "use_graph": False},
    "bm25_exact_graph": {"use_exact": True, "use_graph": True},
}


def score(ranked: list[str], relevant: set[str]) -> dict:
    positions = [index for index, file in enumerate(ranked, 1) if file in relevant]
    return {
        "recall_at_5": len(set(ranked[:5]) & relevant) / len(relevant),
        "recall_at_10": len(set(ranked[:10]) & relevant) / len(relevant),
        "recall_at_20": len(set(ranked[:20]) & relevant) / len(relevant),
        "reciprocal_rank": 1 / min(positions) if positions else 0.0,
        "relevant_in_candidate_corpus": len(relevant),
        "impact_set_size": len(ranked),
    }


def main() -> None:
    settings = Settings()
    config = load_workspace(settings.workspace_config)
    labels = json.loads((ROOT / "fixtures" / "evaluation_cases.json").read_text(encoding="utf-8"))
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        workspace = session.get(Workspace, workspace_id(config))
        if workspace is None or workspace.active_snapshot_id is None:
            raise RuntimeError("Run ./scripts/gg.ps1 demo before evaluation")
        snapshot = workspace.active_snapshot_id
        rows = session.execute(
            select(Chunk, SourceFile, Repository)
            .join(SourceFile, Chunk.file_id == SourceFile.id)
            .join(RepositorySnapshot, SourceFile.repository_snapshot_id == RepositorySnapshot.id)
            .join(Repository, RepositorySnapshot.repository_id == Repository.id)
            .where(Chunk.workspace_snapshot_id == snapshot)
        ).all()
        documents = [
            ChunkDocument(chunk.id, source.id, repo.slug, source.path, chunk.evidence_id,
                          chunk.start_line, chunk.end_line, chunk.content_hash,
                          chunk.search_text, tuple(chunk.identifiers or ()))
            for chunk, source, repo in rows
        ]
        node_files = {
            node.id: node.file_id
            for node in session.scalars(select(GraphNode).where(GraphNode.workspace_snapshot_id == snapshot))
            if node.file_id
        }
        links = [
            GraphLink(node_files[edge.source_id], node_files[edge.target_id], edge.kind,
                      tuple(edge.evidence_ids))
            for edge in session.scalars(select(GraphEdge).where(GraphEdge.workspace_snapshot_id == snapshot))
            if edge.source_id in node_files and edge.target_id in node_files
            and edge.resolution_status in {"resolved", "observed"}
        ]
    engine.dispose()
    corpus = {f"{doc.repository}:{doc.path}" for doc in documents}
    cache = ROOT / ".local" / "retrieval"
    cases = []
    for case in labels["cases"]:
        relevant = set(case["relevant_files"])
        if not relevant <= corpus:
            raise ValueError(f"Gold files absent from corpus for {case['id']}: {sorted(relevant - corpus)}")
        variants = {}
        for name, options in VARIANTS.items():
            result = retrieve_chunks(snapshot, case["issue"], documents, links, cache, **options)
            ranked = [f"{row['repository']}:{row['path']}" for row in result.files]
            variants[name] = {**score(ranked, relevant), "ranked_files": ranked,
                              "retrieval_latency_ms": result.latency_ms,
                              "cache_status": result.cache_status}
        cases.append({"id": case["id"], "split": case["split"], "variants": variants})
    aggregate = {}
    for split in ("development", "heldout"):
        subset = [case for case in cases if case["split"] == split]
        aggregate[split] = {
            name: {metric: round(mean(case["variants"][name][metric] for case in subset), 4)
                   for metric in ("recall_at_5", "recall_at_10", "recall_at_20", "reciprocal_rank", "impact_set_size")}
            for name in VARIANTS
        }
    output = {"benchmark": "synthetic fixture file-level retrieval", "snapshot_id": snapshot,
              "case_count": len(cases), "corpus_files": len(corpus), "corpus_chunks": len(documents),
              "provenance": labels["provenance"], "settings": {"lexical_limit": 30,
              "seed_limit": 8, "max_hops": 2, "max_visited": 100},
              "aggregate": aggregate, "cases": cases}
    target = ROOT / ".local" / "eval"
    target.mkdir(parents=True, exist_ok=True)
    (target / "retrieval.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    with (target / "retrieval.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=[
            "case_id", "split", "variant", "recall_at_5", "recall_at_10",
            "recall_at_20", "reciprocal_rank", "impact_set_size", "retrieval_latency_ms",
        ])
        writer.writeheader()
        for case in cases:
            for name, metrics in case["variants"].items():
                writer.writerow({"case_id": case["id"], "split": case["split"],
                                 "variant": name, **{key: metrics[key] for key in writer.fieldnames[3:]}})
    print(json.dumps({key: output[key] for key in ("snapshot_id", "case_count", "corpus_files", "corpus_chunks", "aggregate")}, indent=2))
    print(f"Detailed per-case result: {target / 'retrieval.json'}")


if __name__ == "__main__":
    main()
