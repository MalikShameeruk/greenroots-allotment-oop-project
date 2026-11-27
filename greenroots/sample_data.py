"""Demonstration data so the application can be explored straight away.

Everything is created through the public service methods, so the sample
data obeys exactly the same business rules as data entered by a user.
All people, addresses and contact details are fictitious.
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

    # ----- Site managers ----- #
    m1 = members.register_site_manager("Helen", "Okafor", "helen.okafor@greenroots.org.uk", "020 7946 0101")
    m2 = members.register_site_manager("David", "Marsh", "david.marsh@greenroots.org.uk", "020 7946 0102")

    # ----- Sites, plots and facilities ----- #
    riverside = sites.create_site(
        "Riverside Gardens", "Riverside Road, Twickenham TW1 3AA", "Large site beside the Thames towpath.", m1.person_id
    )
    oakfield = sites.create_site(
        "Oakfield Allotments", "Oakfield Lane, Teddington TW11 8BB", "Sheltered site with a communal orchard.", m1.person_id
    )
    hillcrest = sites.create_site(
        "Hillcrest Plots", "Hill Rise, Richmond TW10 6CC", "Small hillside site with raised beds.", m2.person_id
    )

    plot_specs = {
        riverside.site_id: [("A1", 250, "North row, by the gate"), ("A2", 250, "North row"), ("A3", 125, "North row, half plot"),
                            ("B1", 300, "South row, near water point"), ("B2", 300, "South row"), ("B3", 150, "South row, end")],
        oakfield.site_id: [("1", 200, "Orchard side"), ("2", 200, "Orchard side"), ("3", 100, "Centre path"),
                           ("4", 250, "Hedge boundary"), ("5", 125, "Centre path")],
        hillcrest.site_id: [("R1", 50, "Raised bed, accessible"), ("R2", 50, "Raised bed, accessible"),
                            ("H1", 150, "Upper terrace"), ("H2", 150, "Upper terrace")],
    }
    plots = {}
    for site_id, specs in plot_specs.items():
        for number, size, location in specs:
            plots[(site_id, number)] = sites.add_plot(site_id, number, size, location)

    sites.add_facility(riverside.site_id, "Main water trough", FacilityType.WATER_POINT, "Mains-fed, April-October")
    sites.add_facility(riverside.site_id, "Tool store", FacilityType.TOOL_SHED, "Shared mowers and wheelbarrows")
    sites.add_facility(riverside.site_id, "Compost bays", FacilityType.COMPOST_AREA, "Three-bay system")
    sites.add_facility(riverside.site_id, "Composting toilet", FacilityType.TOILET)
    sites.add_facility(oakfield.site_id, "Standpipe", FacilityType.WATER_POINT)
    sites.add_facility(oakfield.site_id, "Communal greenhouse", FacilityType.COMMUNAL_GREENHOUSE, "Seedling benches")
    sites.add_facility(hillcrest.site_id, "Rainwater butts", FacilityType.WATER_POINT, "Gravity-fed")

    sites.set_plot_unavailable(plots[(oakfield.site_id, "5")].plot_id)  # being cleared of bindweed

    # ----- Plot holders ----- #
    h = {}
    h["amira"] = members.register_plot_holder("Amira", "Hassan", "amira.hassan@example.com", "07700 900201",
                                              "12 Cross Deep, Twickenham TW1 4QJ", registration_date="2023-03-10")
    h["tom"] = members.register_plot_holder("Tom", "Gallagher", "tom.gallagher@example.com", "07700 900202",
                                            "4 Strawberry Hill Rd, Twickenham TW1 4PT", registration_date="2022-02-01")
    h["priya"] = members.register_plot_holder("Priya", "Nair", "priya.nair@example.com", "07700 900203",
                                              "88 Waldegrave Rd, Teddington TW11 8LA", registration_date="2024-01-20")
    h["george"] = members.register_plot_holder("George", "Whitfield", "george.whitfield@example.com", "07700 900204",
                                               "2 Church St, Twickenham TW1 3NJ", MembershipType.CONCESSIONARY,
                                               ConcessionReason.SENIOR_CITIZEN, registration_date="2021-05-05")
    h["lena"] = members.register_plot_holder("Lena", "Kowalski", "lena.kowalski@example.com", "07700 900205",
                                             "31 Kings Rd, Richmond TW10 6EG", MembershipType.CONCESSIONARY,
                                             ConcessionReason.STUDENT, registration_date="2025-09-01")
    h["sam"] = members.register_plot_holder("Sam", "O'Neill", "sam.oneill@example.com", "07700 900206",
                                            "7 High St, Teddington TW11 8EW", registration_date="2026-06-15")
    h["fatima"] = members.register_plot_holder("Fatima", "Begum", "fatima.begum@example.com", "07700 900207",
                                               "19 Heath Rd, Twickenham TW1 4BH", MembershipType.CONCESSIONARY,
                                               ConcessionReason.LOW_INCOME, registration_date="2024-04-11")
    h["ollie"] = members.register_plot_holder("Oliver", "Grant", "oliver.grant@example.com", "07700 900208",
                                              "55 Queens Rd, Richmond TW10 6JW", registration_date="2026-10-01")

    # ----- Allocations ----- #
    a = {}
    a["amira"] = allocations.allocate_plot(plots[(riverside.site_id, "A1")].plot_id, h["amira"].person_id, "2023-04-01")
    a["tom1"] = allocations.allocate_plot(plots[(riverside.site_id, "B1")].plot_id, h["tom"].person_id, "2022-03-01")
    a["tom2"] = allocations.allocate_plot(plots[(riverside.site_id, "B2")].plot_id, h["tom"].person_id, "2024-03-01")
    a["priya"] = allocations.allocate_plot(plots[(oakfield.site_id, "1")].plot_id, h["priya"].person_id, "2024-02-01")
    a["george"] = allocations.allocate_plot(plots[(oakfield.site_id, "3")].plot_id, h["george"].person_id, "2021-06-01")
    a["lena"] = allocations.allocate_plot(plots[(hillcrest.site_id, "R1")].plot_id, h["lena"].person_id, "2025-09-15")
    a["sam"] = allocations.allocate_plot(plots[(hillcrest.site_id, "H1")].plot_id, h["sam"].person_id, "2026-07-01")
    a["fatima"] = allocations.allocate_plot(plots[(riverside.site_id, "A3")].plot_id, h["fatima"].person_id, "2024-05-01")
    # A past tenancy that has ended (kept for history).
    old = allocations.allocate_plot(plots[(oakfield.site_id, "2")].plot_id, h["amira"].person_id, "2023-04-01")
    allocations.end_allocation(old.allocation_id, "2025-10-31")

    # ----- 2026 maintenance charges ----- #
    c = {}
    for key in ("amira", "tom1", "tom2", "priya", "george", "lena", "fatima"):
        c[key] = billing.generate_charge(a[key].allocation_id, 2026, issue_date="2026-02-01")
    c["sam"] = billing.generate_charge(a["sam"].allocation_id, 2026, issue_date="2026-07-01")
    billing.change_payment_plan(c["priya"].charge_id, InstalmentPlan(4))
    billing.change_payment_plan(c["fatima"].charge_id, InstalmentPlan(3))

    # ----- Payments (simulated) ----- #
    billing.record_payment(c["amira"].charge_id, c["amira"].total_pence, PaymentMethod.DEBIT_CARD, "2026-02-10")
    billing.record_payment(c["tom1"].charge_id, c["tom1"].total_pence, PaymentMethod.BANK_TRANSFER, "2026-02-20")
    billing.record_payment(c["george"].charge_id, c["george"].total_pence, PaymentMethod.CASH, "2026-02-14")
    billing.record_payment(c["lena"].charge_id, c["lena"].total_pence, PaymentMethod.DEBIT_CARD, "2026-03-01")
    for payment_date in ("2026-03-03", "2026-04-03"):
        billing.record_payment(c["priya"].charge_id, c["priya"].minimum_next_payment(), PaymentMethod.DEBIT_CARD, payment_date)
    billing.record_payment(c["fatima"].charge_id, c["fatima"].minimum_next_payment(), PaymentMethod.CASH, "2026-03-02")
    # Tom's second plot and Sam's charge are left unpaid to show overdue balances.

    # ----- Announcements ----- #
    ann = system.announcements
    ann.publish(riverside.site_id, "Water off for pipe repair",
                "The main water trough will be switched off while a leaking pipe is replaced. Please fill butts beforehand.",
                AnnouncementCategory.MAINTENANCE, "2026-11-20", "2026-12-10")
    ann.publish(riverside.site_id, "Winter seed swap",
                "Bring spare seeds to swap with other members. Tea and cake in the tool store.",
                AnnouncementCategory.EVENT, "2026-11-25", "2026-12-14")
    ann.publish(oakfield.site_id, "Greenhouse closed for glazing",
                "The communal greenhouse is closed while cracked panes are replaced.",
                AnnouncementCategory.FACILITY_CLOSURE, "2026-11-28", "2026-12-20")
    ann.publish(hillcrest.site_id, "Welcome new members",
                "A warm welcome to our new plot holders. Site rules are pinned inside the gate.",
                AnnouncementCategory.GENERAL, "2026-07-01")
    ann.publish(oakfield.site_id, "Autumn bonfire (past)",
                "Thanks to everyone who helped with the autumn clear-up bonfire.",
                AnnouncementCategory.EVENT, "2026-10-01", "2026-10-31")

    return {
        "site_managers": len(members.list_site_managers()),
        "sites": len(sites.list_sites()),
        "plots": len(sites.list_plots()),
        "plot_holders": len(members.list_plot_holders()),
        "allocations": len(allocations.list_allocations()),
        "charges": len(billing.list_charges()),
        "payments": len(billing.payment_history()),
    }
