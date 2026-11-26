"""Payments and payment arrangements.

Payment arrangements use polymorphism (a Strategy-style hierarchy)::

    PaymentPlan
    ├── OneOffPlan        - the whole balance in a single payment
    └── InstalmentPlan    - equal monthly instalments

A ``MaintenanceCharge`` delegates "how much may be paid now?" and "what is
the schedule?" to its plan object. New arrangements (e.g. quarterly
direct debit) can be added as new subclasses without changing the charge
or billing service code.
"""

from greenroots.exceptions import PaymentError, ValidationError
from greenroots.models.enums import PaymentMethod
from greenroots.utils.money import format_money
from greenroots.utils.simple_date import SimpleDate
from greenroots.utils.validators import require_int_in_range


class ScheduledInstalment:
    """One expected payment in a payment schedule."""

    def __init__(self, number: int, due_date: SimpleDate, amount_pence: int):
        self.number = number
        self.due_date = due_date
        self.amount_pence = amount_pence

    def __repr__(self) -> str:
        return f"ScheduledInstalment({self.number}, {self.due_date}, {self.amount_pence})"


class PaymentPlan:
    """Base payment arrangement. Subclasses implement the schedule."""

    def name(self) -> str:
        raise NotImplementedError

    def instalment_count(self) -> int:
        raise NotImplementedError

    def schedule(self, total_pence: int, first_due_date: SimpleDate) -> list[ScheduledInstalment]:
        raise NotImplementedError

    def minimum_payment(self, total_pence: int, paid_pence: int, first_due_date: SimpleDate) -> int:
        """Smallest amount accepted for the next payment."""
        raise NotImplementedError

    def next_instalment(
        self, total_pence: int, paid_pence: int, first_due_date: SimpleDate
    ) -> ScheduledInstalment | None:
        """The first scheduled instalment not yet fully covered by payments."""
        cumulative = 0
        for instalment in self.schedule(total_pence, first_due_date):
            cumulative += instalment.amount_pence
            if cumulative > paid_pence:
                remaining = cumulative - paid_pence
                return ScheduledInstalment(instalment.number, instalment.due_date, remaining)
        return None

    def validate_payment(self, amount_pence: int, total_pence: int, paid_pence: int, first_due_date: SimpleDate) -> None:
        """Raise PaymentError if ``amount_pence`` is not acceptable under this plan."""
        outstanding = total_pence - paid_pence
        if outstanding <= 0:
            raise PaymentError("This charge has already been paid in full.")
        if amount_pence <= 0:
            raise PaymentError("Payment amount must be greater than zero.")
        if amount_pence > outstanding:
            raise PaymentError(
                f"Payment of {format_money(amount_pence)} is more than the outstanding balance of "
                f"{format_money(outstanding)}."
            )
        minimum = self.minimum_payment(total_pence, paid_pence, first_due_date)
        if amount_pence < minimum:
            raise PaymentError(
                f"Under the {self.name()} arrangement the next payment must be at least {format_money(minimum)}."
            )

    def to_dict(self) -> dict:
        raise NotImplementedError

    @staticmethod
    def from_dict(data: dict) -> "PaymentPlan":
        if data.get("type") == "INSTALMENT":
            return InstalmentPlan(data["instalments"])
        return OneOffPlan()

    def __str__(self) -> str:
        return self.name()


class OneOffPlan(PaymentPlan):
    """Pay the full outstanding balance in one transaction."""

    def name(self) -> str:
        return "One-off payment"

    def instalment_count(self) -> int:
        return 1

    def schedule(self, total_pence: int, first_due_date: SimpleDate) -> list[ScheduledInstalment]:
        return [ScheduledInstalment(1, first_due_date, total_pence)]

    def minimum_payment(self, total_pence: int, paid_pence: int, first_due_date: SimpleDate) -> int:
        return total_pence - paid_pence

    def to_dict(self) -> dict:
        return {"type": "ONE_OFF"}


class InstalmentPlan(PaymentPlan):
    """Split the charge into equal monthly instalments (2 to 12).

    Any pence that cannot be split evenly are added to the first instalment,
    so the instalments always add up exactly to the charge total.
    """

    MIN_INSTALMENTS = 2
    MAX_INSTALMENTS = 12

    def __init__(self, instalments: int):
        self._instalments = require_int_in_range(
            instalments, "Number of instalments", self.MIN_INSTALMENTS, self.MAX_INSTALMENTS
        )

    def name(self) -> str:
        return f"{self._instalments} monthly instalments"

    def instalment_count(self) -> int:
        return self._instalments

    def schedule(self, total_pence: int, first_due_date: SimpleDate) -> list[ScheduledInstalment]:
        base_amount, remainder = divmod(total_pence, self._instalments)
        result = []
        for index in range(self._instalments):
            amount = base_amount + (remainder if index == 0 else 0)
            result.append(ScheduledInstalment(index + 1, first_due_date.add_months(index), amount))
        return result

    def minimum_payment(self, total_pence: int, paid_pence: int, first_due_date: SimpleDate) -> int:
        upcoming = self.next_instalment(total_pence, paid_pence, first_due_date)
        return upcoming.amount_pence if upcoming else 0

    def to_dict(self) -> dict:
        return {"type": "INSTALMENT", "instalments": self._instalments}


class Payment:
    """A completed (simulated) payment against a maintenance charge."""

    def __init__(
        self,
        payment_id: str,
        charge_id: str,
        amount_pence: int,
        payment_date: SimpleDate | str,
        method: PaymentMethod,
        transaction_reference: str,
        authorisation_code: str = "",
    ):
        if not payment_id or not charge_id:
            raise ValidationError("A payment needs an identifier and a charge reference.")
        if not isinstance(amount_pence, int) or isinstance(amount_pence, bool) or amount_pence <= 0:
            raise ValidationError("Payment amount must be a positive whole number of pence.")
        if not isinstance(method, PaymentMethod):
            raise ValidationError("Payment method must be a PaymentMethod value.")
        if not transaction_reference:
            raise ValidationError("A payment needs a transaction reference.")
        self._payment_id = payment_id
        self._charge_id = charge_id
        self._amount_pence = amount_pence
        self._payment_date = SimpleDate.coerce(payment_date)
        self._method = method
        self._transaction_reference = transaction_reference
        self._authorisation_code = authorisation_code

    # Payments are financial records, so every attribute is read-only.
    @property
    def payment_id(self) -> str:
        return self._payment_id

    @property
    def charge_id(self) -> str:
        return self._charge_id

    @property
    def amount_pence(self) -> int:
        return self._amount_pence

    @property
    def payment_date(self) -> SimpleDate:
        return self._payment_date

    @property
    def method(self) -> PaymentMethod:
        return self._method

    @property
    def transaction_reference(self) -> str:
        return self._transaction_reference

    @property
    def authorisation_code(self) -> str:
        return self._authorisation_code

    def to_dict(self) -> dict:
        return {
            "payment_id": self._payment_id,
            "charge_id": self._charge_id,
            "amount_pence": self._amount_pence,
            "payment_date": str(self._payment_date),
            "method": self._method.value,
            "transaction_reference": self._transaction_reference,
            "authorisation_code": self._authorisation_code,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Payment":
        return cls(
            data["payment_id"],
            data["charge_id"],
            int(data["amount_pence"]),
            data["payment_date"],
            PaymentMethod.from_value(data["method"]),
            data["transaction_reference"],
            data.get("authorisation_code", ""),
        )

    def __str__(self) -> str:
        return (
            f"{self._payment_id} {self._payment_date} {format_money(self._amount_pence)} "
            f"via {self._method.label} (ref {self._transaction_reference})"
        )
