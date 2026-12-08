"""Class-level unit tests for the domain model."""

import pytest

from greenroots.exceptions import (
    BillingError,
    DuplicateError,
    OperationNotAllowedError,
    PaymentError,
    ValidationError,
)
from greenroots.models import (
    Allocation,
    AllotmentSite,
    Announcement,
    AnnouncementCategory,
    ChargeLine,
    ConcessionaryMember,
    ConcessionReason,
    InstalmentPlan,
    MaintenanceCharge,
    MembershipType,
    OneOffPlan,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Person,
    Plot,
    PlotHolder,
    PlotStatus,
    StandardMember,
)
from greenroots.utils.simple_date import SimpleDate


def make_standard(person_id="PH-0001"):
    return StandardMember(person_id, "Amira", "Hassan", "amira@example.com", "07700 900201", "1 Road", "2025-01-01")


def make_concession(person_id="PH-0002"):
    return ConcessionaryMember(person_id, "George", "Whitfield", "george@example.com", "07700 900204", "2 Street",
                               "2025-01-01", ConcessionReason.SENIOR_CITIZEN)


def make_charge(total_pence=12000, plan=None):
    return MaintenanceCharge("CHG-0001", "ALC-0001", "PH-0001", "PLOT-0001", "SITE-001", 2026,
                             "2026-02-01", "2026-03-03", [ChargeLine("Rent", total_pence)], plan)


class TestPeople:
    def test_polymorphic_membership_rules(self):
        members: list[PlotHolder] = [make_standard(), make_concession()]
        assert [m.membership_type for m in members] == [MembershipType.STANDARD, MembershipType.CONCESSIONARY]
        assert [m.plot_discount_rate() for m in members] == [0.0, 0.5]
        assert [m.max_plots() for m in members] == [2, 1]
        assert all(m.role() == "Plot Holder" for m in members)

    def test_base_classes_cannot_be_used_directly(self):
        person = Person("X-1", "Ann", "Lee", "ann@example.com", "07700 900000")
        with pytest.raises(NotImplementedError):
            person.role()
        holder = PlotHolder("X-2", "Ann", "Lee", "ann2@example.com", "07700 900000", "Addr", "2026-01-01")
        with pytest.raises(NotImplementedError):
            holder.max_plots()

    def test_encapsulated_setters_validate(self):
        member = make_standard()
        with pytest.raises(ValidationError):
            member.email = "not-an-email"
        with pytest.raises(ValidationError):
            member.first_name = ""
        assert member.email == "amira@example.com"  # unchanged after failed update

    def test_concession_requires_reason(self):
        with pytest.raises(ValidationError):
            ConcessionaryMember("PH-9", "A", "B", "a@b.com", "07700 900000", "Addr", "2026-01-01", None)

    def test_dict_round_trip_rebuilds_correct_subclass(self):
        restored = PlotHolder.from_dict(make_concession().to_dict())
        assert isinstance(restored, ConcessionaryMember)
        assert restored.concession_reason is ConcessionReason.SENIOR_CITIZEN


class TestPlotAndSite:
    def test_plot_status_transitions(self):
        plot = Plot("PLOT-0001", "SITE-001", "a1", 250)
        assert plot.plot_number == "A1" and plot.is_available
        plot.mark_occupied()
        with pytest.raises(OperationNotAllowedError):
            plot.mark_occupied()  # cannot double-book
        with pytest.raises(OperationNotAllowedError):
            plot.mark_unavailable()  # cannot take an occupied plot out of use
        plot.mark_available()
        plot.mark_unavailable()
        assert plot.status is PlotStatus.UNAVAILABLE

    def test_plot_size_must_be_positive(self):
        with pytest.raises(ValidationError):
            Plot("PLOT-0001", "SITE-001", "A1", 0)

    def test_site_composition_and_unique_plot_numbers(self):
        site = AllotmentSite("SITE-001", "Willow Lane", "Willow Lane, Twickenham")
        site.add_plot(Plot("PLOT-0001", "SITE-001", "A1", 250))
        with pytest.raises(DuplicateError):
            site.add_plot(Plot("PLOT-0002", "SITE-001", "a1", 100))
        with pytest.raises(ValidationError):
            site.add_plot(Plot("PLOT-0003", "SITE-999", "B1", 100))
        assert site.plot_count == 1 and site.total_area_sqm() == 250

    def test_site_protects_occupied_plots(self):
        site = AllotmentSite("SITE-001", "Willow Lane", "Willow Lane, Twickenham")
        plot = Plot("PLOT-0001", "SITE-001", "A1", 250)
        site.add_plot(plot)
        plot.mark_occupied()
        assert site.occupancy_rate() == 100.0
        with pytest.raises(OperationNotAllowedError):
            site.remove_plot("PLOT-0001")

    def test_plots_property_returns_a_copy(self):
        site = AllotmentSite("SITE-001", "Willow Lane", "Willow Lane, Twickenham")
        site.add_plot(Plot("PLOT-0001", "SITE-001", "A1", 250))
        site.plots.clear()
        assert site.plot_count == 1


class TestAnnouncement:
    def test_active_window(self):
        notice = Announcement("ANN-001", "SITE-001", "Water off", "Pipe repair", AnnouncementCategory.MAINTENANCE,
                              "2026-12-01", "2026-12-10")
        assert not notice.is_active(SimpleDate(2026, 11, 30))
        assert notice.is_active(SimpleDate(2026, 12, 5))
        assert not notice.is_active(SimpleDate(2026, 12, 11))

    def test_expiry_cannot_precede_publication(self):
        with pytest.raises(ValidationError):
            Announcement("ANN-001", "SITE-001", "T", "D", AnnouncementCategory.EVENT, "2026-12-10", "2026-12-01")


class TestAllocation:
    def test_end_rules(self):
        allocation = Allocation("ALC-0001", make_standard(), Plot("PLOT-0001", "SITE-001", "A1", 250), "2026-01-01")
        with pytest.raises(ValidationError):
            allocation.end(SimpleDate(2025, 12, 31))
        allocation.end(SimpleDate(2026, 6, 30))
        assert not allocation.is_active
        with pytest.raises(OperationNotAllowedError):
            allocation.end(SimpleDate(2026, 7, 1))

    def test_transfer_requires_different_holder(self):
        holder = make_standard()
        allocation = Allocation("ALC-0001", holder, Plot("PLOT-0001", "SITE-001", "A1", 250), "2026-01-01")
        with pytest.raises(OperationNotAllowedError):
            allocation.transfer_to_holder(holder)
        allocation.transfer_to_holder(make_concession())
        assert allocation.plot_holder.person_id == "PH-0002"


class TestPaymentPlans:
    def test_one_off_schedule(self):
        schedule = OneOffPlan().schedule(12000, SimpleDate(2026, 3, 1))
        assert len(schedule) == 1 and schedule[0].amount_pence == 12000

    def test_instalments_add_up_exactly(self):
        schedule = InstalmentPlan(3).schedule(10000, SimpleDate(2026, 1, 31))
        assert [i.amount_pence for i in schedule] == [3334, 3333, 3333]
        assert sum(i.amount_pence for i in schedule) == 10000
        assert [str(i.due_date) for i in schedule] == ["2026-01-31", "2026-02-28", "2026-03-31"]

    @pytest.mark.parametrize("count", [1, 13, "x"])
    def test_instalment_count_limits(self, count):
        with pytest.raises(ValidationError):
            InstalmentPlan(count)


class TestMaintenanceCharge:
    def test_status_is_calculated_from_payments(self):
        charge = make_charge(12000, InstalmentPlan(4))
        assert charge.status is PaymentStatus.UNPAID
        charge.add_payment(Payment("PAY-1", "CHG-0001", 3000, "2026-03-03", PaymentMethod.CASH, "TXN-1"))
        assert charge.status is PaymentStatus.PARTIALLY_PAID
        assert charge.outstanding_pence == 9000
        assert charge.minimum_next_payment() == 3000

    def test_one_off_requires_full_balance(self):
        charge = make_charge(12000)
        with pytest.raises(PaymentError):
            charge.validate_payment(5000, SimpleDate(2026, 3, 1))
        charge.add_payment(Payment("PAY-1", "CHG-0001", 12000, "2026-03-01", PaymentMethod.CASH, "TXN-1"))
        assert charge.status is PaymentStatus.PAID

    def test_cannot_overpay_or_pay_before_issue(self):
        charge = make_charge(12000, InstalmentPlan(2))
        with pytest.raises(PaymentError):
            charge.validate_payment(12001, SimpleDate(2026, 3, 1))
        with pytest.raises(PaymentError):
            charge.validate_payment(6000, SimpleDate(2026, 1, 1))

    def test_plan_locked_after_first_payment(self):
        charge = make_charge(12000, InstalmentPlan(2))
        charge.change_payment_plan(InstalmentPlan(3))
        charge.add_payment(Payment("PAY-1", "CHG-0001", 4000, "2026-03-03", PaymentMethod.CASH, "TXN-1"))
        with pytest.raises(BillingError):
            charge.change_payment_plan(OneOffPlan())

    def test_overdue_detection(self):
        charge = make_charge(12000)
        assert not charge.is_overdue(SimpleDate(2026, 3, 3))
        assert charge.is_overdue(SimpleDate(2026, 3, 4))

    def test_payment_is_immutable(self):
        payment = Payment("PAY-1", "CHG-0001", 100, "2026-03-03", PaymentMethod.CASH, "TXN-1")
        with pytest.raises(AttributeError):
            payment.amount_pence = 1
