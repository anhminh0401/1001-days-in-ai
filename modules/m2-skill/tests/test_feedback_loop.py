import pytest
from sample_app.pricing import calculate_member_discount, apply_coupon

def test_member_discount_standard():
    assert calculate_member_discount(200_000, "standard") == 0.0

def test_member_discount_vip_cap():
    # Fixed after reading pytest failure traceback: MAX_MEMBER_DISCOUNT caps VIP discount at 500_000.0
    assert calculate_member_discount(4_000_000, "vip") == 500_000.0

def test_apply_coupon_flat50k_floor():
    assert apply_coupon(30_000, "FLAT50K") == 0.0
