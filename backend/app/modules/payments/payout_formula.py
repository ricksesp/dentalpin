"""Settlement amounts for one earned-ledger row."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
LAB_SHARE = Decimal("0.5")
PERCENT_BASE = Decimal("100")


def compute_payable(amount: Decimal, percent: Decimal | None, lab_cost: Decimal) -> Decimal | None:
    """Apply the rate first, subtract the exact lab share and round once."""
    if percent is None:
        return None
    return (amount * percent / PERCENT_BASE - lab_cost * LAB_SHARE).quantize(
        CENT, rounding=ROUND_HALF_UP
    )


def lab_share_borne(lab_cost: Decimal) -> Decimal:
    """Keep the possible half-cent so the exported inputs explain the result."""
    share = lab_cost * LAB_SHARE
    cents = share.quantize(CENT, rounding=ROUND_HALF_UP)
    return cents if cents == share else share.normalize()
