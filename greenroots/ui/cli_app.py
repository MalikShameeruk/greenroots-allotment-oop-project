"""Menu-driven console interface for the GreenRoots allotment system.

The console app only gathers input and displays results. Every business
rule lives in the service layer (``GreenRootsSystem``). Each handler asks
for *all* its input first and only then calls a service, so cancelling with
'!' part-way through never leaves half-finished changes.
"""

from greenroots.config import APP_TITLE, export_path
from greenroots.exceptions import NotFoundError
from greenroots.models.enums import (
    AnnouncementCategory,
    ConcessionReason,
    FacilityType,
    MembershipType,
    PaymentMethod,
    PlotStatus,
)
from greenroots.models.payment import InstalmentPlan, OneOffPlan
from greenroots.sample_data import load_sample_data
from greenroots.services.charge_calculator import ChargePolicy
from greenroots.services.system import GreenRootsSystem
from greenroots.ui.console_io import ConsoleIO
from greenroots.ui.menu import Menu, MenuItem
from greenroots.ui.text_reports import TextReports, describe_counts
from greenroots.utils.money import format_money


class ConsoleApp:
    """Builds the menu tree and implements each menu action."""

    def __init__(self, system: GreenRootsSystem, io: ConsoleIO | None = None):
        self.system = system
        self.io = io or ConsoleIO()
        self.text = TextReports(system)
        self.main_menu = self._build_menus()

    # ================================================================== #
    # Start-up
    # ================================================================== #
    def run(self, ask_date: bool = True, offer_sample_data: bool = True) -> None:
        self.io.heading(APP_TITLE)
        self.io.print("  All data is held in memory while the program runs.")
        self.io.print("  Use 'Import / export' to save or load a JSON copy if you need one.")
        self.io.print("  Tip: type ! at any prompt to cancel the current action.")
        if ask_date:
            self.system.set_today(self.io.ask_date("Today's date", self.system.today))
        if offer_sample_data and not self.system.store.sites:
            if self.io.confirm("Load sample data to explore the system?"):
                summary = load_sample_data(self.system)
                self.io.success(f"Sample data loaded: {describe_counts(summary)}.")
                self.io.info(f"Session date: {self.system.today}")
        self.main_menu.run()
        self.io.print("Goodbye from GreenRoots!")

    def _build_menus(self) -> Menu:
        io = self.io
        sites_menu = Menu(io, "SITES & FACILITIES", [
            MenuItem("List all sites", self.list_sites),
            MenuItem("View site details", self.view_site),
            MenuItem("Add a site", self.add_site),
            MenuItem("Update a site", self.update_site),
            MenuItem("Delete a site", self.delete_site),
            MenuItem("Assign / change site manager", self.assign_manager),
            MenuItem("Add a facility to a site", self.add_facility),
            MenuItem("Update a facility", self.update_facility),
            MenuItem("Remove a facility", self.remove_facility),
        ])
        plots_menu = Menu(io, "PLOTS", [
            MenuItem("List plots", self.list_plots),
            MenuItem("View plot details & history", self.view_plot),
            MenuItem("Add a plot", self.add_plot),
            MenuItem("Update a plot", self.update_plot),
            MenuItem("Remove a plot", self.remove_plot),
            MenuItem("Take a plot out of use (unavailable)", self.mark_plot_unavailable),
            MenuItem("Return a plot to use (available)", self.mark_plot_available),
        ])
        holders_menu = Menu(io, "PLOT HOLDERS", [
            MenuItem("List plot holders", self.list_holders),
            MenuItem("Search plot holders", self.search_holders),
            MenuItem("View plot holder details", self.view_holder),
            MenuItem("Register a plot holder", self.register_holder),
            MenuItem("Update contact details", self.update_holder),
            MenuItem("Change membership type", self.change_membership),
            MenuItem("Remove a plot holder", self.delete_holder),
            MenuItem("Export a member's personal data (GDPR)", self.export_personal_data),
            MenuItem("Anonymise a former member (GDPR)", self.anonymise_holder),
        ])
        managers_menu = Menu(io, "SITE MANAGERS", [
            MenuItem("List site managers", self.list_managers),
            MenuItem("Register a site manager", self.register_manager),
            MenuItem("Update a site manager", self.update_manager),
            MenuItem("Remove a site manager", self.delete_manager),
        ])
        allocations_menu = Menu(io, "PLOT ALLOCATIONS", [
            MenuItem("List active allocations", self.list_active_allocations),
            MenuItem("List all allocations (history)", self.list_all_allocations),
            MenuItem("Allocate a plot", self.allocate_plot),
            MenuItem("Move a member to a different plot", self.move_allocation),
            MenuItem("Transfer a plot to another member", self.transfer_allocation),
            MenuItem("Change an allocation start date", self.change_allocation_start),
            MenuItem("End an allocation (release plot)", self.end_allocation),
            MenuItem("Delete an allocation entered in error", self.delete_allocation),
        ])
        billing_menu = Menu(io, "MAINTENANCE CHARGES & PAYMENTS", [
            MenuItem("View charging rules", self.view_charging_rules),
            MenuItem("List charges", self.list_charges),
            MenuItem("View charge details & schedule", self.view_charge),
            MenuItem("Preview a charge (no changes)", self.preview_charge),
            MenuItem("Raise a charge for one allocation", self.generate_charge),
            MenuItem("Raise annual charges for all active allocations", self.generate_annual_charges),
            MenuItem("Change payment arrangement", self.change_payment_plan),
            MenuItem("Record a payment", self.record_payment),
            MenuItem("View / reprint a receipt", self.view_receipt),
            MenuItem("Payment history", self.payment_history),
            MenuItem("Cancel a charge raised in error", self.cancel_charge),
        ])
        announcements_menu = Menu(io, "ANNOUNCEMENTS", [
            MenuItem("Current announcements (all sites)", self.list_active_announcements),
            MenuItem("All announcements", self.list_all_announcements),
            MenuItem("Read an announcement", self.view_announcement),
            MenuItem("Publish an announcement", self.publish_announcement),
            MenuItem("Update an announcement", self.update_announcement),
            MenuItem("Delete an announcement", self.delete_announcement),
        ])
        reports_menu = Menu(io, "SITE MANAGEMENT REPORTS", [
            MenuItem("Organisation summary", self.show_dashboard),
            MenuItem("All sites at a glance", self.report_all_sites),
            MenuItem("Single site report", self.report_single_site),
            MenuItem("Occupied and available plots", self.report_plots),
            MenuItem("Plot holder directory & allocations", self.report_holder_directory),
            MenuItem("Plot holder statement (charges & payments)", self.view_holder),
            MenuItem("Outstanding balances", self.report_outstanding),
            MenuItem("Payment history", self.payment_history),
            MenuItem("Save occupancy chart (PNG)", self.save_chart),
            MenuItem("Overdue charges (who to chase)", self.report_overdue),
            MenuItem("Activity log (audit trail)", self.report_activity),
        ])
        data_menu = Menu(io, "IMPORT / EXPORT (user-initiated only)", [
            MenuItem("Export all data to JSON", self.export_json),
            MenuItem("Import all data from JSON (replaces current data)", self.import_json),
            MenuItem("Export plot holders to CSV", lambda: self._export_csv("plot_holders.csv", "export_plot_holders_csv")),
            MenuItem("Export plots to CSV", lambda: self._export_csv("plots.csv", "export_plots_csv")),
            MenuItem("Export outstanding balances to CSV", lambda: self._export_csv("outstanding_balances.csv", "export_outstanding_csv")),
            MenuItem("Export payment history to CSV", lambda: self._export_csv("payments.csv", "export_payments_csv")),
            MenuItem("Import new plot holders from CSV", self.import_holders_csv),
        ])
        settings_menu = Menu(io, "SETTINGS", [
            MenuItem("Change session date", self.change_session_date),
            MenuItem("Update charging rates", self.update_charging_rates),
            MenuItem("Load sample data", self.load_sample),
            MenuItem("Clear all data", self.clear_data),
        ])
        return Menu(io, "MAIN MENU", [
            MenuItem("Dashboard", self.show_dashboard),
            MenuItem("Sites & facilities", sites_menu.run),
            MenuItem("Plots", plots_menu.run),
            MenuItem("Plot holders", holders_menu.run),
            MenuItem("Site managers", managers_menu.run),
            MenuItem("Plot allocations", allocations_menu.run),
            MenuItem("Maintenance charges & payments", billing_menu.run),
            MenuItem("Announcements", announcements_menu.run),
            MenuItem("Reports", reports_menu.run),
            MenuItem("Import / export data", data_menu.run),
            MenuItem("Settings", settings_menu.run),
        ], exit_label="Exit")

    # ================================================================== #
    # Pickers: show a list, then ask for a valid identifier
    # ================================================================== #
    def _pick_site(self):
        sites = self.system.sites.list_sites()
        if not sites:
            raise NotFoundError("There are no sites yet. Add a site first.")
        self.io.table(["Site ID", "Name", "Location"], [[s.site_id, s.name, s.location] for s in sites])
        return self.io.ask_validated("Site ID", self.system.sites.get_site)

    def _pick_plot(self, site_id: str | None = None, status: PlotStatus | None = None):
        plots = self.system.sites.list_plots(site_id, status)
        if not plots:
            raise NotFoundError("No matching plots were found.")
        self.io.table(
            ["Plot ID", "Site", "No.", "Size m²", "Status"],
            [[p.plot_id, self.system.store.site_name(p.site_id), p.plot_number, f"{p.size_sqm:g}", p.status.label] for p in plots],
        )
        valid_ids = {p.plot_id for p in plots}

        def parse(text: str):
            plot = self.system.sites.get_plot(text)
            if plot.plot_id not in valid_ids:
                raise NotFoundError(f"{plot.plot_id} is not one of the plots listed.")
            return plot

        return self.io.ask_validated("Plot ID", parse)

    def _pick_holder(self):
        holders = self.system.members.list_plot_holders()
        if not holders:
            raise NotFoundError("There are no plot holders yet. Register one first.")
        self.io.table(
            ["Holder ID", "Name", "Membership", "Email"],
            [[h.person_id, h.full_name, h.membership_summary(), h.email] for h in holders],
        )
        return self.io.ask_validated("Plot holder ID", self.system.members.get_plot_holder)

    def _pick_manager(self):
        managers = self.system.members.list_site_managers()
        if not managers:
            raise NotFoundError("There are no site managers yet. Register one first.")
        self.io.table(["Manager ID", "Name", "Email"], [[m.person_id, m.full_name, m.email] for m in managers])
        return self.io.ask_validated("Site manager ID", self.system.members.get_site_manager)

    def _pick_allocation(self, active_only: bool = True):
        allocations = self.system.allocations.list_allocations(active_only=active_only)
        if not allocations:
            raise NotFoundError("There are no matching allocations.")
        self._allocation_table(allocations)
        return self.io.ask_validated("Allocation ID", self.system.allocations.get_allocation)

    def _pick_charge(self, outstanding_only: bool = False):
        charges = self.system.billing.outstanding_charges() if outstanding_only else self.system.billing.list_charges()
        if not charges:
            raise NotFoundError("There are no matching charges.")
        self._charge_table(charges)
        return self.io.ask_validated("Charge ID", self.system.billing.get_charge)

    def _pick_announcement(self):
        notices = self.system.announcements.list_announcements()
        if not notices:
            raise NotFoundError("There are no announcements yet.")
        self._announcement_table(notices)
        return self.io.ask_validated("Announcement ID", self.system.announcements.get)

    def _pick_facility(self, site):
        if not site.facilities:
            raise NotFoundError(f"{site.name} has no facilities.")
        self.io.table(["Facility ID", "Name", "Type"], [[f.facility_id, f.name, f.facility_type.label] for f in site.facilities])
        return self.io.ask_validated("Facility ID", site.get_facility)

    # ----- Shared tables ----- #
    def _allocation_table(self, allocations) -> None:
        self.io.table(
            ["Alloc ID", "Plot holder", "Site", "Plot", "Start", "End"],
            [
                [
                    a.allocation_id,
                    f"{a.plot_holder.full_name} ({a.plot_holder.person_id})",
                    self.system.store.site_name(a.site_id),
                    a.plot.plot_number,
                    a.start_date,
                    a.end_date or "Active",
                ]
                for a in allocations
            ],
        )

    def _charge_table(self, charges) -> None:
        self.io.print(self.text.charge_table(charges))

    def _announcement_table(self, notices) -> None:
        self.io.print(self.text.announcement_table(notices))

    # ================================================================== #
    # Dashboard
    # ================================================================== #
    def show_dashboard(self) -> None:
        self.io.print(self.text.organisation_summary())

    # ================================================================== #
    # Sites & facilities
    # ================================================================== #
    def list_sites(self) -> None:
        self.report_all_sites()

    def view_site(self) -> None:
        site = self._pick_site()
        self._print_site_report(site.site_id)

    def add_site(self) -> None:
        name = self.io.ask_text("Site name")
        location = self.io.ask_text("Location / address")
        description = self.io.ask_text("Description (optional)", required=False)
        manager = None
        if self.system.members.list_site_managers() and self.io.confirm("Assign a site manager now?"):
            manager = self._pick_manager()
        site = self.system.sites.create_site(name, location, description, manager.person_id if manager else None)
        self.io.success(f"Site created: {site}")

    def update_site(self) -> None:
        site = self._pick_site()
        name = self.io.ask_optional("New name", site.name)
        location = self.io.ask_optional("New location", site.location)
        description = self.io.ask_optional("New description", site.description or "-")
        self.system.sites.update_site(site.site_id, name, location, description)
        self.io.success(f"Site updated: {site}")

    def delete_site(self) -> None:
        site = self._pick_site()
        if self.io.confirm(f"Delete {site.name} and all of its plots, facilities and announcements?"):
            self.system.sites.delete_site(site.site_id)
            self.io.success(f"{site.name} was deleted.")

    def assign_manager(self) -> None:
        site = self._pick_site()
        current = site.manager.full_name if site.manager else "none"
        self.io.info(f"Current manager: {current}")
        if site.manager and self.io.confirm("Remove the current manager without a replacement?"):
            self.system.sites.assign_manager(site.site_id, None)
            self.io.success(f"{site.name} no longer has a manager.")
            return
        manager = self._pick_manager()
        self.system.sites.assign_manager(site.site_id, manager.person_id)
        self.io.success(f"{manager.full_name} now manages {site.name}.")

    def add_facility(self) -> None:
        site = self._pick_site()
        name = self.io.ask_text("Facility name")
        facility_type = self.io.ask_enum("Facility type", FacilityType)
        description = self.io.ask_text("Description (optional)", required=False)
        facility = self.system.sites.add_facility(site.site_id, name, facility_type, description)
        self.io.success(f"Added {facility} ({facility.facility_id}) to {site.name}.")

    def update_facility(self) -> None:
        site = self._pick_site()
        facility = self._pick_facility(site)
        name = self.io.ask_optional("New name", facility.name)
        facility_type = self.io.ask_enum("Facility type", FacilityType) if self.io.confirm("Change the type?") else None
        description = self.io.ask_optional("New description", facility.description or "-")
        self.system.sites.update_facility(facility.facility_id, name, facility_type, description)
        self.io.success(f"Facility updated: {facility}")

    def remove_facility(self) -> None:
        site = self._pick_site()
        facility = self._pick_facility(site)
        if self.io.confirm(f"Remove {facility.name}?"):
            self.system.sites.remove_facility(facility.facility_id)
            self.io.success(f"{facility.name} was removed.")

    # ================================================================== #
    # Plots
    # ================================================================== #
    def list_plots(self) -> None:
        site_id = None
        if self.io.confirm("Show plots for one site only?"):
            site_id = self._pick_site().site_id
        status = self.io.ask_choice("Status filter", [(None, "All statuses")] + [(s, s.label) for s in PlotStatus])
        self._print_plot_listing(site_id, status)

    def view_plot(self) -> None:
        plot = self._pick_plot()
        self.io.heading(f"PLOT {plot.plot_number} - {self.system.store.site_name(plot.site_id)}")
        self.io.key_values([
            ("Plot ID", plot.plot_id),
            ("Site", self.system.store.site_name(plot.site_id)),
            ("Size", f"{plot.size_sqm:g} m²"),
            ("Location", plot.location_description or "-"),
            ("Status", plot.status.label),
        ])
        history = self.system.allocations.history_for_plot(plot.plot_id)
        self.io.print("\n  Allocation history:")
        self._allocation_table(history)

    def add_plot(self) -> None:
        site = self._pick_site()
        number = self.io.ask_text("Plot number (e.g. A1)")
        size = self.io.ask_float("Size in square metres", 0, 1000)
        location = self.io.ask_text("Location within the site (optional)", required=False)
        plot = self.system.sites.add_plot(site.site_id, number, size, location)
        self.io.success(f"Added {plot} to {site.name}.")

    def update_plot(self) -> None:
        plot = self._pick_plot()
        number = self.io.ask_optional("New plot number", plot.plot_number)
        size_text = self.io.ask_optional("New size (m²)", f"{plot.size_sqm:g}")
        location = self.io.ask_optional("New location", plot.location_description or "-")
        self.system.sites.update_plot(plot.plot_id, number, size_text, location)
        self.io.success(f"Plot updated: {plot}")

    def remove_plot(self) -> None:
        plot = self._pick_plot()
        if self.io.confirm(f"Remove plot {plot.plot_number}?"):
            self.system.sites.remove_plot(plot.plot_id)
            self.io.success(f"Plot {plot.plot_number} was removed.")

    def mark_plot_unavailable(self) -> None:
        plot = self._pick_plot(status=PlotStatus.AVAILABLE)
        self.system.sites.set_plot_unavailable(plot.plot_id)
        self.io.success(f"Plot {plot.plot_number} is now unavailable.")

    def mark_plot_available(self) -> None:
        plot = self._pick_plot(status=PlotStatus.UNAVAILABLE)
        self.system.sites.set_plot_available(plot.plot_id)
        self.io.success(f"Plot {plot.plot_number} is now available for allocation.")

    # ================================================================== #
    # Plot holders
    # ================================================================== #
    def list_holders(self) -> None:
        self.report_holder_directory()

    def search_holders(self) -> None:
        term = self.io.ask_text("Search by name, email or ID")
        results = self.system.members.search_plot_holders(term)
        self.io.table(
            ["Holder ID", "Name", "Membership", "Email", "Phone"],
            [[h.person_id, h.full_name, h.membership_summary(), h.email, h.phone] for h in results],
        )

    def view_holder(self) -> None:
        holder = self._pick_holder()
        self.io.print(self.text.holder_statement(holder.person_id))

    def register_holder(self) -> None:
        first = self.io.ask_text("First name")
        last = self.io.ask_text("Last name")
        email = self.io.ask_text("Email")
        phone = self.io.ask_text("Phone")
        address = self.io.ask_text("Postal address")
        membership = self.io.ask_enum("Membership type", MembershipType)
        reason = None
        if membership is MembershipType.CONCESSIONARY:
            reason = self._ask_concession_reason()
        registered = self.io.ask_date("Registration date", self.system.today)
        holder = self.system.members.register_plot_holder(first, last, email, phone, address, membership, reason, registered)
        self.io.success(f"Registered {holder} as a {holder.membership_summary()} member.")

    def update_holder(self) -> None:
        holder = self._pick_holder()
        first = self.io.ask_optional("First name", holder.first_name)
        last = self.io.ask_optional("Last name", holder.last_name)
        email = self.io.ask_optional("Email", holder.email)
        phone = self.io.ask_optional("Phone", holder.phone)
        address = self.io.ask_optional("Address", holder.address)
        self.system.members.update_plot_holder(holder.person_id, first, last, email, phone, address)
        self.io.success(f"Details updated for {holder.person_id}.")

    def change_membership(self) -> None:
        holder = self._pick_holder()
        self.io.info(f"Current membership: {holder.membership_summary()}")
        membership = self.io.ask_enum("New membership type", MembershipType)
        reason = self._ask_concession_reason() if membership is MembershipType.CONCESSIONARY else None
        updated = self.system.members.change_membership(holder.person_id, membership, reason)
        self.io.success(f"{updated.full_name} is now a {updated.membership_summary()} member (applies to future charges).")

    def _ask_concession_reason(self) -> ConcessionReason:
        return self.io.ask_choice("Concession reason", [(r, r.label) for r in ConcessionReason.selectable()])

    def export_personal_data(self) -> None:
        holder = self._pick_holder()
        path = self.io.ask_text("File name", default=f"subject_access_{holder.person_id}.json")
        saved = self.system.data_exchange.export_subject_access(holder.person_id, export_path(path))
        self.io.success(f"All data held about {holder.person_id} saved to {saved}")
        self.io.info("Send it securely to the member only, then delete your copy.")

    def anonymise_holder(self) -> None:
        holder = self._pick_holder()
        self.io.info("Anonymising replaces names, contact details and any concession reason with placeholders.")
        self.io.info("Charges, payments and receipts are kept for the accounts, without the member's name.")
        if self.io.confirm(f"Anonymise {holder.full_name} ({holder.person_id})? This cannot be undone."):
            self.system.members.anonymise_plot_holder(holder.person_id)
            self.io.success(f"{holder.person_id} has been anonymised.")

    def delete_holder(self) -> None:
        holder = self._pick_holder()
        if self.io.confirm(f"Remove {holder.full_name}? Their personal details will be deleted."):
            self.system.members.delete_plot_holder(holder.person_id)
            self.io.success(f"{holder.full_name} was removed.")

    # ================================================================== #
    # Site managers
    # ================================================================== #
    def list_managers(self) -> None:
        managers = self.system.members.list_site_managers()
        self.io.table(
            ["Manager ID", "Name", "Email", "Phone", "Sites managed"],
            [
                [m.person_id, m.full_name, m.email, m.phone,
                 ", ".join(s.name for s in self.system.members.sites_managed_by(m.person_id)) or "-"]
                for m in managers
            ],
        )

    def register_manager(self) -> None:
        first = self.io.ask_text("First name")
        last = self.io.ask_text("Last name")
        email = self.io.ask_text("Email")
        phone = self.io.ask_text("Phone")
        manager = self.system.members.register_site_manager(first, last, email, phone)
        self.io.success(f"Registered site manager {manager}.")

    def update_manager(self) -> None:
        manager = self._pick_manager()
        first = self.io.ask_optional("First name", manager.first_name)
        last = self.io.ask_optional("Last name", manager.last_name)
        email = self.io.ask_optional("Email", manager.email)
        phone = self.io.ask_optional("Phone", manager.phone)
        self.system.members.update_site_manager(manager.person_id, first, last, email, phone)
        self.io.success(f"Details updated for {manager.person_id}.")

    def delete_manager(self) -> None:
        manager = self._pick_manager()
        if self.io.confirm(f"Remove {manager.full_name}?"):
            self.system.members.delete_site_manager(manager.person_id)
            self.io.success(f"{manager.full_name} was removed.")

    # ================================================================== #
    # Allocations
    # ================================================================== #
    def list_active_allocations(self) -> None:
        self._allocation_table(self.system.allocations.list_allocations(active_only=True))

    def list_all_allocations(self) -> None:
        self._allocation_table(self.system.allocations.list_allocations())

    def allocate_plot(self) -> None:
        holder = self._pick_holder()
        held = len(self.system.members.active_allocations_for(holder.person_id))
        self.io.info(f"{holder.full_name} holds {held} of a maximum {holder.max_plots()} plot(s).")
        self.io.print("\n  Available plots:")
        plot = self._pick_plot(status=PlotStatus.AVAILABLE)
        start = self.io.ask_date("Start date", self.system.today)
        allocation = self.system.allocations.allocate_plot(plot.plot_id, holder.person_id, start)
        self.io.success(f"Allocation {allocation.allocation_id} created: {allocation}")

    def move_allocation(self) -> None:
        allocation = self._pick_allocation()
        self.io.print("\n  Available plots:")
        plot = self._pick_plot(status=PlotStatus.AVAILABLE)
        self.system.allocations.move_to_plot(allocation.allocation_id, plot.plot_id)
        self.io.success(f"{allocation.plot_holder.full_name} moved to plot {plot.plot_number}.")

    def transfer_allocation(self) -> None:
        allocation = self._pick_allocation()
        self.io.print("\n  Transfer to:")
        holder = self._pick_holder()
        self.system.allocations.transfer_to_holder(allocation.allocation_id, holder.person_id)
        self.io.success(f"Plot {allocation.plot.plot_number} transferred to {holder.full_name}.")

    def change_allocation_start(self) -> None:
        allocation = self._pick_allocation(active_only=False)
        new_start = self.io.ask_date("New start date", allocation.start_date)
        self.system.allocations.change_start_date(allocation.allocation_id, new_start)
        self.io.success(f"Start date changed: {allocation}")

    def end_allocation(self) -> None:
        allocation = self._pick_allocation()
        end = self.io.ask_date("End date", self.system.today)
        if self.io.confirm(f"End {allocation.plot_holder.full_name}'s allocation of plot {allocation.plot.plot_number}?"):
            self.system.allocations.end_allocation(allocation.allocation_id, end)
            self.io.success(f"Allocation ended. Plot {allocation.plot.plot_number} is now available.")

    def delete_allocation(self) -> None:
        allocation = self._pick_allocation(active_only=False)
        if self.io.confirm(f"Permanently delete {allocation.allocation_id}?"):
            self.system.allocations.delete_allocation(allocation.allocation_id)
            self.io.success(f"{allocation.allocation_id} was deleted.")

    # ================================================================== #
    # Charges & payments
    # ================================================================== #
    def view_charging_rules(self) -> None:
        self.io.print(self.text.charging_rules())

    def list_charges(self) -> None:
        choice = self.io.ask_choice(
            "Which charges?",
            [("all", "All charges"), ("outstanding", "Outstanding only"), ("holder", "For one plot holder")],
        )
        if choice == "outstanding":
            charges = self.system.billing.outstanding_charges()
        elif choice == "holder":
            charges = self.system.billing.list_charges(holder_id=self._pick_holder().person_id)
        else:
            charges = self.system.billing.list_charges()
        self._charge_table(charges)

    def view_charge(self) -> None:
        charge = self._pick_charge()
        self.io.print(self.text.charge_details(charge.charge_id))

    def preview_charge(self) -> None:
        allocation = self._pick_allocation()
        year = self.io.ask_int("Charge year", 2000, 2100, self.system.today.year)
        lines = self.system.billing.preview_charge(allocation.allocation_id, year)
        self.io.heading(f"PREVIEW - {allocation.plot_holder.full_name}, plot {allocation.plot.plot_number}, {year}")
        for line in lines:
            self.io.print(f"  {line.description:<52}{format_money(line.amount_pence):>10}")
            if line.explanation:
                self.io.print(f"      ({line.explanation})")
        self.io.print(f"  {'TOTAL':<52}{format_money(sum(l.amount_pence for l in lines)):>10}")

    def _ask_payment_plan(self):
        arrangement = self.io.ask_choice(
            "Payment arrangement", [("one_off", "One-off payment"), ("instalments", "Monthly instalments")]
        )
        if arrangement == "instalments":
            count = self.io.ask_int(
                "Number of instalments", InstalmentPlan.MIN_INSTALMENTS, InstalmentPlan.MAX_INSTALMENTS, 4
            )
            return InstalmentPlan(count)
        return OneOffPlan()

    def generate_charge(self) -> None:
        allocation = self._pick_allocation(active_only=False)
        year = self.io.ask_int("Charge year", 2000, 2100, self.system.today.year)
        plan = self._ask_payment_plan()
        charge = self.system.billing.generate_charge(allocation.allocation_id, year, plan)
        self.io.success(f"Charge {charge.charge_id} raised.")
        self.io.print(self.text.charge_details(charge.charge_id))

    def generate_annual_charges(self) -> None:
        year = self.io.ask_int("Charge year", 2000, 2100, self.system.today.year)
        if not self.io.confirm(f"Raise {year} charges for every active allocation not yet charged?"):
            return
        created, skipped = self.system.billing.generate_annual_charges(year)
        self.io.success(f"{len(created)} charge(s) raised.")
        if created:
            self._charge_table(created)
        for message in skipped:
            self.io.info(f"Skipped {message}")

    def change_payment_plan(self) -> None:
        charge = self._pick_charge(outstanding_only=True)
        plan = self._ask_payment_plan()
        self.system.billing.change_payment_plan(charge.charge_id, plan)
        self.io.success(f"{charge.charge_id} will now be paid by: {plan.name()}.")

    def record_payment(self) -> None:
        charge = self._pick_charge(outstanding_only=True)
        upcoming = charge.next_instalment()
        self.io.key_values([
            ("Outstanding", format_money(charge.outstanding_pence)),
            ("Arrangement", charge.payment_plan.name()),
            ("Next instalment", f"#{upcoming.number} due {upcoming.due_date}" if upcoming else "-"),
            ("Minimum payment", format_money(charge.minimum_next_payment())),
        ])
        amount = self.io.ask_money("Amount to pay", charge.minimum_next_payment())
        method = self.io.ask_enum("Payment method", PaymentMethod)
        paid_on = self.io.ask_date("Payment date", self.system.today)
        if not self.io.confirm(f"Process a {method.label} payment of {format_money(amount)}?"):
            return
        payment, receipt = self.system.billing.record_payment(charge.charge_id, amount, method, paid_on)
        self.io.success(f"Payment {payment.payment_id} approved. Remaining balance: {format_money(charge.outstanding_pence)}")
        self.io.print(receipt.render())

    def view_receipt(self) -> None:
        receipts = self.system.billing.list_receipts()
        if not receipts:
            raise NotFoundError("No receipts have been issued yet.")
        self.io.table(
            ["Receipt No.", "Date", "Received from", "Amount", "Payment ID"],
            [[r.receipt_number, r.issue_date, r.plot_holder_id, format_money(r.amount_pence), r.payment_id] for r in receipts],
        )
        receipt = self.io.ask_validated("Receipt number", self.system.billing.get_receipt)
        self.io.print(receipt.render())

    def payment_history(self) -> None:
        holder_id = None
        if self.io.confirm("Show payments for one plot holder only?"):
            holder_id = self._pick_holder().person_id
        self.io.print(self.text.payment_history(holder_id))

    def cancel_charge(self) -> None:
        charge = self._pick_charge(outstanding_only=True)
        if self.io.confirm(f"Cancel {charge.charge_id}? This cannot be undone."):
            self.system.billing.cancel_charge(charge.charge_id)
            self.io.success(f"{charge.charge_id} was cancelled.")

    # ================================================================== #
    # Announcements
    # ================================================================== #
    def list_active_announcements(self) -> None:
        self._announcement_table(self.system.announcements.list_announcements(active_only=True))

    def list_all_announcements(self) -> None:
        site_id = self._pick_site().site_id if self.io.confirm("Show one site only?") else None
        self._announcement_table(self.system.announcements.list_announcements(site_id=site_id))

    def view_announcement(self) -> None:
        notice = self._pick_announcement()
        self.io.print(self.text.announcement_text(notice.announcement_id))

    def publish_announcement(self) -> None:
        site = self._pick_site()
        title = self.io.ask_text("Title")
        description = self.io.ask_text("Description")
        category = self.io.ask_enum("Category", AnnouncementCategory)
        published = self.io.ask_date("Publication date", self.system.today)
        expiry = self.io.ask_optional_date("Expiry date")
        notice = self.system.announcements.publish(site.site_id, title, description, category, published, expiry)
        self.io.success(f"Published {notice.announcement_id}: {notice}")

    def update_announcement(self) -> None:
        notice = self._pick_announcement()
        title = self.io.ask_optional("Title", notice.title)
        description = self.io.ask_optional("Description", notice.description)
        category = self.io.ask_enum("Category", AnnouncementCategory) if self.io.confirm("Change category?") else None
        expiry, clear_expiry = None, False
        if self.io.confirm("Change the expiry date?"):
            expiry = self.io.ask_optional_date("New expiry date")
            clear_expiry = expiry is None
        self.system.announcements.update(notice.announcement_id, title, description, category, None, expiry, clear_expiry)
        self.io.success(f"Updated {notice.announcement_id}: {notice}")

    def delete_announcement(self) -> None:
        notice = self._pick_announcement()
        if self.io.confirm(f"Delete '{notice.title}'?"):
            self.system.announcements.delete(notice.announcement_id)
            self.io.success("Announcement deleted.")

    # ================================================================== #
    # Reports
    # ================================================================== #
    def report_all_sites(self) -> None:
        self.io.print(self.text.all_sites())

    def report_single_site(self) -> None:
        self._print_site_report(self._pick_site().site_id)

    def _print_site_report(self, site_id: str) -> None:
        self.io.print(self.text.site_report(site_id))

    def _print_plot_listing(self, site_id, status) -> None:
        self.io.print(self.text.plot_table(site_id, status))

    def report_plots(self) -> None:
        self.io.print(self.text.occupied_and_available())

    def report_holder_directory(self) -> None:
        self.io.print(self.text.holder_directory())

    def report_outstanding(self) -> None:
        self.io.print(self.text.outstanding_balances())

    def report_overdue(self) -> None:
        self.io.print(self.text.overdue_charges())

    def report_activity(self) -> None:
        limit = self.io.ask_int("How many recent entries?", 1, 1000, 30)
        self.io.print(self.text.activity_log(limit))

    def save_chart(self) -> None:
        path = self.io.ask_text("File name", default="occupancy_chart.png")
        saved = self.system.reports.save_occupancy_chart(export_path(path))
        self.io.success(f"Chart saved to {saved}")

    # ================================================================== #
    # Import / export
    # ================================================================== #
    def export_json(self) -> None:
        path = self.io.ask_text("File name", default="greenroots_data.json")
        saved = self.system.data_exchange.export_json(export_path(path))
        self.io.success(f"All data exported to {saved}")

    def import_json(self) -> None:
        path = self.io.ask_text("File name", default="greenroots_data.json")
        if not self.io.confirm("This replaces ALL current in-memory data. Continue?"):
            return
        counts = self.system.data_exchange.import_json(export_path(path))
        self.io.success(f"Data imported: {describe_counts(counts)}.")

    def _export_csv(self, default_name: str, method_name: str) -> None:
        path = self.io.ask_text("File name", default=default_name)
        saved = getattr(self.system.data_exchange, method_name)(export_path(path))
        self.io.success(f"Exported to {saved}")

    def import_holders_csv(self) -> None:
        self.io.info("Columns: " + ", ".join(self.system.data_exchange.CSV_HOLDER_COLUMNS))
        path = self.io.ask_text("File name", default="new_plot_holders.csv")
        imported, errors = self.system.data_exchange.import_plot_holders_csv(export_path(path))
        self.io.success(f"{imported} plot holder(s) imported.")
        for message in errors:
            self.io.error(message)

    # ================================================================== #
    # Settings
    # ================================================================== #
    def change_session_date(self) -> None:
        new_date = self.io.ask_date("Session date", self.system.today)
        self.system.set_today(new_date)
        self.io.success(f"Session date is now {new_date}.")

    def update_charging_rates(self) -> None:
        policy = self.system.billing.policy
        self.view_charging_rules()
        self.io.info("New rates apply to charges raised from now on. Existing charges are not changed.")
        rent = self.io.ask_money("Rent per m²", policy.rent_per_sqm_pence)
        levy = self.io.ask_money("Levy per facility", policy.facility_levy_per_facility_pence, allow_zero=True)
        cap = self.io.ask_money("Levy cap", policy.facility_levy_cap_pence, allow_zero=True)
        admin = self.io.ask_money("Admin & insurance fee", policy.admin_fee_pence, allow_zero=True)
        terms = self.io.ask_int("Payment terms (days)", 1, 365, policy.payment_terms_days)
        self.system.billing.replace_policy(ChargePolicy(rent, levy, cap, admin, terms))
        self.io.success("Charging rates updated.")

    def load_sample(self) -> None:
        if self.system.store.sites or self.system.store.plot_holders:
            if not self.io.confirm("This clears the current data first. Continue?"):
                return
            self.system.clear_all_data()
        summary = load_sample_data(self.system)
        self.io.success(f"Sample data loaded: {describe_counts(summary)}.")
        self.io.info(f"Session date: {self.system.today}")

    def clear_data(self) -> None:
        if self.io.confirm("Delete ALL in-memory data? Export to JSON first if you need a copy."):
            self.system.clear_all_data()
            self.io.success("All data cleared.")
