"""Invoice aggregation combining pricing and regional tax."""

from __future__ import annotations

from src.pricing import apply_bulk_discount, calculate_discounted_price
from src.tax import calculate_tax


def build_invoice_total(
    unit_price: float,
    quantity: int,
    discount_pct: float,
    region: str,
    is_vip: bool = False,
) -> dict[str, float | str]:
    """Build an invoice breakdown after bulk discount, promo/VIP discount, and tax."""
    bulk_subtotal = apply_bulk_discount(unit_price, quantity)
    discounted_subtotal = calculate_discounted_price(
        bulk_subtotal, discount_pct, is_vip=is_vip
    )
    tax_amount = calculate_tax(discounted_subtotal, region)
    grand_total = round(discounted_subtotal + tax_amount, 2)
    return {
        "region": region.strip().upper(),
        "subtotal": discounted_subtotal,
        "tax": tax_amount,
        "total": grand_total,
    }
