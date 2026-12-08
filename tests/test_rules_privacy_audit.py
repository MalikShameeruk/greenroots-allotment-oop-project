"""Tests for the v1.1 additions: date rules, overdue report, data protection and audit trail."""

import json
import os

import pytest

from greenroots.exceptions import AllocationError, BillingError, OperationNotAllowedError, PaymentError, ValidationError
from greenroots.models.enums import ActivityCategory, ConcessionReason, MembershipType, PaymentMethod
from greenroots.sample_data import load_sample_data
from greenroots.services.system import GreenRootsSystem


# ---------------------------------------------------------------------- #
# Business rules on dates (session date is 2026-12-01 in the fixtures)
# ---------------------------------------------------------------------- #
class TestNoFutureDates:
    def test_payment_cannot_be_dated_in_the_future(self, sample_system):
        with pytest.raises(PaymentError, match="after today"):
            sample_system.billing.record_payment("CHG-0002", 1833, PaymentMethod.CASH, "2026-12-02")
        assert len(sample_system.billing.get_charge("CHG-0002").payments) == 1  # only the earlier payment

    def test_registration_cannot_be_in_the_future(self, system):
        with pytest.raises(ValidationError, match="registration date"):
            system.members.register_plot_holder("Ann", "Lee", "ann@example.com", "07700 900001", "1 Road",
                                                registration_date="2027-01-01")

    def test_allocation_cannot_end_in_the_future(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        with pytest.raises(ValidationError, match="cannot end after today"):
            ctx.system.allocations.end_allocation(allocation.allocation_id, "2027-01-31")
        assert allocation.is_active and ctx.plot_a1.is_occupied

    def test_charge_year_limited_to_next_year(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        assert ctx.system.billing.generate_charge(allocation.allocation_id, 2027).charge_year == 2027
        with pytest.raises(BillingError, match="at the latest"):
            ctx.system.billing.generate_charge(allocation.allocation_id, 2028)

    def test_charge_cannot_be_issued_in_the_future(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        with pytest.raises(BillingError, match="issued with a date after today"):
            ctx.system.billing.generate_charge(allocation.allocation_id, 2026, issue_date="2026-12-15")

    def test_sample_data_moves_an_early_session_date_forward(self):
        system = GreenRootsSystem(today="2026-01-15")
        load_sample_data(system)
        assert str(system.today) == "2026-12-01"


# ---------------------------------------------------------------------- #
# Overdue charges report
# ---------------------------------------------------------------------- #
class TestOverdueReport:
    def test_lists_overdue_charges_longest_first(self, sample_system):
        rows = sample_system.reports.overdue_charges()
        assert [r["charge_id"] for r in rows] == ["CHG-0002"]  # Ali has paid in full, Maryam is late
        assert [r["days_overdue"] for r in rows] == sorted((r["days_overdue"] for r in rows), reverse=True)

    def test_arrears_include_every_missed_instalment(self, sample_system):
        maryam = {r["charge_id"]: r for r in sample_system.reports.overdue_charges()}["CHG-0002"]
        # £55.00 in 3 instalments, first (£18.34) paid; the other two fell due in April and May.
        assert maryam["arrears_pence"] == 5500 - 1834
        assert maryam["due_date"] == "2026-04-03" and maryam["days_overdue"] == 242

    def test_not_overdue_before_due_date(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        charge = ctx.system.billing.generate_charge(allocation.allocation_id, 2026)  # due 2026-12-31
        assert ctx.system.reports.overdue_charges() == []
        assert charge.arrears_pence(ctx.system.today) == 0 and charge.days_overdue(ctx.system.today) == 0
        ctx.system.set_today("2027-01-10")
        assert ctx.system.reports.overdue_charges()[0]["days_overdue"] == 10


# ---------------------------------------------------------------------- #
# Data protection (UK GDPR)
# ---------------------------------------------------------------------- #
class TestDataProtection:
    def _former_member_with_history(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a2.plot_id, ctx.concession.person_id, "2026-01-01")
        charge = ctx.system.billing.generate_charge(allocation.allocation_id, 2026)
        _, receipt = ctx.system.billing.record_payment(charge.charge_id, charge.total_pence, PaymentMethod.CASH)
        ctx.system.allocations.end_allocation(allocation.allocation_id, "2026-11-30")
        return charge, receipt

    def test_delete_refused_when_financial_records_exist(self, ctx):
        self._former_member_with_history(ctx)
        with pytest.raises(OperationNotAllowedError, match="Anonymise"):
            ctx.system.members.delete_plot_holder(ctx.concession.person_id)

    def test_anonymise_removes_personal_data_but_keeps_accounts(self, ctx):
        charge, receipt = self._former_member_with_history(ctx)
        old_email = ctx.concession.email
        holder = ctx.system.members.anonymise_plot_holder(ctx.concession.person_id)
        assert holder.is_anonymised and holder.full_name == "Former Member"
        assert holder.email.endswith("@anonymised.invalid") and holder.address.startswith("Removed")
        assert holder.concession_reason is ConcessionReason.WITHHELD  # may reveal health or income
        assert receipt.plot_holder_name == "Former Member"
        assert charge.total_pence > 0 and charge.paid_pence == charge.total_pence  # accounts unchanged
        # The old email address is free again for a new registration.
        ctx.system.members.register_plot_holder("New", "Member", old_email, "07700 900123", "3 Lane")

    def test_anonymised_member_cannot_be_changed_or_given_a_plot(self, ctx):
        self._former_member_with_history(ctx)
        ctx.system.members.anonymise_plot_holder(ctx.concession.person_id)
        with pytest.raises(OperationNotAllowedError):
            ctx.system.members.update_plot_holder(ctx.concession.person_id, first_name="Back")
        with pytest.raises(OperationNotAllowedError):
            ctx.system.members.anonymise_plot_holder(ctx.concession.person_id)
        with pytest.raises(AllocationError, match="anonymised"):
            ctx.system.allocations.allocate_plot(ctx.plot_a3.plot_id, ctx.concession.person_id)

    def test_anonymise_refused_with_plot_or_debt(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        with pytest.raises(OperationNotAllowedError, match="still holds a plot"):
            ctx.system.members.anonymise_plot_holder(ctx.standard.person_id)
        ctx.system.billing.generate_charge(allocation.allocation_id, 2026)
        ctx.system.allocations.end_allocation(allocation.allocation_id, "2026-11-30")
        with pytest.raises(OperationNotAllowedError, match="outstanding balance"):
            ctx.system.members.anonymise_plot_holder(ctx.standard.person_id)

    def test_withheld_reason_is_reserved(self, system):
        assert ConcessionReason.WITHHELD not in ConcessionReason.selectable()
        with pytest.raises(ValidationError, match="reserved"):
            system.members.register_plot_holder("Ann", "Lee", "ann@example.com", "07700 900001", "1 Road",
                                                MembershipType.CONCESSIONARY, ConcessionReason.WITHHELD)

    def test_subject_access_export_contains_everything_held(self, sample_system, tmp_path):
        path = sample_system.data_exchange.export_subject_access("PH-0001", os.path.join(str(tmp_path), "sar"))
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        assert path.endswith("sar.json")
        assert record["personal_details"]["email"] == "ali.khan@example.com"
        assert {a["allocation_id"] for a in record["allocations"]} == {"ALC-0001"}
        assert [c["charge_id"] for c in record["charges"]] == ["CHG-0001"]
        assert len(record["receipts"]) == 1 and record["purposes"]

    def test_anonymised_state_survives_json_round_trip(self, ctx, tmp_path):
        self._former_member_with_history(ctx)
        ctx.system.members.anonymise_plot_holder(ctx.concession.person_id)
        path = ctx.system.data_exchange.export_json(os.path.join(str(tmp_path), "data.json"))
        restored = GreenRootsSystem(today="2026-12-01")
        restored.data_exchange.import_json(path)
        holder = restored.members.get_plot_holder(ctx.concession.person_id)
        assert holder.is_anonymised and holder.concession_reason is ConcessionReason.WITHHELD


# ---------------------------------------------------------------------- #
# Activity (audit) log
# ---------------------------------------------------------------------- #
class TestActivityLog:
    def test_key_actions_are_recorded(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        charge = ctx.system.billing.generate_charge(allocation.allocation_id, 2026)
        ctx.system.billing.record_payment(charge.charge_id, charge.total_pence, PaymentMethod.DEBIT_CARD)
        categories = [e.category for e in ctx.system.store.activity]
        for expected in (ActivityCategory.SITE, ActivityCategory.PLOT, ActivityCategory.MEMBER,
                         ActivityCategory.ALLOCATION, ActivityCategory.BILLING, ActivityCategory.PAYMENT):
            assert expected in categories
        newest = ctx.system.reports.activity_log(limit=1)[0]
        assert newest.category is ActivityCategory.PAYMENT and charge.charge_id in newest.message

    def test_failed_actions_are_not_recorded(self, ctx):
        before = len(ctx.system.store.activity)
        with pytest.raises(ValidationError):
            ctx.system.members.register_plot_holder("", "Lee", "x@example.com", "07700 900001", "Addr")
        assert len(ctx.system.store.activity) == before

    def test_log_holds_ids_not_personal_details(self, sample_system):
        text = " ".join(e.message for e in sample_system.store.activity)
        assert "PH-0001" in text
        assert "Ali Khan" not in text and "ali.khan@example.com" not in text

    def test_filter_by_category(self, sample_system):
        payments = sample_system.reports.activity_log(category=ActivityCategory.PAYMENT)
        assert len(payments) == 2 and all(e.category is ActivityCategory.PAYMENT for e in payments)
