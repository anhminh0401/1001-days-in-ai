"""Regional tax calculation."""

from __future__ import annotations

TAX_RATES: dict[str, float] = {
    "VN": 0.10,
    "SG": 0.09,
    "US": 0.08,
}


def calculate_tax(subtotal: float, region: str) -> float:
    """Compute regional tax rounded to 2 decimal places (case-insensitive region)."""
    if subtotal < 0:
        raise ValueError("subtotal must be non-negative")
    # BUG: Does not normalize region casing/whitespace before lookup.
    if region not in TAX_RATES:
        raise ValueError(f"Unsupported region: {region}")
    return round(subtotal * TAX_RATES[region], 2)
