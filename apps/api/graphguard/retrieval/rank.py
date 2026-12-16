from __future__ import annotations

import re
from dataclasses import dataclass

import bm25s

CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
WORD = re.compile(r"[A-Za-z][A-Za-z0-9_]*|\d+")
EDGE_WEIGHTS = {
    "calls_route": 1.0,
    "writes_table": 0.9,
    "reads_table": 0.8,
    "calls": 0.8,
    "imports": 0.6,
    "declares_route": 0.5,
    "contains": 0.25,
}


def tokens(text: str) -> list[str]:
    result: list[str] = []
    for match in WORD.finditer(text):
        whole = match.group().casefold()
        result.append(whole)
        result.extend(
            part.casefold()
            for piece in match.group().split("_")
            for part in CAMEL_BOUNDARY.split(piece)
            if part and part.casefold() != whole
        )
    return result


@dataclass(frozen=True)
class Document:
    file_id: str
    repository: str
    path: str
    text: str
    names: tuple[str, ...] = ()


@dataclass(frozen=True)
class GraphLink:
    source_file_id: str
    target_file_id: str
    kind: str
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class RankedFile:
    file_id: str
    repository: str
    path: str
    score: float
    reasons: tuple[str, ...]
    evidence_ids: tuple[str, ...]


def retrieve(
    issue: str,
    documents: list[Document],
    links: list[GraphLink],
    *,
    lexical_limit: int = 30,
    seed_limit: int = 8,
    max_hops: int = 2,
    max_visited: int = 100,
) -> list[RankedFile]:
    if not documents or not issue.strip():
        return []
    ordered = sorted(documents, key=lambda doc: (doc.repository, doc.path, doc.file_id))
    query = tokens(issue)
    if not query:
        return []
    bm25 = bm25s.BM25()
    bm25.index([tokens(f"{doc.path} {doc.text}") for doc in ordered])
    # Explicit ordering removes ties that depend on library internals.
    all_scores = bm25.get_scores(query)
    bm25_order = sorted(
        range(len(ordered)), key=lambda i: (-float(all_scores[i]), ordered[i].file_id)
    )
    exact_scores = []
    issue_folded = issue.casefold()
    for i, doc in enumerate(ordered):
        names = (doc.path, *doc.names)
        score = sum(1 for name in names if name.casefold() in issue_folded)
        exact_scores.append((i, score))
    exact_order = [
        i
        for i, score in sorted(exact_scores, key=lambda pair: (-pair[1], ordered[pair[0]].file_id))
        if score
    ]
    combined: dict[str, float] = {}
    reasons: dict[str, set[str]] = {}
    evidence: dict[str, set[str]] = {}
    by_id = {doc.file_id: doc for doc in ordered}
    for rank, index in enumerate(bm25_order[:lexical_limit], 1):
        score = float(all_scores[index])
        if score <= 0:
            continue
        file_id = ordered[index].file_id
        combined[file_id] = combined.get(file_id, 0.0) + 1 / (60 + rank)
        reasons.setdefault(file_id, set()).add("bm25")
    for rank, index in enumerate(exact_order[:lexical_limit], 1):
        file_id = ordered[index].file_id
        combined[file_id] = combined.get(file_id, 0.0) + 1 / (60 + rank)
        reasons.setdefault(file_id, set()).add("exact")
    seeds = sorted(combined, key=lambda item: (-combined[item], item))[:seed_limit]
    adjacency: dict[str, list[tuple[str, GraphLink]]] = {}
    for link in links:
        if link.source_file_id == link.target_file_id or not link.evidence_ids:
            continue
        adjacency.setdefault(link.source_file_id, []).append((link.target_file_id, link))
        adjacency.setdefault(link.target_file_id, []).append((link.source_file_id, link))
    frontier = [(seed, 0, combined[seed]) for seed in seeds]
    visited = set(seeds)
    while frontier:
        current, hop, parent_score = frontier.pop(0)
        if hop >= max_hops:
            continue
        for neighbor, link in sorted(
            adjacency.get(current, []), key=lambda item: (item[0], item[1].kind)
        ):
            if neighbor not in by_id or neighbor in visited or len(visited) >= max_visited:
                continue
            visited.add(neighbor)
            degree_penalty = 1 / max(1, len(adjacency.get(current, [])))
            score = parent_score * EDGE_WEIGHTS.get(link.kind, 0.2) * degree_penalty * 0.7
            combined[neighbor] = combined.get(neighbor, 0.0) + score
            reasons.setdefault(neighbor, set()).add(f"graph:{link.kind}:{hop + 1}")
            evidence.setdefault(neighbor, set()).update(link.evidence_ids)
            frontier.append((neighbor, hop + 1, score))
    return [
        RankedFile(
            file_id,
            by_id[file_id].repository,
            by_id[file_id].path,
            combined[file_id],
            tuple(sorted(reasons.get(file_id, ()))),
            tuple(sorted(evidence.get(file_id, ()))),
        )
        for file_id in sorted(combined, key=lambda item: (-combined[item], item))
    ]
