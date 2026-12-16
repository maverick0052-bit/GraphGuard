def apply_by_name(module: object, name: str, amount_minor: int) -> int:
    """Reflective dispatch is intentionally outside the supported call subset."""
    selected = getattr(module, name)
    return selected(amount_minor)
