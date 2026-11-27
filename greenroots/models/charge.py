"""Maintenance charges and their itemised breakdown.

A ``MaintenanceCharge`` is raised once per allocation per charge year. It
holds an itemised breakdown (``ChargeLine`` objects), a payment arrangement
(``PaymentPlan``) and the payments received. Amounts paid, the outstanding
balance and the payment status are always *calculated* from the payments
list. They are never stored separately, so they cannot drift out of step.
"""

from greenroots.exceptions import BillingError, PaymentError, ValidationError
from greenroots.models.enums import PaymentStatus
from greenroots.models.payment import OneOffPlan, Payment, PaymentPlan, ScheduledInstalment
from greenroots.utils.money import format_money
from greenroots.utils.simple_date import SimpleDate
from greenroots.utils.validators import require_int_in_range, require_text


class ChargeLine:
    """One line of a charge breakdown. Discounts are negative amounts."""

    def __init__(self, description: str, amount_pence: int, explanation: str = ""):
        self._description = require_text(description, "Charge line description", max_length=80)
        if not isinstance(amount_pence, int) or isinstance(amount_pence, bool):
            raise ValidationError("Charge line amount must be a whole number of pence.")
        self._amount_pence = amount_pence
        self._explanation = explanation

    @property
    def description(self) -> str:
        return self._description

    @property
    def amount_pence(self) -> int:
        return self._amount_pence

    @property
    def explanation(self) -> str:
        return self._explanation

    def to_dict(self) -> dict:
        return {"description": self._description, "amount_pence": self._amount_pence, "explanation": self._explanation}

    @classmethod
    def from_dict(cls, data: dict) -> "ChargeLine":
        return cls(data["description"], int(data["amount_pence"]), data.get("explanation", ""))

    def __str__(self) -> str:
        return f"{self._description}: {format_money(self._amount_pence)}"


class MaintenanceCharge:
    """An annual maintenance charge for one allocation."""

    def __init__(
        self,
        charge_id: str,
        allocation_id: str,
        plot_holder_id: str,
        plot_id: str,
        site_id: str,
        charge_year: int,
        issue_date: SimpleDate | str,
        due_date: SimpleDate | str,
        lines: list[ChargeLine],
        payment_plan: PaymentPlan | None = None,
    ):
        if not all((charge_id, allocation_id, plot_holder_id, plot_id, site_id)):
            raise ValidationError("A charge must reference an allocation, plot holder, plot and site.")
        if not lines:
            raise ValidationError("A charge must have at least one line in its breakdown.")
        self._charge_id = charge_id
        self._allocation_id = allocation_id
        self._plot_holder_id = plot_holder_id
        self._plot_id = plot_id
        self._site_id = site_id
        self._charge_year = require_int_in_range(charge_year, "Charge year", 2000, 2100)
        self._issue_date = SimpleDate.coerce(issue_date)
        self._due_date = SimpleDate.coerce(due_date)
        if self._due_date < self._issue_date:
            raise ValidationError("The due date cannot be before the issue date.")
        self._lines: list[ChargeLine] = list(lines)
        if self.total_pence <= 0:
            raise ValidationError("A charge total must be greater than zero.")
        self._payment_plan: PaymentPlan = payment_plan or OneOffPlan()
        self._payments: list[Payment] = []

    # ----- Read-only identity ----- #
    @property
    def charge_id(self) -> str:
        return self._charge_id

    @property
    def allocation_id(self) -> str:
        return self._allocation_id

    @property
    def plot_holder_id(self) -> str:
        return self._plot_holder_id

    @property
    def plot_id(self) -> str:
        return self._plot_id

    @property
    def site_id(self) -> str:
        return self._site_id

    @property
    def charge_year(self) -> int:
        return self._charge_year

    @property
    def issue_date(self) -> SimpleDate:
        return self._issue_date

    @property
    def due_date(self) -> SimpleDate:
        return self._due_date

    @property
    def lines(self) -> list[ChargeLine]:
        return list(self._lines)

    @property
    def payments(self) -> list[Payment]:
        return list(self._payments)

    # ----- Calculated values ----- #
    @property
    def total_pence(self) -> int:
        return sum(line.amount_pence for line in self._lines)

    @property
    def paid_pence(self) -> int:
        return sum(payment.amount_pence for payment in self._payments)

    @property
    def outstanding_pence(self) -> int:
        return self.total_pence - self.paid_pence

    @property
    def status(self) -> PaymentStatus:
        if self.paid_pence == 0:
            return PaymentStatus.UNPAID
        if self.outstanding_pence > 0:
            return PaymentStatus.PARTIALLY_PAID
        return PaymentStatus.PAID

    # ----- Payment arrangement ----- #
    @property
    def payment_plan(self) -> PaymentPlan:
        return self._payment_plan

    def change_payment_plan(self, plan: PaymentPlan) -> None:
        """Change the arrangement. Only allowed before any payment is made."""
        if not isinstance(plan, PaymentPlan):
            raise ValidationError("A valid payment arrangement is required.")
        if self._payments:
            raise BillingError("The payment arrangement cannot be changed after payments have been made.")
        self._payment_plan = plan

    def schedule(self) -> list[ScheduledInstalment]:
        return self._payment_plan.schedule(self.total_pence, self._due_date)

    def next_instalment(self) -> ScheduledInstalment | None:
        return self._payment_plan.next_instalment(self.total_pence, self.paid_pence, self._due_date)

    def minimum_next_payment(self) -> int:
        if self.outstanding_pence <= 0:
            return 0
        return self._payment_plan.minimum_payment(self.total_pence, self.paid_pence, self._due_date)

    def is_overdue(self, on_date: SimpleDate) -> bool:
        upcoming = self.next_instalment()
        return upcoming is not None and upcoming.due_date < on_date

    def arrears_pence(self, on_date: SimpleDate) -> int:
        """Amount that should have been paid before ``on_date`` but has not been."""
        due_so_far = sum(i.amount_pence for i in self.schedule() if i.due_date < on_date)
        return max(0, due_so_far - self.paid_pence)

    def days_overdue(self, on_date: SimpleDate) -> int:
        """Days since the earliest unpaid instalment fell due (0 when not overdue)."""
        upcoming = self.next_instalment()
        if upcoming is None or not upcoming.due_date < on_date:
            return 0
        return upcoming.due_date.days_until(on_date)

    # ----- Payments ----- #
    def validate_payment(self, amount_pence: int, payment_date: SimpleDate) -> None:
        if payment_date < self._issue_date:
            raise PaymentError("A payment cannot be dated before the charge was issued.")
        self._payment_plan.validate_payment(amount_pence, self.total_pence, self.paid_pence, self._due_date)

    def add_payment(self, payment: Payment) -> None:
        if payment.charge_id != self._charge_id:
            raise PaymentError("This payment belongs to a different charge.")
        if any(existing.payment_id == payment.payment_id for existing in self._payments):
            raise PaymentError(f"Payment {payment.payment_id} has already been recorded.")
        self.validate_payment(payment.amount_pence, payment.payment_date)
        self._payments.append(payment)

    def restore_payment(self, payment: Payment) -> None:
        """Re-attach a previously validated payment when importing data."""
        if payment.charge_id != self._charge_id:
            raise PaymentError("This payment belongs to a different charge.")
        if payment.amount_pence > self.outstanding_pence:
            raise PaymentError(f"Imported payment {payment.payment_id} exceeds the outstanding balance.")
        self._payments.append(payment)

    # ----- Presentation and serialisation ----- #
    def breakdown_text(self) -> str:
        width = max([len(line.description) for line in self._lines] + [20]) + 2
        rows = [f"  {line.description:<{width}}{format_money(line.amount_pence):>10}" for line in self._lines]
        rows.append(f"  {'-' * (width + 10)}")
        rows.append(f"  {'TOTAL':<{width}}{format_money(self.total_pence):>10}")
        rows.append(f"  {'Paid to date':<{width}}{format_money(self.paid_pence):>10}")
        rows.append(f"  {'Outstanding':<{width}}{format_money(self.outstanding_pence):>10}")
        return "\n".join(rows)

    def to_dict(self) -> dict:
        return {
            "charge_id": self._charge_id,
            "allocation_id": self._allocation_id,
            "plot_holder_id": self._plot_holder_id,
            "plot_id": self._plot_id,
            "site_id": self._site_id,
            "charge_year": self._charge_year,
            "issue_date": str(self._issue_date),
            "due_date": str(self._due_date),
            "lines": [line.to_dict() for line in self._lines],
            "payment_plan": self._payment_plan.to_dict(),
            "payments": [payment.to_dict() for payment in self._payments],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MaintenanceCharge":
        charge = cls(
            data["charge_id"],
            data["allocation_id"],
            data["plot_holder_id"],
            data["plot_id"],
            data["site_id"],
            int(data["charge_year"]),
            data["issue_date"],
            data["due_date"],
            [ChargeLine.from_dict(line) for line in data["lines"]],
            PaymentPlan.from_dict(data.get("payment_plan", {})),
        )
        for payment_data in data.get("payments", []):
            charge.restore_payment(Payment.from_dict(payment_data))
        return charge

    def __str__(self) -> str:
        return (
            f"{self._charge_id} ({self._charge_year}) total {format_money(self.total_pence)}, "
            f"outstanding {format_money(self.outstanding_pence)} [{self.status.label}]"
        )
