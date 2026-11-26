"""Reusable input validation functions.

Each function either returns a cleaned value or raises ``ValidationError``
with a message that can be shown directly to the user.
"""

from greenroots.exceptions import ValidationError


def require_text(value, field_name: str, max_length: int = 100) -> str:
    """Return trimmed text, rejecting empty or over-long values."""
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be text.")
    cleaned = value.strip()
    if not cleaned:
        raise ValidationError(f"{field_name} cannot be empty.")
    if len(cleaned) > max_length:
        raise ValidationError(f"{field_name} must be {max_length} characters or fewer.")
    return cleaned


def optional_text(value, field_name: str, max_length: int = 500) -> str:
    """Return trimmed text, allowing an empty value."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be text.")
    cleaned = value.strip()
    if len(cleaned) > max_length:
        raise ValidationError(f"{field_name} must be {max_length} characters or fewer.")
    return cleaned


def require_name(value, field_name: str) -> str:
    """Validate a person's name: letters, spaces, hyphens and apostrophes only."""
    cleaned = require_text(value, field_name, max_length=50)
    allowed_symbols = {" ", "-", "'", "."}
    if not all(char.isalpha() or char in allowed_symbols for char in cleaned):
        raise ValidationError(
            f"{field_name} may only contain letters, spaces, hyphens, apostrophes and full stops."
        )
    return cleaned


def require_email(value) -> str:
    """Validate a simple email address (one '@', a dot in the domain, no spaces)."""
    cleaned = require_text(value, "Email", max_length=254).lower()
    if " " in cleaned or cleaned.count("@") != 1:
        raise ValidationError("Email must contain exactly one '@' and no spaces.")
    local_part, domain = cleaned.split("@")
    if not local_part or "." not in domain or domain.startswith(".") or domain.endswith("."):
        raise ValidationError(f"'{cleaned}' is not a valid email address.")
    if ".." in domain:
        raise ValidationError(f"'{cleaned}' is not a valid email address.")
    return cleaned


def require_phone(value) -> str:
    """Validate a UK-style phone number: digits with optional spaces and leading '+'."""
    cleaned = require_text(value, "Phone", max_length=20)
    digits = cleaned.replace(" ", "")
    if digits.startswith("+"):
        digits = digits[1:]
    if not digits.isdigit() or not 10 <= len(digits) <= 13:
        raise ValidationError("Phone must contain 10 to 13 digits (spaces and a leading '+' allowed).")
    return cleaned


def require_positive_number(value, field_name: str, maximum: float | None = None) -> float:
    """Return value as a float that is greater than zero (and optionally capped)."""
    if isinstance(value, bool):
        raise ValidationError(f"{field_name} must be a number.")
    try:
        number = float(value)
    except (TypeError, ValueError) as error:
        raise ValidationError(f"{field_name} must be a number.") from error
    if number != number or number in (float("inf"), float("-inf")):
        raise ValidationError(f"{field_name} must be a finite number.")
    if number <= 0:
        raise ValidationError(f"{field_name} must be greater than zero.")
    if maximum is not None and number > maximum:
        raise ValidationError(f"{field_name} must not exceed {maximum:g}.")
    return number


def require_int_in_range(value, field_name: str, minimum: int, maximum: int) -> int:
    """Return value as an int within the inclusive range [minimum, maximum]."""
    if isinstance(value, bool):
        raise ValidationError(f"{field_name} must be a whole number.")
    try:
        number = int(value)
    except (TypeError, ValueError) as error:
        raise ValidationError(f"{field_name} must be a whole number.") from error
    if isinstance(value, float) and value != number:
        raise ValidationError(f"{field_name} must be a whole number.")
    if not minimum <= number <= maximum:
        raise ValidationError(f"{field_name} must be between {minimum} and {maximum}.")
    return number
