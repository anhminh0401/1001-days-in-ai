"""Pricing calculation utilities used as the target module for pytest-case-writer."""

from __future__ import annotations

from typing import Optional

TIER_RATES: dict[str, float] = {
    "standard": 0.0,
    "silver": 0.05,
    "gold": 0.10,
    "vip": 0.15,
}
MAX_MEMBER_DISCOUNT = 500_000.0
MIN_SAVE10_SUBTOTAL = 100_000.0
FLAT50K_AMOUNT = 50_000.0


def calculate_member_discount(subtotal: float, tier: str) -> float:
    """Return member discount amount in VND, capped at MAX_MEMBER_DISCOUNT."""
    if subtotal < 0:
        raise ValueError("subtotal must be non-negative")
    if not isinstance(tier, str) or not tier.strip():
        raise ValueError("tier must be a non-empty string")

    normalized_tier = tier.strip().lower()
    if normalized_tier not in TIER_RATES:
        raise ValueError(f"Unsupported tier: {tier}")

    raw_discount = subtotal * TIER_RATES[normalized_tier]
    return round(min(raw_discount, MAX_MEMBER_DISCOUNT), 2)


def apply_coupon(amount: float, coupon_code: Optional[str]) -> float:
    """Apply an optional coupon code to a non-negative amount and return the new amount."""
    if amount < 0:
        raise ValueError("amount must be non-negative")

    if coupon_code is None or not coupon_code.strip():
        return round(float(amount), 2)

    code = coupon_code.strip().upper()
    if code == "SAVE10":
        if amount < MIN_SAVE10_SUBTOTAL:
            return round(float(amount), 2)
        return round(amount * 0.90, 2)

    if code == "FLAT50K":
        return round(max(0.0, amount - FLAT50K_AMOUNT), 2)

    raise ValueError(f"Invalid coupon: {coupon_code}")


def compute_order_total(
    subtotal: float,
    tier: str = "standard",
    coupon_code: Optional[str] = None,
    tax_rate: float = 0.08,
) -> dict[str, float]:
    """Compute full order breakdown: member discount, coupon, tax, and final total."""
    if not (0.0 <= tax_rate <= 0.5):
        raise ValueError("tax_rate must be between 0.0 and 0.5")

    member_discount = calculate_member_discount(subtotal, tier)
    after_member = round(subtotal - member_discount, 2)
    after_coupon = apply_coupon(after_member, coupon_code)
    tax = round(after_coupon * tax_rate, 2)
    final_total = round(after_coupon + tax, 2)

    return {
        "subtotal": round(float(subtotal), 2),
        "member_discount": member_discount,
        "after_coupon": after_coupon,
        "tax": tax,
        "final_total": final_total,
    }
