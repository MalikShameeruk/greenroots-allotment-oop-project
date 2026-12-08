"""Component tests for the service layer (business rules across classes)."""

import os
import random

import pytest

from greenroots.exceptions import (
    AllocationError,
    BillingError,
    DuplicateError,
    NotFoundError,
    OperationNotAllowedError,
    PaymentError,
    ValidationError,
)
from greenroots.models.enums import (
    AnnouncementCategory,
    ConcessionReason,
    FacilityType,
    MembershipType,
    PaymentMethod,
    PaymentStatus,
    PlotStatus,
)
from greenroots.models.payment import InstalmentPlan
from greenroots.models.person import ConcessionaryMember
from greenroots.services.payment_gateway import SimulatedPaymentGateway
from greenroots.services.system import GreenRootsSystem


class TestSiteService:
    def test_crud_for_sites(self, ctx):
        sites = ctx.system.sites
        site = sites.create_site("Meadowbank", "Meadowbank Road")
        assert sites.get_site(site.site_id.lower()) is site  # IDs are case-insensitive
        sites.update_site(site.site_id, name="Meadowbank Gardens", description="Orchard")
        assert site.name == "Meadowbank Gardens"
        with pytest.raises(DuplicateError):
            sites.create_site("willow lane", "Elsewhere")
        sites.delete_site(site.site_id)
        with pytest.raises(NotFoundError):
            sites.get_site(site.site_id)

    def test_cannot_delete_site_with_occupied_plots(self, ctx):
        ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        with pytest.raises(OperationNotAllowedError):
            ctx.system.sites.delete_site(ctx.site.site_id)

    def test_deleting_site_removes_index_entries(self, ctx):
        ctx.system.sites.delete_site(ctx.site.site_id)
        with pytest.raises(NotFoundError):
            ctx.system.sites.get_plot(ctx.plot_a1.plot_id)

    def test_plot_crud_and_status(self, ctx):
        sites = ctx.system.sites
        sites.update_plot(ctx.plot_a2.plot_id, plot_number="B9", size_sqm="150")
        assert ctx.plot_a2.plot_number == "B9" and ctx.plot_a2.size_sqm == 150
        with pytest.raises(DuplicateError):
            sites.update_plot(ctx.plot_a2.plot_id, plot_number="a1")
        sites.set_plot_unavailable(ctx.plot_a3.plot_id)
        assert sites.list_plots(status=PlotStatus.UNAVAILABLE) == [ctx.plot_a3]
        sites.remove_plot(ctx.plot_a3.plot_id)
        assert len(sites.list_plots(ctx.site.site_id)) == 2

    def test_facilities(self, ctx):
        facility = ctx.system.sites.add_facility(ctx.site.site_id, "Greenhouse", FacilityType.COMMUNAL_GREENHOUSE)
        assert ctx.site.facility_count == 4
        ctx.system.sites.update_facility(facility.facility_id, name="Big greenhouse")
        assert facility.name == "Big greenhouse"
        ctx.system.sites.remove_facility(facility.facility_id)
        assert ctx.site.facility_count == 3


class TestMemberService:
    def test_email_must_be_unique_across_people(self, ctx):
        with pytest.raises(DuplicateError):
            ctx.system.members.register_plot_holder("X", "Y", "HELEN@example.com", "07700 900000", "Addr")

    def test_update_changes_email_index(self, ctx):
        ctx.system.members.update_plot_holder(ctx.standard.person_id, email="amira.new@example.com")
        ctx.system.members.register_plot_holder("New", "Person", "amira@example.com", "07700 900000", "Addr")

    def test_membership_change_relinks_allocations(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        updated = ctx.system.members.change_membership(ctx.standard.person_id, MembershipType.CONCESSIONARY,
                                                        ConcessionReason.STUDENT)
        assert isinstance(updated, ConcessionaryMember)
        assert allocation.plot_holder is updated
        assert ctx.system.members.get_plot_holder(ctx.standard.person_id) is updated

    def test_membership_change_respects_plot_limit(self, ctx):
        ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        ctx.system.allocations.allocate_plot(ctx.plot_a2.plot_id, ctx.standard.person_id, "2026-01-01")
        with pytest.raises(AllocationError):
            ctx.system.members.change_membership(ctx.standard.person_id, MembershipType.CONCESSIONARY,
                                                 ConcessionReason.STUDENT)

    def test_cannot_delete_holder_with_plot_or_debt(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        with pytest.raises(OperationNotAllowedError):
            ctx.system.members.delete_plot_holder(ctx.standard.person_id)
        ctx.system.billing.generate_charge(allocation.allocation_id, 2026)
        ctx.system.allocations.end_allocation(allocation.allocation_id, "2026-11-30")
        with pytest.raises(OperationNotAllowedError):
            ctx.system.members.delete_plot_holder(ctx.standard.person_id)

    def test_cannot_delete_manager_who_manages_a_site(self, ctx):
        with pytest.raises(OperationNotAllowedError):
            ctx.system.members.delete_site_manager(ctx.manager.person_id)
        ctx.system.sites.assign_manager(ctx.site.site_id, None)
        ctx.system.members.delete_site_manager(ctx.manager.person_id)


class TestAllocationService:
    def test_allocation_occupies_plot(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        assert ctx.plot_a1.is_occupied
        assert ctx.system.allocations.active_allocation_for_plot(ctx.plot_a1.plot_id) is allocation

    def test_cannot_double_book_a_plot(self, ctx):
        ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        with pytest.raises(AllocationError):
            ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.concession.person_id, "2026-01-01")

    def test_plot_limits_are_polymorphic(self, ctx):
        allocations = ctx.system.allocations
        allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.concession.person_id, "2026-01-01")
        with pytest.raises(AllocationError):
            allocations.allocate_plot(ctx.plot_a2.plot_id, ctx.concession.person_id, "2026-01-01")  # limit 1
        allocations.allocate_plot(ctx.plot_a2.plot_id, ctx.standard.person_id, "2026-01-01")
        allocations.allocate_plot(ctx.plot_a3.plot_id, ctx.standard.person_id, "2026-01-01")  # limit 2
        extra = ctx.system.sites.add_plot(ctx.site.site_id, "A4", 50)
        with pytest.raises(AllocationError):
            allocations.allocate_plot(extra.plot_id, ctx.standard.person_id, "2026-01-01")

    def test_cannot_allocate_unavailable_plot_or_before_registration(self, ctx):
        ctx.system.sites.set_plot_unavailable(ctx.plot_a3.plot_id)
        with pytest.raises(AllocationError):
            ctx.system.allocations.allocate_plot(ctx.plot_a3.plot_id, ctx.standard.person_id, "2026-01-01")
        with pytest.raises(ValidationError):
            ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2024-12-31")

    def test_move_transfer_and_end(self, ctx):
        allocations = ctx.system.allocations
        allocation = allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        allocations.move_to_plot(allocation.allocation_id, ctx.plot_a2.plot_id)
        assert ctx.plot_a1.is_available and ctx.plot_a2.is_occupied
        allocations.transfer_to_holder(allocation.allocation_id, ctx.concession.person_id)
        assert allocation.plot_holder is ctx.concession
        allocations.end_allocation(allocation.allocation_id, "2026-11-30")
        assert ctx.plot_a2.is_available and not allocation.is_active
        assert allocations.list_allocations(active_only=True) == []
        assert len(allocations.history_for_plot(ctx.plot_a2.plot_id)) == 1

    def test_delete_only_without_charges(self, ctx):
        allocations = ctx.system.allocations
        mistake = allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        allocations.delete_allocation(mistake.allocation_id)
        assert ctx.plot_a1.is_available
        charged = allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        ctx.system.billing.generate_charge(charged.allocation_id, 2026)
        with pytest.raises(OperationNotAllowedError):
            allocations.delete_allocation(charged.allocation_id)


class TestChargeCalculation:
    def _lines(self, ctx, holder, plot, start, year=2026):
        allocation = ctx.system.allocations.allocate_plot(plot.plot_id, holder.person_id, start)
        return {line.description.split(" (")[0]: line.amount_pence
                for line in ctx.system.billing.preview_charge(allocation.allocation_id, year)}

    def test_standard_full_year(self, ctx):
        lines = self._lines(ctx, ctx.standard, ctx.plot_a1, "2025-06-01")
        # 250 m² x 40p = £100; 3 facilities x £5 = £15; admin £10
        assert lines == {"Plot rent": 10000, "Facilities levy": 1500, "Administration & insurance fee": 1000}

    def test_concession_discount_applies_to_rent_only(self, ctx):
        lines = self._lines(ctx, ctx.concession, ctx.plot_a2, "2025-06-01")
        assert lines["Plot rent"] == 4000
        assert lines["Concessionary discount"] == -2000
        assert sum(lines.values()) == 4000 - 2000 + 1500 + 1000

    def test_part_year_is_pro_rated(self, ctx):
        lines = self._lines(ctx, ctx.standard, ctx.plot_a1, "2026-07-15")
        assert lines["Plot rent"] == 5000  # 6 of 12 months

    def test_facilities_levy_is_capped(self, ctx):
        for index in range(5):
            ctx.system.sites.add_facility(ctx.site.site_id, f"Extra {index}", FacilityType.OTHER)
        lines = self._lines(ctx, ctx.standard, ctx.plot_a1, "2025-01-01")
        assert lines["Facilities levy"] == 3000  # 8 x £5 = £40, capped at £30

    def test_cannot_charge_before_allocation_started(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        with pytest.raises(BillingError):
            ctx.system.billing.generate_charge(allocation.allocation_id, 2025)


class TestBillingService:
    def test_charge_once_per_allocation_per_year(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        charge = ctx.system.billing.generate_charge(allocation.allocation_id, 2026)
        assert str(charge.due_date) == "2026-12-31"  # issued 2026-12-01 + 30 days
        with pytest.raises(DuplicateError):
            ctx.system.billing.generate_charge(allocation.allocation_id, 2026)

    def test_annual_run_skips_already_charged(self, ctx):
        first = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        ctx.system.allocations.allocate_plot(ctx.plot_a2.plot_id, ctx.concession.person_id, "2026-01-01")
        ctx.system.billing.generate_charge(first.allocation_id, 2026)
        created, skipped = ctx.system.billing.generate_annual_charges(2026)
        assert len(created) == 1 and len(skipped) == 1

    def test_payment_updates_balance_and_issues_receipt(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        charge = ctx.system.billing.generate_charge(allocation.allocation_id, 2026, InstalmentPlan(4))
        payment, receipt = ctx.system.billing.record_payment(charge.charge_id, charge.minimum_next_payment(),
                                                             PaymentMethod.DEBIT_CARD)
        assert charge.status is PaymentStatus.PARTIALLY_PAID
        assert receipt.balance_after_pence == charge.outstanding_pence == 12500 - payment.amount_pence
        assert len(payment.authorisation_code) == 6
        assert "Amira Hassan" in receipt.render()
        assert ctx.system.billing.receipt_for_payment(payment.payment_id) is receipt

    def test_invalid_payments_are_rejected_before_processing(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        charge = ctx.system.billing.generate_charge(allocation.allocation_id, 2026)
        with pytest.raises(PaymentError):
            ctx.system.billing.record_payment(charge.charge_id, 100, PaymentMethod.CASH)  # one-off needs full amount
        assert charge.payments == [] and ctx.system.billing.list_receipts() == []

    def test_gateway_declines_large_card_payment(self, ctx):
        ctx.system.sites.update_plot(ctx.plot_a1.plot_id, size_sqm=1000)
        ctx.system.billing.replace_policy(ctx.system.billing.policy.__class__(rent_per_sqm_pence=100))
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        charge = ctx.system.billing.generate_charge(allocation.allocation_id, 2026)
        with pytest.raises(PaymentError, match="limited to £500"):
            ctx.system.billing.record_payment(charge.charge_id, charge.total_pence, PaymentMethod.CREDIT_CARD)
        ctx.system.billing.record_payment(charge.charge_id, charge.total_pence, PaymentMethod.BANK_TRANSFER)
        assert charge.status is PaymentStatus.PAID

    def test_random_decline_rate_is_repeatable_with_seed(self):
        gateway = SimulatedPaymentGateway(decline_rate=1.0, rng=random.Random(1))
        assert not gateway.process(1000, PaymentMethod.DEBIT_CARD).approved

    def test_cancel_only_unpaid_charges(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        charge = ctx.system.billing.generate_charge(allocation.allocation_id, 2026, InstalmentPlan(2))
        ctx.system.billing.record_payment(charge.charge_id, charge.minimum_next_payment(), PaymentMethod.CASH)
        with pytest.raises(OperationNotAllowedError):
            ctx.system.billing.cancel_charge(charge.charge_id)

    def test_new_rates_do_not_change_existing_charges(self, ctx):
        allocation = ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        charge = ctx.system.billing.generate_charge(allocation.allocation_id, 2026)
        ctx.system.billing.replace_policy(ctx.system.billing.policy.__class__(rent_per_sqm_pence=80))
        assert charge.total_pence == 12500


class TestAnnouncementService:
    def test_publish_update_delete(self, ctx):
        service = ctx.system.announcements
        notice = service.publish(ctx.site.site_id, "Open day", "All welcome", AnnouncementCategory.EVENT,
                                 "2026-11-20", "2026-12-20")
        assert service.list_announcements(active_only=True) == [notice]
        service.update(notice.announcement_id, title="Open day (rescheduled)", clear_expiry=True)
        assert notice.expiry_date is None and notice.title.endswith("(rescheduled)")
        service.delete(notice.announcement_id)
        assert service.list_announcements() == []

    def test_future_notice_is_not_active(self, ctx):
        ctx.system.announcements.publish(ctx.site.site_id, "Later", "Soon", AnnouncementCategory.GENERAL, "2027-01-01")
        assert ctx.system.announcements.list_announcements(active_only=True) == []


class TestReportService:
    def test_sample_data_summary(self, sample_system):
        summary = sample_system.reports.system_summary()
        assert summary["sites"] == 2 and summary["plots"] == 3
        assert summary["occupied"] + summary["available"] + summary["unavailable"] == summary["plots"]
        assert summary["total_charged_pence"] == summary["total_paid_pence"] + summary["total_outstanding_pence"]
        assert summary["members_with_plots"] == 2 and summary["members_waiting"] == 1

    def test_outstanding_balances_sorted_largest_first(self, sample_system):
        rows = sample_system.reports.outstanding_balances()
        amounts = [row["outstanding_pence"] for row in rows]
        assert amounts == sorted(amounts, reverse=True)
        assert all(row["overdue"] for row in rows)

    def test_plot_listing_shows_current_holder(self, ctx):
        ctx.system.allocations.allocate_plot(ctx.plot_a1.plot_id, ctx.standard.person_id, "2026-01-01")
        rows = {row["plot_id"]: row for row in ctx.system.reports.plot_listing()}
        assert rows[ctx.plot_a1.plot_id]["holder"].startswith("Amira Hassan")
        assert rows[ctx.plot_a2.plot_id]["holder"] == "-"

    def test_occupancy_chart_is_saved(self, sample_system, tmp_path):
        target = os.path.join(str(tmp_path), "chart.png")
        path = sample_system.reports.save_occupancy_chart(target)
        assert os.path.isfile(target) and path.endswith("chart.png")


def test_new_system_is_empty():
    system = GreenRootsSystem()
    assert system.reports.system_summary()["sites"] == 0
