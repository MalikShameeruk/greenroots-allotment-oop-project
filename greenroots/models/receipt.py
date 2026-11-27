"""The Receipt class: an unchangeable confirmation of a payment.

A receipt stores a *snapshot* of the names and balances at the moment of
payment. If a member later changes their name or the plot is renumbered,
receipts that were already issued still show what was true at the time.
"""

from greenroots.utils.money import format_money
from greenroots.utils.simple_date import SimpleDate


class Receipt:
    """Payment confirmation issued after a successful transaction."""

    def __init__(
        self,
        receipt_number: str,
        payment_id: str,
        charge_id: str,
        issue_date: SimpleDate | str,
        plot_holder_name: str,
        plot_holder_id: str,
        site_name: str,
        plot_number: str,
        charge_year: int,
        amount_pence: int,
        method_label: str,
        transaction_reference: str,
        authorisation_code: str,
        balance_after_pence: int,
        payment_arrangement: str,
    ):
        self._receipt_number = receipt_number
        self._payment_id = payment_id
        self._charge_id = charge_id
        self._issue_date = SimpleDate.coerce(issue_date)
        self._plot_holder_name = plot_holder_name
        self._plot_holder_id = plot_holder_id
        self._site_name = site_name
        self._plot_number = plot_number
        self._charge_year = charge_year
        self._amount_pence = amount_pence
        self._method_label = method_label
        self._transaction_reference = transaction_reference
        self._authorisation_code = authorisation_code
        self._balance_after_pence = balance_after_pence
        self._payment_arrangement = payment_arrangement

    @property
    def receipt_number(self) -> str:
        return self._receipt_number

    @property
    def payment_id(self) -> str:
        return self._payment_id

    @property
    def charge_id(self) -> str:
        return self._charge_id

    @property
    def plot_holder_id(self) -> str:
        return self._plot_holder_id

    @property
    def amount_pence(self) -> int:
        return self._amount_pence

    @property
    def balance_after_pence(self) -> int:
        return self._balance_after_pence

    @property
    def issue_date(self) -> SimpleDate:
        return self._issue_date

    @property
    def plot_holder_name(self) -> str:
        return self._plot_holder_name

    def redact_payer(self, replacement_name: str) -> None:
        """Remove the payer's name when their record is anonymised.

        The amount, date, reference and holder ID stay, so the financial
        record is still complete.
        """
        self._plot_holder_name = replacement_name

    def render(self) -> str:
        """Return a printable, plain-text receipt."""
        width = 52
        lines = [
            "=" * width,
            "GREENROOTS COMMUNITY ASSOCIATION".center(width),
            "Payment Receipt".center(width),
            "=" * width,
            f"Receipt No.:      {self._receipt_number}",
            f"Date:             {self._issue_date}",
            f"Received from:    {self._plot_holder_name} ({self._plot_holder_id})",
            f"Site / Plot:      {self._site_name} / {self._plot_number}",
            f"Charge:           {self._charge_id} (year {self._charge_year})",
            f"Arrangement:      {self._payment_arrangement}",
            "-" * width,
            f"Amount paid:      {format_money(self._amount_pence)}",
            f"Payment method:   {self._method_label}",
            f"Transaction ref:  {self._transaction_reference}",
            f"Authorisation:    {self._authorisation_code}",
            f"Balance remaining:{format_money(self._balance_after_pence):>12}",
            "=" * width,
            "Thank you for supporting your allotment community.".center(width),
            "=" * width,
        ]
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {
            "receipt_number": self._receipt_number,
            "payment_id": self._payment_id,
            "charge_id": self._charge_id,
            "issue_date": str(self._issue_date),
            "plot_holder_name": self._plot_holder_name,
            "plot_holder_id": self._plot_holder_id,
            "site_name": self._site_name,
            "plot_number": self._plot_number,
            "charge_year": self._charge_year,
            "amount_pence": self._amount_pence,
            "method_label": self._method_label,
            "transaction_reference": self._transaction_reference,
            "authorisation_code": self._authorisation_code,
            "balance_after_pence": self._balance_after_pence,
            "payment_arrangement": self._payment_arrangement,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Receipt":
        return cls(**data)

    def __str__(self) -> str:
        return f"{self._receipt_number} {self._issue_date} {format_money(self._amount_pence)} ({self._plot_holder_name})"
