"""Discount and bulk pricing calculations."""

from __future__ import annotations


def calculate_discounted_price(
    price: float, discount_pct: float, is_vip: bool = False
) -> float:
    """Apply percentage discount (plus extra 5% for VIP), capped at 50% total."""
    if price < 0:
        raise ValueError("price must be non-negative")
    if discount_pct < 0 or discount_pct > 100:
        raise ValueError("discount_pct must be between 0 and 100")

    # BUG: VIP customers should receive an EXTRA 5% discount (+5.0), not -5.0.
    effective_discount = discount_pct - 5.0 if is_vip else discount_pct
    effective_discount = max(0.0, min(effective_discount, 50.0))
    return round(price * (1.0 - effective_discount / 100.0), 2)


def apply_bulk_discount(unit_price: float, quantity: int) -> float:
    """Return total price with 10% bulk discount when quantity >= 10."""
    if unit_price < 0 or quantity < 0:
        raise ValueError("unit_price and quantity must be non-negative")
    subtotal = unit_price * quantity
    # BUG: Spec states quantity >= 10 qualifies for 10% bulk discount.
    if quantity > 10:
        subtotal *= 0.9
    return round(subtotal, 2)
