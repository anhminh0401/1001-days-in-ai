"""Real pytest suite for the M4 sandbox repository."""

from __future__ import annotations

import pytest

from src.invoice import build_invoice_total
from src.pricing import apply_bulk_discount, calculate_discounted_price
from src.tax import calculate_tax


def test_standard_discount() -> None:
    assert calculate_discounted_price(100.0, 10.0, is_vip=False) == 90.0


def test_vip_extra_discount() -> None:
    # 10% base + 5% VIP = 15% off -> 85.0
    assert calculate_discounted_price(100.0, 10.0, is_vip=True) == 85.0


def test_vip_discount_cap_at_50_percent() -> None:
    # 48% + 5% = 53%, capped at 50% -> 100.0
    assert calculate_discounted_price(200.0, 48.0, is_vip=True) == 100.0


def test_bulk_discount_boundary_at_10() -> None:
    # Spec: quantity >= 10 qualifies for 10% discount -> 10 * 20 * 0.9 = 180.0
    assert apply_bulk_discount(20.0, 10) == 180.0


def test_tax_case_insensitive_region() -> None:
    assert calculate_tax(100.0, "vn") == 10.0
    assert calculate_tax(100.0, " sg ") == 9.0


def test_invoice_end_to_end() -> None:
    # 10 * 20 = 200 -> bulk 10% -> 180 -> VIP + 10% = 15% off -> 153.0 -> VN 10% tax = 15.3 -> 168.3
    result = build_invoice_total(
        unit_price=20.0, quantity=10, discount_pct=10.0, region="vn", is_vip=True
    )
    assert result == {
        "region": "VN",
        "subtotal": 153.0,
        "tax": 15.3,
        "total": 168.3,
    }


def test_negative_price_rejected() -> None:
    with pytest.raises(ValueError):
        calculate_discounted_price(-5.0, 10.0)
