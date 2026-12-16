from __future__ import annotations

import hashlib
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import bm25s

from graphguard.retrieval.rank import EDGE_WEIGHTS, GraphLink, tokens

INDEX_VERSION = "chunk-bm25-v1"


@dataclass(frozen=True)
class ChunkDocument:
    chunk_id: str
    file_id: str
    repository: str
    path: str
    evidence_id: str
    start_line: int
    end_line: int
    content_hash: str
    search_text: str
    identifiers: tuple[str, ...]


@dataclass(frozen=True)
class ChunkHit:
    chunk_id: str
    file_id: str
    repository: str
    path: str
    evidence_id: str
    start_line: int
    end_line: int
    score: float
    bm25_score: float
    exact_score: float
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class RetrievalResult:
    chunks: tuple[ChunkHit, ...]
    files: tuple[dict, ...]
    cache_status: str
    latency_ms: float


def _fingerprint(snapshot_id: str, documents: list[ChunkDocument]) -> str:
    digest = hashlib.sha256((INDEX_VERSION + "\0" + snapshot_id).encode())
    for doc in documents:
        digest.update(doc.chunk_id.encode())
        digest.update(doc.content_hash.encode())
        digest.update(hashlib.sha256(doc.search_text.encode()).digest())
    return digest.hexdigest()


def _load_index(
    snapshot_id: str, documents: list[ChunkDocument], cache_root: Path
) -> tuple[bm25s.BM25, str]:
    cache_root.mkdir(parents=True, exist_ok=True)
    target = cache_root / _fingerprint(snapshot_id, documents)
    if target.is_dir():
        return bm25s.BM25.load(str(target), mmap=True), "disk_hit"
    index = bm25s.BM25()
    index.index([tokens(doc.search_text) for doc in documents])
    temporary = cache_root / f".{uuid4().hex}.tmp"
    try:
        index.save(str(temporary))
        try:
            os.rename(temporary, target)
        except FileExistsError:
            shutil.rmtree(temporary)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    return index, "built"


def retrieve_chunks(
    snapshot_id: str,
    issue: str,
    documents: list[ChunkDocument],
    links: list[GraphLink],
    cache_root: Path,
    *,
    lexical_limit: int = 30,
    seed_limit: int = 8,
    max_hops: int = 2,
    max_visited: int = 100,
    use_exact: bool = True,
    use_graph: bool = True,
) -> RetrievalResult:
    started = perf_counter()
    if not documents or not issue.strip():
        return RetrievalResult((), (), "unused", round((perf_counter() - started) * 1000, 3))
    ordered = sorted(documents, key=lambda doc: doc.chunk_id)
    query = tokens(issue)
    if not query:
        return RetrievalResult((), (), "unused", round((perf_counter() - started) * 1000, 3))
    index, cache_status = _load_index(snapshot_id, ordered, cache_root)
    bm25_scores = index.get_scores(query)
    bm25_order = sorted(
        range(len(ordered)), key=lambda i: (-float(bm25_scores[i]), ordered[i].chunk_id)
    )
    issue_folded = issue.casefold()
    exact_scores = [
        sum(
            1
            for name in (doc.path, *doc.identifiers)
            if name.casefold() in issue_folded and len(name) > 2
        )
        for doc in ordered
    ]
    exact_order = [
        i
        for i in sorted(range(len(ordered)), key=lambda i: (-exact_scores[i], ordered[i].chunk_id))
        if exact_scores[i]
    ]
    scores: dict[str, float] = {}
    bm25_component: dict[str, float] = {}
    exact_component: dict[str, float] = {}
    reasons: dict[str, set[str]] = {}
    for rank, i in enumerate(bm25_order[:lexical_limit], 1):
        if bm25_scores[i] <= 0:
            continue
        chunk_id = ordered[i].chunk_id
        value = 1 / (60 + rank)
        scores[chunk_id] = scores.get(chunk_id, 0.0) + value
        bm25_component[chunk_id] = float(bm25_scores[i])
        reasons.setdefault(chunk_id, set()).add("bm25")
    for rank, i in enumerate(exact_order[:lexical_limit] if use_exact else [], 1):
        chunk_id = ordered[i].chunk_id
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (60 + rank)
        exact_component[chunk_id] = float(exact_scores[i])
        reasons.setdefault(chunk_id, set()).add("exact")
    by_chunk = {doc.chunk_id: doc for doc in ordered}
    position = {doc.chunk_id: i for i, doc in enumerate(ordered)}
    best_by_file: dict[str, str] = {}
    for chunk_id in sorted(scores, key=lambda key: (-scores[key], key)):
        best_by_file.setdefault(by_chunk[chunk_id].file_id, chunk_id)
    seeds = list(best_by_file)[:seed_limit]
    file_scores = {file_id: scores[chunk_id] for file_id, chunk_id in best_by_file.items()}
    file_reasons: dict[str, set[str]] = {
        file_id: set(reasons[chunk_id]) for file_id, chunk_id in best_by_file.items()
    }
    file_evidence: dict[str, set[str]] = {
        file_id: {by_chunk[chunk_id].evidence_id} for file_id, chunk_id in best_by_file.items()
    }
    neighbors: dict[str, list[tuple[str, GraphLink]]] = {}
    for link in links if use_graph else []:
        if link.source_file_id == link.target_file_id or not link.evidence_ids:
            continue
        neighbors.setdefault(link.source_file_id, []).append((link.target_file_id, link))
        neighbors.setdefault(link.target_file_id, []).append((link.source_file_id, link))
    all_file_chunks: dict[str, list[ChunkDocument]] = {}
    for doc in ordered:
        all_file_chunks.setdefault(doc.file_id, []).append(doc)
    frontier = [(file_id, 0, file_scores[file_id]) for file_id in seeds]
    visited = set(seeds)
    while frontier:
        current, hop, parent_score = frontier.pop(0)
        if hop >= max_hops:
            continue
        for neighbor, link in sorted(
            neighbors.get(current, ()), key=lambda item: (item[0], item[1].kind)
        ):
            if (
                neighbor not in all_file_chunks
                or neighbor in visited
                or len(visited) >= max_visited
            ):
                continue
            visited.add(neighbor)
            related = max(
                all_file_chunks[neighbor],
                key=lambda doc: (float(bm25_scores[position[doc.chunk_id]]), doc.chunk_id),
            )
            best_by_file.setdefault(neighbor, related.chunk_id)
            contribution = (
                parent_score
                * EDGE_WEIGHTS.get(link.kind, 0.2)
                * 0.7
                / max(1, len(neighbors.get(current, ())))
            )
            file_scores[neighbor] = file_scores.get(neighbor, 0.0) + contribution
            file_reasons.setdefault(neighbor, set()).add(f"graph:{link.kind}:{hop + 1}")
            file_evidence.setdefault(neighbor, set()).update(link.evidence_ids)
            file_evidence[neighbor].add(related.evidence_id)
            frontier.append((neighbor, hop + 1, contribution))
    hits = tuple(
        ChunkHit(
            doc.chunk_id,
            doc.file_id,
            doc.repository,
            doc.path,
            doc.evidence_id,
            doc.start_line,
            doc.end_line,
            scores[doc.chunk_id],
            bm25_component.get(doc.chunk_id, 0.0),
            exact_component.get(doc.chunk_id, 0.0),
            tuple(sorted(reasons.get(doc.chunk_id, ()))),
        )
        for doc in (
            by_chunk[chunk_id] for chunk_id in sorted(scores, key=lambda key: (-scores[key], key))
        )
    )
    files = tuple(
        {
            "file_id": file_id,
            "repository": by_chunk[best_by_file[file_id]].repository,
            "path": by_chunk[best_by_file[file_id]].path,
            "best_chunk_id": best_by_file[file_id],
            "score": file_scores[file_id],
            "reasons": sorted(file_reasons.get(file_id, ())),
            "evidence_ids": sorted(file_evidence.get(file_id, ())),
        }
        for file_id in sorted(file_scores, key=lambda key: (-file_scores[key], key))
    )
    return RetrievalResult(hits, files, cache_status, round((perf_counter() - started) * 1000, 3))
