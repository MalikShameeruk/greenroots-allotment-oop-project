"""Money helpers.

All monetary values are stored internally as whole numbers of pence.
Integer arithmetic avoids the rounding errors that occur when binary
floating-point numbers are used for currency (e.g. 0.1 + 0.2 != 0.3).
"""

import math

from greenroots.exceptions import ValidationError


def round_half_up(value: float) -> int:
    """Round to the nearest whole number, with .5 always rounding up.

    Python's built-in ``round`` uses banker's rounding (round-half-to-even),
    which is unusual for invoices, so the conventional rule is applied here.
    """
    return int(math.floor(value + 0.5))


def to_pence(pounds) -> int:
    """Convert a pounds amount (number or text such as '12.50' or '£12.50') to pence."""
    if isinstance(pounds, bool):
        raise ValidationError("Amount must be a number.")
    if isinstance(pounds, str):
        cleaned = pounds.strip().replace("£", "").replace(",", "")
        try:
            pounds = float(cleaned)
        except ValueError as error:
            raise ValidationError(f"'{cleaned}' is not a valid amount.") from error
    if not isinstance(pounds, (int, float)) or math.isnan(pounds) or math.isinf(pounds):
        raise ValidationError("Amount must be a finite number.")
    return round_half_up(pounds * 100)


def to_pounds(pence: int) -> float:
    """Convert pence to a pounds float (for display or export only)."""
    return pence / 100


def format_money(pence: int) -> str:
    """Format pence as a pounds string, e.g. 1250 -> '£12.50'."""
    sign = "-" if pence < 0 else ""
    pence = abs(pence)
    return f"{sign}£{pence // 100:,}.{pence % 100:02d}"
