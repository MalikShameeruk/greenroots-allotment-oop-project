"""A lightweight, immutable calendar date value object.

The assessment brief restricts the modules that may be imported, and the
standard ``datetime`` module is not on the permitted list. ``SimpleDate``
therefore provides the small amount of date behaviour the application
needs: parsing/validating ISO ``YYYY-MM-DD`` strings, comparison,
adding days or months, and calculating the gap between two dates.
"""

from greenroots.exceptions import ValidationError

_DAYS_BEFORE_MONTH = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
MIN_YEAR = 1900
MAX_YEAR = 2200


def is_leap_year(year: int) -> bool:
    """Return True if ``year`` is a Gregorian leap year."""
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def days_in_month(year: int, month: int) -> int:
    """Return the number of days in the given month of the given year."""
    if month == 2:
        return 29 if is_leap_year(year) else 28
    if month in (4, 6, 9, 11):
        return 30
    return 31


class SimpleDate:
    """Immutable date (year, month, day) with validation and arithmetic."""

    __slots__ = ("_year", "_month", "_day")

    def __init__(self, year: int, month: int, day: int):
        if not all(isinstance(part, int) for part in (year, month, day)):
            raise ValidationError("Date parts must be whole numbers.")
        if not MIN_YEAR <= year <= MAX_YEAR:
            raise ValidationError(f"Year must be between {MIN_YEAR} and {MAX_YEAR}.")
        if not 1 <= month <= 12:
            raise ValidationError("Month must be between 1 and 12.")
        if not 1 <= day <= days_in_month(year, month):
            raise ValidationError(
                f"Day must be between 1 and {days_in_month(year, month)} for {year}-{month:02d}."
            )
        self._year = year
        self._month = month
        self._day = day

    # ------------------------------------------------------------------ #
    # Construction helpers
    # ------------------------------------------------------------------ #
    @classmethod
    def from_string(cls, text: str) -> "SimpleDate":
        """Parse a ``YYYY-MM-DD`` string into a SimpleDate."""
        if not isinstance(text, str):
            raise ValidationError("Date must be text in the format YYYY-MM-DD.")
        parts = text.strip().split("-")
        if len(parts) != 3 or not all(part.isdigit() for part in parts):
            raise ValidationError(f"'{text}' is not a valid date. Use the format YYYY-MM-DD.")
        if len(parts[0]) != 4 or len(parts[1]) not in (1, 2) or len(parts[2]) not in (1, 2):
            raise ValidationError(f"'{text}' is not a valid date. Use the format YYYY-MM-DD.")
        return cls(int(parts[0]), int(parts[1]), int(parts[2]))

    @classmethod
    def coerce(cls, value: "SimpleDate | str") -> "SimpleDate":
        """Accept either a SimpleDate or an ISO string and return a SimpleDate."""
        if isinstance(value, SimpleDate):
            return value
        return cls.from_string(value)

    @classmethod
    def from_ordinal(cls, ordinal: int) -> "SimpleDate":
        """Create a date from a day count where 0001-01-01 is day 1."""
        year = max(1, ordinal // 366)
        while _ordinal_of(year + 1, 1, 1) <= ordinal:
            year += 1
        month = 1
        while month < 12 and _ordinal_of(year, month + 1, 1) <= ordinal:
            month += 1
        day = ordinal - _ordinal_of(year, month, 1) + 1
        return cls(year, month, day)

    # ------------------------------------------------------------------ #
    # Read-only properties
    # ------------------------------------------------------------------ #
    @property
    def year(self) -> int:
        return self._year

    @property
    def month(self) -> int:
        return self._month

    @property
    def day(self) -> int:
        return self._day

    # ------------------------------------------------------------------ #
    # Arithmetic
    # ------------------------------------------------------------------ #
    def to_ordinal(self) -> int:
        return _ordinal_of(self._year, self._month, self._day)

    def add_days(self, days: int) -> "SimpleDate":
        return SimpleDate.from_ordinal(self.to_ordinal() + days)

    def add_months(self, months: int) -> "SimpleDate":
        """Add calendar months, clamping the day to the end of short months."""
        index = self._year * 12 + (self._month - 1) + months
        year, month_index = divmod(index, 12)
        month = month_index + 1
        day = min(self._day, days_in_month(year, month))
        return SimpleDate(year, month, day)

    def days_until(self, other: "SimpleDate") -> int:
        """Number of days from this date until ``other`` (negative if earlier)."""
        return other.to_ordinal() - self.to_ordinal()

    # ------------------------------------------------------------------ #
    # Comparison and representation
    # ------------------------------------------------------------------ #
    def _key(self) -> tuple:
        return (self._year, self._month, self._day)

    def __eq__(self, other) -> bool:
        if not isinstance(other, SimpleDate):
            return NotImplemented
        return self._key() == other._key()

    def __ne__(self, other) -> bool:
        result = self.__eq__(other)
        return result if result is NotImplemented else not result

    def __lt__(self, other: "SimpleDate") -> bool:
        if not isinstance(other, SimpleDate):
            return NotImplemented
        return self._key() < other._key()

    def __le__(self, other: "SimpleDate") -> bool:
        if not isinstance(other, SimpleDate):
            return NotImplemented
        return self._key() <= other._key()

    def __gt__(self, other: "SimpleDate") -> bool:
        if not isinstance(other, SimpleDate):
            return NotImplemented
        return self._key() > other._key()

    def __ge__(self, other: "SimpleDate") -> bool:
        if not isinstance(other, SimpleDate):
            return NotImplemented
        return self._key() >= other._key()

    def __hash__(self) -> int:
        return hash(self._key())

    def __str__(self) -> str:
        return f"{self._year:04d}-{self._month:02d}-{self._day:02d}"

    def __repr__(self) -> str:
        return f"SimpleDate('{self}')"


def _ordinal_of(year: int, month: int, day: int) -> int:
    """Proleptic Gregorian day number, where 0001-01-01 is day 1."""
    previous_years = year - 1
    days = previous_years * 365 + previous_years // 4 - previous_years // 100 + previous_years // 400
    days += _DAYS_BEFORE_MONTH[month - 1]
    if month > 2 and is_leap_year(year):
        days += 1
    return days + day
