from __future__ import annotations

import json
import math
from dataclasses import dataclass


class ContextError(ValueError):
    def __init__(self, code: str, missing_groups: tuple[str, ...]):
        super().__init__(code)
        self.code = code
        self.missing_groups = missing_groups


@dataclass(frozen=True)
class EvidenceGroup:
    group_id: str
    evidence_ids: tuple[str, ...]
    reference_text: str
    compact_text: str
    relevance: float
    covers: frozenset[str] = frozenset()
    essential: bool = False


@dataclass(frozen=True)
class ContextSettings:
    model_window: int = 8192
    input_ceiling: int = 6000
    output_reserve: int = 1200
    safety_margin: int = 256
    remaining_issue_budget: int = 10000
    soft_evidence_target: int = 2000
    max_input_bytes: int = 24000


@dataclass(frozen=True)
class SelectedContext:
    rendered_input: str
    selected_groups: tuple[str, ...]
    omitted_groups: tuple[str, ...]
    aliases: dict[str, str]
    estimated_input_tokens: int
    estimated_evidence_tokens: int
    available_input_tokens: int
    counting_method: str = "conservative UTF-8 byte estimate (ceil(bytes/3))"


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text.encode("utf-8")) / 3)


def _render(
    system: str, schema: dict, issue: str, items: list[tuple[str, EvidenceGroup, str]]
) -> str:
    evidence_aliases: dict[str, str] = {}
    for _, group, _ in items:
        for evidence_id in group.evidence_ids:
            evidence_aliases.setdefault(evidence_id, f"E{len(evidence_aliases) + 1}")
    payload = {
        "system": system,
        "schema": schema,
        "issue": issue,
        "evidence": [
            {
                "alias": alias,
                "evidence_refs": [
                    evidence_aliases[evidence_id] for evidence_id in group.evidence_ids
                ],
                "source": text,
            }
            for alias, group, text in items
        ],
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def select_context(
    issue: str,
    groups: list[EvidenceGroup],
    *,
    system: str,
    schema: dict,
    mode: str,
    settings: ContextSettings = ContextSettings(),
) -> SelectedContext:
    if mode not in {"reference", "compact"}:
        raise ValueError("Unknown context mode")
    if len({group.group_id for group in groups}) != len(groups):
        raise ValueError("Duplicate evidence group IDs")
    available = min(
        settings.input_ceiling,
        settings.model_window - settings.output_reserve - settings.safety_margin,
        settings.remaining_issue_budget - settings.output_reserve - settings.safety_margin,
    )
    if available <= 0:
        raise ContextError(
            "INSUFFICIENT_CONTEXT", tuple(group.group_id for group in groups if group.essential)
        )
    fixed = _render(system, schema, issue, [])
    if estimate_tokens(fixed) > available or len(fixed.encode("utf-8")) > settings.max_input_bytes:
        raise ContextError("ISSUE_TOO_LARGE", ())
    selected: list[tuple[str, EvidenceGroup, str]] = []

    def candidate(group: EvidenceGroup) -> tuple[str, EvidenceGroup, str]:
        alias = f"R{len(selected) + 1}"
        source = group.compact_text if mode == "compact" else group.reference_text
        return alias, group, source

    def fits(item: tuple[str, EvidenceGroup, str]) -> bool:
        rendered = _render(system, schema, issue, [*selected, item])
        return (
            estimate_tokens(rendered) <= available
            and len(rendered.encode("utf-8")) <= settings.max_input_bytes
        )

    essential = sorted(
        (group for group in groups if group.essential), key=lambda group: group.group_id
    )
    missing = []
    for group in essential:
        item = candidate(group)
        if not fits(item):
            missing.append(group.group_id)
            continue
        selected.append(item)
    if missing:
        raise ContextError("INSUFFICIENT_CONTEXT", tuple(missing))

    covered = set().union(*(group.covers for _, group, _ in selected)) if selected else set()
    remaining = [group for group in groups if not group.essential]
    while remaining:
        choices = []
        current_tokens = estimate_tokens(_render(system, schema, issue, selected))
        for group in remaining:
            item = candidate(group)
            new_tokens = estimate_tokens(_render(system, schema, issue, [*selected, item]))
            marginal = max(1, new_tokens - current_tokens)
            coverage_gain = len(group.covers - covered)
            value = (group.relevance + coverage_gain) / marginal
            choices.append((-value, group.group_id, group, item))
        _, _, best, item = min(choices, key=lambda choice: (choice[0], choice[1]))
        remaining.remove(best)
        if not fits(item):
            continue
        selected.append(item)
        covered.update(best.covers)
        if (
            estimate_tokens(_render(system, schema, issue, selected)) - estimate_tokens(fixed)
            >= settings.soft_evidence_target
        ):
            break
    rendered = _render(system, schema, issue, selected)
    selected_ids = tuple(group.group_id for _, group, _ in selected)
    alias_map = {alias: group.group_id for alias, group, _ in selected}
    seen_evidence: set[str] = set()
    for _, group, _ in selected:
        for evidence_id in group.evidence_ids:
            if evidence_id not in seen_evidence:
                seen_evidence.add(evidence_id)
                alias_map[f"E{len(seen_evidence)}"] = evidence_id
    return SelectedContext(
        rendered,
        selected_ids,
        tuple(group.group_id for group in groups if group.group_id not in selected_ids),
        alias_map,
        estimate_tokens(rendered),
        estimate_tokens(rendered) - estimate_tokens(fixed),
        available,
    )


def render_fixed_context(
    issue: str,
    groups: list[EvidenceGroup],
    group_ids: tuple[str, ...],
    *,
    system: str,
    schema: dict,
    mode: str,
    settings: ContextSettings = ContextSettings(),
) -> SelectedContext:
    """Render exactly the same evidence groups for controlled packaging comparisons."""
    if mode not in {"reference", "compact"}:
        raise ValueError("Unknown context mode")
    by_id = {group.group_id: group for group in groups}
    if len(group_ids) != len(set(group_ids)) or any(group_id not in by_id for group_id in group_ids):
        raise ValueError("Fixed group IDs must be unique and present")
    available = min(settings.input_ceiling,
                    settings.model_window - settings.output_reserve - settings.safety_margin,
                    settings.remaining_issue_budget - settings.output_reserve - settings.safety_margin)
    selected = [
        (f"R{index}", by_id[group_id],
         by_id[group_id].compact_text if mode == "compact" else by_id[group_id].reference_text)
        for index, group_id in enumerate(group_ids, 1)
    ]
    rendered = _render(system, schema, issue, selected)
    if estimate_tokens(rendered) > available or len(rendered.encode()) > settings.max_input_bytes:
        raise ContextError("INSUFFICIENT_CONTEXT", group_ids)
    aliases = {alias: group.group_id for alias, group, _ in selected}
    evidence_seen: set[str] = set()
    for _, group, _ in selected:
        for evidence_id in group.evidence_ids:
            if evidence_id not in evidence_seen:
                evidence_seen.add(evidence_id)
                aliases[f"E{len(evidence_seen)}"] = evidence_id
    fixed_tokens = estimate_tokens(_render(system, schema, issue, []))
    return SelectedContext(rendered, group_ids, (), aliases, estimate_tokens(rendered),
                           estimate_tokens(rendered) - fixed_tokens, available)
