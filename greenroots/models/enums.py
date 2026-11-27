"""Enumerations used across the domain model.

Enumerations restrict fields to a fixed set of valid values, which prevents
typing errors such as 'ocupied' and makes the valid options self-documenting.
"""

from enum import Enum

from greenroots.exceptions import ValidationError


class LabelledEnum(Enum):
    """Enum base class that provides a readable label and lookup helpers."""

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").title()

    @classmethod
    def from_value(cls, value: str) -> "LabelledEnum":
        """Look up a member by value or name, ignoring case."""
        text = str(value).strip().upper().replace(" ", "_")
        for member in cls:
            if member.name == text or member.value.upper() == text:
                return member
        options = ", ".join(member.value for member in cls)
        raise ValidationError(f"'{value}' is not valid. Choose one of: {options}.")


class PlotStatus(LabelledEnum):
    AVAILABLE = "AVAILABLE"
    OCCUPIED = "OCCUPIED"
    UNAVAILABLE = "UNAVAILABLE"  # e.g. being cleared or under repair


class MembershipType(LabelledEnum):
    STANDARD = "STANDARD"
    CONCESSIONARY = "CONCESSIONARY"


class ConcessionReason(LabelledEnum):
    SENIOR_CITIZEN = "SENIOR_CITIZEN"
    STUDENT = "STUDENT"
    LOW_INCOME = "LOW_INCOME"
    DISABILITY = "DISABILITY"
    WITHHELD = "WITHHELD"  # only set when a former member's record is anonymised

    @classmethod
    def selectable(cls) -> list["ConcessionReason"]:
        """Reasons a user may choose; WITHHELD is reserved for anonymised records."""
        return [reason for reason in cls if reason is not cls.WITHHELD]


class FacilityType(LabelledEnum):
    WATER_POINT = "WATER_POINT"
    TOOL_SHED = "TOOL_SHED"
    TOILET = "TOILET"
    COMPOST_AREA = "COMPOST_AREA"
    COMMUNAL_GREENHOUSE = "COMMUNAL_GREENHOUSE"
    CAR_PARK = "CAR_PARK"
    OTHER = "OTHER"


class PaymentMethod(LabelledEnum):
    CASH = "CASH"
    DEBIT_CARD = "DEBIT_CARD"
    CREDIT_CARD = "CREDIT_CARD"
    BANK_TRANSFER = "BANK_TRANSFER"
    CHEQUE = "CHEQUE"


class PaymentStatus(LabelledEnum):
    UNPAID = "UNPAID"
    PARTIALLY_PAID = "PARTIALLY_PAID"
    PAID = "PAID"


class AnnouncementCategory(LabelledEnum):
    MAINTENANCE = "MAINTENANCE"
    EVENT = "EVENT"
    FACILITY_CLOSURE = "FACILITY_CLOSURE"
    GENERAL = "GENERAL"


class ActivityCategory(LabelledEnum):
    """Areas recorded in the activity (audit) log."""

    SITE = "SITE"
    PLOT = "PLOT"
    MEMBER = "MEMBER"
    ALLOCATION = "ALLOCATION"
    BILLING = "BILLING"
    PAYMENT = "PAYMENT"
    ANNOUNCEMENT = "ANNOUNCEMENT"
    DATA = "DATA"
    PRIVACY = "PRIVACY"
