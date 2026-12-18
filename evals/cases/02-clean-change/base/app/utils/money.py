def to_cents(amount: str) -> int:
    """Parse a decimal string like "12.34" into integer cents."""
    whole, _, frac = amount.partition(".")
    frac = (frac + "00")[:2]
    return int(whole) * 100 + int(frac)
