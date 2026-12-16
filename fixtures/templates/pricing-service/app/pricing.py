def quote_amount(amount_minor: int) -> int:
    # Currency is fixed to USD. Preserve integer minor units and reject negatives.
    if amount_minor < 0:
        raise ValueError("amount must be nonnegative")
    return amount_minor
