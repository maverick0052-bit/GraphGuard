def check_integer_minor_units(amount_minor: int) -> int:
    """A local rule without a known caller in this fixture."""
    if amount_minor < 0:
        raise ValueError("negative amount")
    return amount_minor
