"""Unit tests for the utility classes and functions."""

import pytest

from greenroots.exceptions import ValidationError
from greenroots.utils.id_generator import IdGenerator
from greenroots.utils.money import format_money, round_half_up, to_pence
from greenroots.utils.simple_date import SimpleDate, days_in_month, is_leap_year
from greenroots.utils.validators import require_email, require_name, require_phone, require_positive_number


class TestSimpleDate:
    def test_parses_valid_iso_date(self):
        date = SimpleDate.from_string("2026-03-09")
        assert (date.year, date.month, date.day) == (2026, 3, 9)
        assert str(date) == "2026-03-09"

    @pytest.mark.parametrize("text", ["2026-02-30", "2026-13-01", "26-01-01", "2026/01/01", "abc", "", "2026-1"])
    def test_rejects_invalid_dates(self, text):
        with pytest.raises(ValidationError):
            SimpleDate.from_string(text)

    def test_leap_years(self):
        assert is_leap_year(2024) and is_leap_year(2000)
        assert not is_leap_year(2026) and not is_leap_year(1900)
        assert days_in_month(2024, 2) == 29
        assert days_in_month(2026, 2) == 28

    def test_add_months_clamps_to_month_end(self):
        assert str(SimpleDate(2026, 1, 31).add_months(1)) == "2026-02-28"
        assert str(SimpleDate(2024, 1, 31).add_months(1)) == "2024-02-29"
        assert str(SimpleDate(2026, 11, 15).add_months(3)) == "2027-02-15"

    def test_add_days_crosses_year_boundary(self):
        assert str(SimpleDate(2026, 12, 20).add_days(30)) == "2027-01-19"
        assert SimpleDate(2026, 1, 1).days_until(SimpleDate(2027, 1, 1)) == 365

    def test_ordinal_round_trip(self):
        for text in ("2000-02-29", "2026-12-31", "1999-01-01"):
            date = SimpleDate.from_string(text)
            assert SimpleDate.from_ordinal(date.to_ordinal()) == date

    def test_comparison_and_hashing(self):
        early, late = SimpleDate(2026, 1, 1), SimpleDate(2026, 6, 1)
        assert early < late and late > early and early <= early and early != late
        assert len({early, SimpleDate(2026, 1, 1)}) == 1


class TestMoney:
    def test_to_pence_accepts_text_and_numbers(self):
        assert to_pence("12.50") == 1250
        assert to_pence("£1,000.00") == 100000
        assert to_pence(0.1 + 0.2) == 30

    def test_round_half_up(self):
        assert round_half_up(2.5) == 3  # built-in round() would give 2
        assert round_half_up(666.666) == 667

    def test_format_money(self):
        assert format_money(123456) == "£1,234.56"
        assert format_money(-2000) == "-£20.00"

    def test_invalid_amount(self):
        with pytest.raises(ValidationError):
            to_pence("ten pounds")


class TestValidators:
    def test_email(self):
        assert require_email("  Ann@Example.COM ") == "ann@example.com"
        for bad in ("ann.example.com", "ann@@x.com", "ann@x", "a b@x.com", "ann@.com"):
            with pytest.raises(ValidationError):
                require_email(bad)

    def test_phone(self):
        assert require_phone("07700 900123") == "07700 900123"
        assert require_phone("+44 20 7946 0000")
        with pytest.raises(ValidationError):
            require_phone("12345")

    def test_name(self):
        assert require_name("Sam O'Neill-Smith", "Name") == "Sam O'Neill-Smith"
        with pytest.raises(ValidationError):
            require_name("R2D2", "Name")

    def test_positive_number(self):
        assert require_positive_number("12.5", "Size") == 12.5
        for bad in (0, -1, "x", True, float("nan")):
            with pytest.raises(ValidationError):
                require_positive_number(bad, "Size")
        with pytest.raises(ValidationError):
            require_positive_number(2000, "Size", maximum=1000)


class TestIdGenerator:
    def test_sequential_ids_per_prefix(self):
        ids = IdGenerator()
        assert ids.next_id("PLOT") == "PLOT-0001"
        assert ids.next_id("PLOT") == "PLOT-0002"
        assert ids.next_id("SITE", width=3) == "SITE-001"

    def test_register_existing_avoids_clashes(self):
        ids = IdGenerator()
        ids.register_existing("PH-0041")
        assert ids.next_id("PH") == "PH-0042"
