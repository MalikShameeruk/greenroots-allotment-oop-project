"""Demonstration data so the application can be explored straight away.

The data is kept small on purpose: no list has more than three records, so
every screen is easy to read. Everything is created through the public
service methods, so the sample data obeys exactly the same business rules as
data entered by a user. All people, addresses and contact details are
fictitious (phone numbers use the Ofcom drama range, emails use example.com).
"""

from greenroots.models.enums import (
    AnnouncementCategory,
    ConcessionReason,
    FacilityType,
    MembershipType,
    PaymentMethod,
)
from greenroots.models.payment import InstalmentPlan
from greenroots.services.system import GreenRootsSystem
from greenroots.utils.simple_date import SimpleDate

# The sample records include events up to 1 October 2026 (the latest registration),
# so the session date must be on or after it for the business rules to accept them.
SAMPLE_EARLIEST_SESSION_DATE = SimpleDate(2026, 10, 1)
SAMPLE_DEFAULT_SESSION_DATE = SimpleDate(2026, 12, 1)


def load_sample_data(system: GreenRootsSystem) -> dict:
    """Populate ``system`` with sample records and return a count summary.

    If the session date is earlier than the sample events, it is moved forward
    to 1 December 2026 so that no sample record is dated in the future.
    """
    if system.today < SAMPLE_EARLIEST_SESSION_DATE:
        system.set_today(SAMPLE_DEFAULT_SESSION_DATE)
    members, sites, allocations, billing = system.members, system.sites, system.allocations, system.billing

    # ----- Site managers (2) ----- #
    shameer = members.register_site_manager("Shameer", "Malik", "shameer.malik@example.com", "07700 900101")
    emily = members.register_site_manager("Emily", "Clarke", "emily.clarke@example.com", "07700 900102")

    # ----- Sites (2) ----- #
    willow = sites.create_site(
        "Willow Lane Allotments", "Willow Lane, Twickenham TW2 7AB", "Main site with a water tap and tool shed.",
        shameer.person_id,
    )
    meadow = sites.create_site(
        "Meadowbank Gardens", "Meadowbank Road, Hounslow TW3 1CD", "Small quiet site with an orchard.", emily.person_id
    )

    # ----- Plots (3) ----- #
    plot_a1 = sites.add_plot(willow.site_id, "A1", 250, "By the main gate")
    sites.add_plot(willow.site_id, "A2", 125, "Next to the water tap")
    plot_b1 = sites.add_plot(meadow.site_id, "B1", 200, "Orchard side")

    # ----- Facilities (3) ----- #
    sites.add_facility(willow.site_id, "Water tap", FacilityType.WATER_POINT, "Open April to October")
    sites.add_facility(willow.site_id, "Tool shed", FacilityType.TOOL_SHED, "Shared tools and wheelbarrows")
    sites.add_facility(meadow.site_id, "Compost area", FacilityType.COMPOST_AREA)

    # ----- Plot holders (3) ----- #
    ali = members.register_plot_holder(
        "Ali", "Khan", "ali.khan@example.com", "07700 900201",
        "12 Cross Deep, Twickenham TW1 4QJ", registration_date="2024-03-10",
    )
    maryam = members.register_plot_holder(
        "Maryam", "Hussain", "maryam.hussain@example.com", "07700 900202",
        "8 Waldegrave Road, Teddington TW11 8LA", MembershipType.CONCESSIONARY, ConcessionReason.STUDENT,
        registration_date="2025-09-01",
    )
    members.register_plot_holder(  # Oliver is waiting for a plot
        "Oliver", "Smith", "oliver.smith@example.com", "07700 900203",
        "55 Queens Road, Richmond TW10 6JW", registration_date="2026-10-01",
    )

    # ----- Allocations (2): plot A2 stays free ----- #
    ali_plot = allocations.allocate_plot(plot_a1.plot_id, ali.person_id, "2024-04-01")
    maryam_plot = allocations.allocate_plot(plot_b1.plot_id, maryam.person_id, "2025-09-15")

    # ----- 2026 maintenance charges (2) ----- #
    ali_charge = billing.generate_charge(ali_plot.allocation_id, 2026, issue_date="2026-02-01")
    maryam_charge = billing.generate_charge(maryam_plot.allocation_id, 2026, issue_date="2026-02-01")
    billing.change_payment_plan(maryam_charge.charge_id, InstalmentPlan(3))

    # ----- Payments (2, simulated): Ali paid in full, Maryam paid her first instalment ----- #
    billing.record_payment(ali_charge.charge_id, ali_charge.total_pence, PaymentMethod.DEBIT_CARD, "2026-02-10")
    billing.record_payment(maryam_charge.charge_id, maryam_charge.minimum_next_payment(), PaymentMethod.CASH, "2026-03-02")

    # ----- Announcements (3) ----- #
    notices = system.announcements
    notices.publish(willow.site_id, "Water off on Saturday",
                    "The water tap will be off on Saturday morning for a repair. Please fill your cans on Friday. "
                    "Shameer (site manager)",
                    AnnouncementCategory.MAINTENANCE, "2026-11-25", "2026-12-12")
    notices.publish(willow.site_id, "Winter seed swap",
                    "Bring spare seeds to swap with other members. Tea in the tool shed. Shameer (site manager)",
                    AnnouncementCategory.EVENT, "2026-11-28", "2026-12-14")
    notices.publish(meadow.site_id, "Compost area closed",
                    "The compost area is closed while new bays are built. Emily (site manager)",
                    AnnouncementCategory.FACILITY_CLOSURE, "2026-11-30", "2026-12-20")

    return {
        "site_managers": len(members.list_site_managers()),
        "sites": len(sites.list_sites()),
        "plots": len(sites.list_plots()),
        "plot_holders": len(members.list_plot_holders()),
        "allocations": len(allocations.list_allocations()),
        "charges": len(billing.list_charges()),
        "payments": len(billing.payment_history()),
    }
