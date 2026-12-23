from decimal import Decimal

import pytest

from app.modules.payments.payout_formula import compute_payable, lab_share_borne


@pytest.mark.parametrize(
    ("amount", "percent", "lab", "expected"),
    [
        ("500", "40", "100", "150.00"),
        ("500", "50", "100", "200.00"),
        ("40", "40", "45", "-6.50"),
        ("40", "40", "0", "16.00"),
        ("40", "40", "-45", "38.50"),
        ("40", "0", "45", "-22.50"),
        ("40", "100", "45", "17.50"),
        ("0", "0", "0.01", "-0.01"),
    ],
)
def test_compute_payable(amount, percent, lab, expected):
    value = compute_payable(Decimal(amount), Decimal(percent), Decimal(lab))
    assert value == Decimal(expected)
    assert value.as_tuple().exponent == -2


def test_round_on_each_row_and_never_treat_missing_rate_as_zero():
    row = compute_payable(Decimal("0.01"), Decimal("50"), Decimal("0"))
    assert row + row == Decimal("0.02")
    assert compute_payable(Decimal("0.02"), Decimal("50"), Decimal("0")) == Decimal("0.01")
    assert compute_payable(Decimal("500"), None, Decimal("100")) is None
    assert lab_share_borne(Decimal("0.01")) == Decimal("0.005")
