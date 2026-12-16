import pytest
from graphguard.context.select import (
    ContextError,
    ContextSettings,
    EvidenceGroup,
    render_fixed_context,
    select_context,
)


def test_atomic_essential_group_survives_compaction():
    group = EvidenceGroup(
        "http-link",
        ("caller", "mapping", "route"),
        "caller\n" * 100 + "mapping\nroute",
        "caller\nmapping\nroute",
        1.0,
        frozenset({"pricing"}),
        True,
    )
    settings = ContextSettings(input_ceiling=150, output_reserve=20, safety_margin=10)
    result = select_context(
        "Add currency support",
        [group],
        system="Cite evidence",
        schema={"type": "object"},
        mode="compact",
        settings=settings,
    )
    assert result.selected_groups == ("http-link",)
    assert result.aliases == {"R1": "http-link", "E1": "caller", "E2": "mapping", "E3": "route"}
    with pytest.raises(ContextError) as exc:
        select_context(
            "Add currency support",
            [group],
            system="Cite evidence",
            schema={"type": "object"},
            mode="reference",
            settings=settings,
        )
    assert exc.value.code == "INSUFFICIENT_CONTEXT"


def test_large_issue_is_rejected_without_truncation():
    with pytest.raises(ContextError) as exc:
        select_context(
            "constraint " * 500,
            [],
            system="Cite",
            schema={},
            mode="compact",
            settings=ContextSettings(input_ceiling=100),
        )
    assert exc.value.code == "ISSUE_TOO_LARGE"


def test_fixed_context_compares_identical_groups_and_rechecks_budget():
    groups = [
        EvidenceGroup("link", ("e1", "e2"), "long source\n" * 20, "short source", 1.0,
                      frozenset({"currency"}), True),
        EvidenceGroup("file", ("e3",), "file source\n" * 10, "file source", 0.5),
    ]
    inputs = [render_fixed_context("currency", groups, ("link", "file"), system="Cite",
                                   schema={}, mode=mode) for mode in ("reference", "compact")]
    assert inputs[0].selected_groups == inputs[1].selected_groups == ("link", "file")
    assert inputs[0].aliases == inputs[1].aliases
    assert inputs[1].estimated_input_tokens < inputs[0].estimated_input_tokens
    with pytest.raises(ContextError) as exc:
        render_fixed_context("currency", groups, ("link", "file"), system="Cite", schema={},
                             mode="reference", settings=ContextSettings(input_ceiling=70))
    assert exc.value.code == "INSUFFICIENT_CONTEXT"
