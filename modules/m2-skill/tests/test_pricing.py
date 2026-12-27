"""Unit tests for sample_app.pricing."""

from __future__ import annotations

import pytest

from sample_app.pricing import (
    FLAT50K_AMOUNT,
    MAX_MEMBER_DISCOUNT,
    MIN_SAVE10_SUBTOTAL,
    apply_coupon,
    calculate_member_discount,
    compute_order_total,
)


# ---------------------------------------------------------------------------
# calculate_member_discount
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("subtotal", "tier", "expected"),
    [
        (200_000.0, "standard", 0.0),
        (200_000.0, "silver", 10_000.0),
        (200_000.0, "gold", 20_000.0),
        (200_000.0, "vip", 30_000.0),
    ],
)
def test_calculate_member_discount_happy_path(subtotal: float, tier: str, expected: float) -> None:
    assert calculate_member_discount(subtotal, tier) == expected


@pytest.mark.parametrize(
    ("subtotal", "tier", "expected"),
    [
        (0.0, "standard", 0.0),
        (0.0, "vip", 0.0),
        (4_999_999.0, "gold", 499_999.9),
        (5_000_000.0, "gold", MAX_MEMBER_DISCOUNT),
        (6_000_000.0, "gold", MAX_MEMBER_DISCOUNT),
        (10_000_000.0, "vip", MAX_MEMBER_DISCOUNT),
        (200_000.0, "  GoLd ", 20_000.0),
        (200_000.0, "\tVIP\n", 30_000.0),
        (123.45, "vip", 18.52),
    ],
)
def test_calculate_member_discount_boundaries_and_normalization(
    subtotal: float, tier: str, expected: float
) -> None:
    assert calculate_member_discount(subtotal, tier) == expected


@pytest.mark.parametrize("bad_subtotal", [-0.01, -1.0, -100_000.0])
def test_calculate_member_discount_negative_subtotal_raises(bad_subtotal: float) -> None:
    with pytest.raises(ValueError, match="subtotal must be non-negative"):
        calculate_member_discount(bad_subtotal, "gold")


@pytest.mark.parametrize("bad_tier", ["", "   ", "\t\n", None, 123])
def test_calculate_member_discount_empty_or_non_string_tier_raises(bad_tier: object) -> None:
    with pytest.raises(ValueError, match="tier must be a non-empty string"):
        calculate_member_discount(100_000.0, bad_tier)  # type: ignore[arg-type]


@pytest.mark.parametrize("unsupported_tier", ["bronze", "platinum", "diamond"])
def test_calculate_member_discount_unsupported_tier_raises(unsupported_tier: str) -> None:
    with pytest.raises(ValueError, match=f"Unsupported tier: {unsupported_tier}"):
        calculate_member_discount(100_000.0, unsupported_tier)


# ---------------------------------------------------------------------------
# apply_coupon
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("amount", "coupon_code", "expected"),
    [
        (200_000.0, "SAVE10", 180_000.0),
        (200_000.0, "FLAT50K", 150_000.0),
    ],
)
def test_apply_coupon_happy_path(amount: float, coupon_code: str, expected: float) -> None:
    assert apply_coupon(amount, coupon_code) == expected


@pytest.mark.parametrize(
    ("amount", "coupon_code", "expected"),
    [
        (123_456.789, None, 123_456.79),
        (123_456.789, "", 123_456.79),
        (123_456.789, "   ", 123_456.79),
        (MIN_SAVE10_SUBTOTAL - 0.01, "SAVE10", 99_999.99),
        (MIN_SAVE10_SUBTOTAL, "SAVE10", 90_000.0),
        (150_000.0, "  save10 ", 135_000.0),
        (100_000.33, "SAVE10", 90_000.3),
        (FLAT50K_AMOUNT, "FLAT50K", 0.0),
        (20_000.0, "FLAT50K", 0.0),
        (0.0, "FLAT50K", 0.0),
        (80_000.0, " flat50k\t", 30_000.0),
    ],
)
def test_apply_coupon_boundaries_and_normalization(
    amount: float, coupon_code: str | None, expected: float
) -> None:
    assert apply_coupon(amount, coupon_code) == expected


@pytest.mark.parametrize("bad_amount", [-0.01, -50_000.0])
def test_apply_coupon_negative_amount_raises(bad_amount: float) -> None:
    with pytest.raises(ValueError, match="amount must be non-negative"):
        apply_coupon(bad_amount, "SAVE10")


@pytest.mark.parametrize("bad_coupon", ["SAVE20", "FREE100", "INVALID"])
def test_apply_coupon_invalid_code_raises(bad_coupon: str) -> None:
    with pytest.raises(ValueError, match=f"Invalid coupon: {bad_coupon}"):
        apply_coupon(200_000.0, bad_coupon)


# ---------------------------------------------------------------------------
# compute_order_total
# ---------------------------------------------------------------------------


def test_compute_order_total_defaults_happy_path() -> None:
    result = compute_order_total(200_000.0)
    assert result == {
        "subtotal": 200_000.0,
        "member_discount": 0.0,
        "after_coupon": 200_000.0,
        "tax": 16_000.0,
        "final_total": 216_000.0,
    }


@pytest.mark.parametrize(
    ("subtotal", "tier", "coupon_code", "tax_rate", "expected"),
    [
        (
            1_000_000.0,
            "gold",
            "SAVE10",
            0.10,
            {
                "subtotal": 1_000_000.0,
                "member_discount": 100_000.0,
                "after_coupon": 810_000.0,
                "tax": 81_000.0,
                "final_total": 891_000.0,
            },
        ),
        (
            500_000.0,
            "vip",
            "FLAT50K",
            0.08,
            {
                "subtotal": 500_000.0,
                "member_discount": 75_000.0,
                "after_coupon": 375_000.0,
                "tax": 30_000.0,
                "final_total": 405_000.0,
            },
        ),
        (
            0.0,
            "vip",
            "FLAT50K",
            0.08,
            {
                "subtotal": 0.0,
                "member_discount": 0.0,
                "after_coupon": 0.0,
                "tax": 0.0,
                "final_total": 0.0,
            },
        ),
        (
            200_000.0,
            "silver",
            None,
            0.0,
            {
                "subtotal": 200_000.0,
                "member_discount": 10_000.0,
                "after_coupon": 190_000.0,
                "tax": 0.0,
                "final_total": 190_000.0,
            },
        ),
        (
            200_000.0,
            "standard",
            None,
            0.5,
            {
                "subtotal": 200_000.0,
                "member_discount": 0.0,
                "after_coupon": 200_000.0,
                "tax": 100_000.0,
                "final_total": 300_000.0,
            },
        ),
        # After member discount (11,000), remaining 99,000 drops below SAVE10 threshold (100,000)
        (
            110_000.0,
            "gold",
            "SAVE10",
            0.10,
            {
                "subtotal": 110_000.0,
                "member_discount": 11_000.0,
                "after_coupon": 99_000.0,
                "tax": 9_900.0,
                "final_total": 108_900.0,
            },
        ),
        # Large order hitting MAX_MEMBER_DISCOUNT cap
        (
            10_000_000.0,
            "vip",
            None,
            0.08,
            {
                "subtotal": 10_000_000.0,
                "member_discount": MAX_MEMBER_DISCOUNT,
                "after_coupon": 9_500_000.0,
                "tax": 760_000.0,
                "final_total": 10_260_000.0,
            },
        ),
        # FLAT50K floors order after_coupon to 0.0, resulting in 0 tax and 0 final total
        (
            40_000.0,
            "standard",
            "FLAT50K",
            0.10,
            {
                "subtotal": 40_000.0,
                "member_discount": 0.0,
                "after_coupon": 0.0,
                "tax": 0.0,
                "final_total": 0.0,
            },
        ),
    ],
)
def test_compute_order_total_combinations_and_boundaries(
    subtotal: float,
    tier: str,
    coupon_code: str | None,
    tax_rate: float,
    expected: dict[str, float],
) -> None:
    assert compute_order_total(subtotal, tier=tier, coupon_code=coupon_code, tax_rate=tax_rate) == expected


@pytest.mark.parametrize("bad_tax_rate", [-0.01, -0.5, 0.5001, 1.0])
def test_compute_order_total_invalid_tax_rate_raises(bad_tax_rate: float) -> None:
    with pytest.raises(ValueError, match="tax_rate must be between 0.0 and 0.5"):
        compute_order_total(100_000.0, tax_rate=bad_tax_rate)


def test_compute_order_total_propagates_subtotal_tier_and_coupon_errors() -> None:
    with pytest.raises(ValueError, match="subtotal must be non-negative"):
        compute_order_total(-1.0)

    with pytest.raises(ValueError, match="Unsupported tier: unknown"):
        compute_order_total(100_000.0, tier="unknown")

    with pytest.raises(ValueError, match="Invalid coupon: NOPE"):
        compute_order_total(100_000.0, coupon_code="NOPE")
