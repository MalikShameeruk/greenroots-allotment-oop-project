"""Maintenance charges, payments and receipts (requirements e and f)."""

from greenroots.exceptions import BillingError, DuplicateError, OperationNotAllowedError, PaymentError
from greenroots.models.charge import ChargeLine, MaintenanceCharge
from greenroots.models.enums import PaymentMethod, PaymentStatus
from greenroots.models.payment import Payment, PaymentPlan
from greenroots.models.receipt import Receipt
from greenroots.services.charge_calculator import ChargeCalculator, ChargePolicy
from greenroots.services.data_store import DataStore, SessionClock
from greenroots.services.payment_gateway import SimulatedPaymentGateway
from greenroots.utils.simple_date import SimpleDate


class BillingService:
    """Raises maintenance charges, takes (simulated) payments and issues receipts."""

    def __init__(
        self,
        store: DataStore,
        clock: SessionClock,
        policy: ChargePolicy | None = None,
        gateway: SimulatedPaymentGateway | None = None,
    ):
        self._store = store
        self._clock = clock
        self._calculator = ChargeCalculator(policy or ChargePolicy())
        self._gateway = gateway or SimulatedPaymentGateway()

    @property
    def policy(self) -> ChargePolicy:
        return self._calculator.policy

    @property
    def calculator(self) -> ChargeCalculator:
        return self._calculator

    def replace_policy(self, policy: ChargePolicy) -> None:
        """Use new charging rates. Existing charges keep the amounts they were issued with."""
        self._calculator = ChargeCalculator(policy)

    # ================================================================== #
    # Charges
    # ================================================================== #
    def preview_charge(self, allocation_id: str, charge_year: int) -> list[ChargeLine]:
        """Calculate a breakdown without saving anything."""
        allocation = self._store.get_allocation(allocation_id)
        site = self._store.get_site(allocation.site_id)
        return self._calculator.calculate(allocation, site, charge_year)

    def generate_charge(
        self,
        allocation_id: str,
        charge_year: int,
        payment_plan: PaymentPlan | None = None,
        issue_date: SimpleDate | str | None = None,
    ) -> MaintenanceCharge:
        allocation = self._store.get_allocation(allocation_id)
        key = (allocation.allocation_id, int(charge_year))
        if key in self._store.charged_periods:
            raise DuplicateError(f"Allocation {allocation.allocation_id} has already been charged for {charge_year}.")
        site = self._store.get_site(allocation.site_id)
        lines = self._calculator.calculate(allocation, site, int(charge_year))
        issued = SimpleDate.coerce(issue_date) if issue_date else self._clock.today
        charge = MaintenanceCharge(
            self._store.ids.next_id("CHG", width=4),
            allocation.allocation_id,
            allocation.plot_holder.person_id,
            allocation.plot.plot_id,
            site.site_id,
            int(charge_year),
            issued,
            issued.add_days(self.policy.payment_terms_days),
            lines,
            payment_plan,
        )
        self._store.charges[charge.charge_id] = charge
        self._store.charged_periods.add(key)
        return charge

    def generate_annual_charges(self, charge_year: int) -> tuple[list[MaintenanceCharge], list[str]]:
        """Charge every active allocation not yet charged for the year.

        Returns the new charges and a list of messages for skipped allocations.
        """
        created, skipped = [], []
        for allocation in sorted(self._store.allocations.values(), key=lambda a: a.allocation_id):
            if not allocation.is_active:
                continue
            try:
                created.append(self.generate_charge(allocation.allocation_id, charge_year))
            except (DuplicateError, BillingError) as error:
                skipped.append(f"{allocation.allocation_id}: {error}")
        return created, skipped

    def change_payment_plan(self, charge_id: str, plan: PaymentPlan) -> MaintenanceCharge:
        charge = self._store.get_charge(charge_id)
        charge.change_payment_plan(plan)
        return charge

    def cancel_charge(self, charge_id: str) -> MaintenanceCharge:
        """Remove a charge raised in error. Not allowed once payments exist."""
        charge = self._store.get_charge(charge_id)
        if charge.payments:
            raise OperationNotAllowedError("A charge with payments cannot be cancelled.")
        self._store.charged_periods.discard((charge.allocation_id, charge.charge_year))
        return self._store.charges.pop(charge.charge_id)

    def get_charge(self, charge_id: str) -> MaintenanceCharge:
        return self._store.get_charge(charge_id)

    def list_charges(
        self,
        holder_id: str | None = None,
        site_id: str | None = None,
        status: PaymentStatus | None = None,
        charge_year: int | None = None,
    ) -> list[MaintenanceCharge]:
        charges = list(self._store.charges.values())
        if holder_id:
            charges = [c for c in charges if c.plot_holder_id == holder_id.strip().upper()]
        if site_id:
            charges = [c for c in charges if c.site_id == site_id.strip().upper()]
        if status is not None:
            charges = [c for c in charges if c.status is status]
        if charge_year is not None:
            charges = [c for c in charges if c.charge_year == charge_year]
        return sorted(charges, key=lambda c: c.charge_id)

    def outstanding_charges(self) -> list[MaintenanceCharge]:
        return [c for c in self.list_charges() if c.outstanding_pence > 0]

    def holder_balance(self, holder_id: str) -> int:
        return sum(c.outstanding_pence for c in self.list_charges(holder_id=holder_id))

    # ================================================================== #
    # Payments and receipts
    # ================================================================== #
    def record_payment(
        self,
        charge_id: str,
        amount_pence: int,
        method: PaymentMethod,
        payment_date: SimpleDate | str | None = None,
    ) -> tuple[Payment, Receipt]:
        """Validate, process (simulated) and record a payment, then issue a receipt.

        Validation happens *before* the gateway is called, so an invalid amount
        never reaches the simulated bank. Balances are only updated after the
        gateway approves the transaction.
        """
        charge = self._store.get_charge(charge_id)
        paid_on = SimpleDate.coerce(payment_date) if payment_date else self._clock.today
        if not isinstance(method, PaymentMethod):
            raise PaymentError("Choose a valid payment method.")
        charge.validate_payment(amount_pence, paid_on)

        result = self._gateway.process(amount_pence, method)
        if not result.approved:
            raise PaymentError(result.message)

        payment_id = self._store.ids.next_id("PAY", width=5)
        reference = f"TXN-{paid_on.year}{paid_on.month:02d}{paid_on.day:02d}-{payment_id[-5:]}"
        payment = Payment(payment_id, charge.charge_id, amount_pence, paid_on, method, reference, result.authorisation_code)
        charge.add_payment(payment)
        receipt = self._issue_receipt(charge, payment)
        return payment, receipt

    def _issue_receipt(self, charge: MaintenanceCharge, payment: Payment) -> Receipt:
        plot_number = charge.plot_id
        if charge.plot_id in self._store.plot_site_index:
            plot_number = self._store.get_plot(charge.plot_id).plot_number
        receipt = Receipt(
            receipt_number=self._store.ids.next_id("RCPT", width=5),
            payment_id=payment.payment_id,
            charge_id=charge.charge_id,
            issue_date=payment.payment_date,
            plot_holder_name=self._store.holder_name(charge.plot_holder_id),
            plot_holder_id=charge.plot_holder_id,
            site_name=self._store.site_name(charge.site_id),
            plot_number=plot_number,
            charge_year=charge.charge_year,
            amount_pence=payment.amount_pence,
            method_label=payment.method.label,
            transaction_reference=payment.transaction_reference,
            authorisation_code=payment.authorisation_code,
            balance_after_pence=charge.outstanding_pence,
            payment_arrangement=charge.payment_plan.name(),
        )
        self._store.receipts[receipt.receipt_number] = receipt
        return receipt

    def get_receipt(self, receipt_number: str) -> Receipt:
        return self._store.get_receipt(receipt_number)

    def receipt_for_payment(self, payment_id: str) -> Receipt:
        for receipt in self._store.receipts.values():
            if receipt.payment_id == payment_id.strip().upper():
                return receipt
        raise PaymentError(f"No receipt exists for payment {payment_id}.")

    def list_receipts(self, holder_id: str | None = None) -> list[Receipt]:
        receipts = sorted(self._store.receipts.values(), key=lambda r: r.receipt_number)
        if holder_id:
            receipts = [r for r in receipts if r.plot_holder_id == holder_id.strip().upper()]
        return receipts

    def payment_history(self, holder_id: str | None = None, site_id: str | None = None) -> list[Payment]:
        payments = [
            payment
            for charge in self.list_charges(holder_id=holder_id, site_id=site_id)
            for payment in charge.payments
        ]
        return sorted(payments, key=lambda p: (p.payment_date, p.payment_id))
