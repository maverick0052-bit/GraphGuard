from __future__ import annotations

from dataclasses import dataclass

from graphguard.ingestion.snapshot import source_lines


@dataclass(frozen=True)
class SourceSpan:
    start_line: int
    end_line: int
    source_text: str


def chunk_spans(content: bytes, *, max_lines: int = 80, overlap: int = 8) -> list[SourceSpan]:
    if max_lines < 1 or overlap < 0 or overlap >= max_lines:
        raise ValueError("Invalid chunk window")
    lines = source_lines(content)
    spans = []
    start = 1
    while start <= len(lines):
        end = min(len(lines), start + max_lines - 1)
        spans.append(SourceSpan(start, end, "\n".join(lines[start - 1 : end])))
        if end == len(lines):
            break
        start = end - overlap + 1
    return spans
