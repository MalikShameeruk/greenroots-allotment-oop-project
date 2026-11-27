"""Tkinter graphical interface for the GreenRoots allotment system.

The GUI is a second "front end" on the same ``GreenRootsSystem`` used by the
console menu. It holds no business rules of its own. It gathers input in
dialogs, calls a service method, and shows any ``GreenRootsError`` in a
message box. This shows the separation between the presentation layer and
the service/domain layers.
"""

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from greenroots.config import APP_TITLE, EXPORT_DIR
from greenroots.exceptions import GreenRootsError, NotFoundError, ValidationError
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
from greenroots.ui.text_format import format_table
from greenroots.ui.theme import MAROON, ZINC_50, ZINC_100, apply_theme, button_style_for, style_text_widget
from greenroots.ui.text_reports import TextReports, describe_counts
from greenroots.utils.money import format_money, to_pence

NONE_OPTION = "(none)"
ONE_OFF_OPTION = "One-off payment"


def labels(enum_class) -> list[str]:
    return [member.label for member in enum_class]


def from_label(enum_class, label: str):
    for member in enum_class:
        if member.label == label:
            return member
    raise NotFoundError(f"Please choose a valid {enum_class.__name__}.")


def option_id(option: str) -> str | None:
    """Options look like 'PH-0001 - Amira Hassan'. Return the identifier part."""
    if not option or option == NONE_OPTION:
        return None
    return option.split(" - ")[0].strip()


# ====================================================================== #
# Reusable widgets
# ====================================================================== #
class Field:
    """Describes one input in a FormDialog."""

    def __init__(self, key: str, label: str, kind: str = "text", options: list[str] | None = None, default: str = ""):
        self.key = key
        self.label = label
        self.kind = kind  # "text", "choice" or "multiline"
        self.options = options or []
        self.default = default


class FormDialog(tk.Toplevel):
    """A modal form. ``on_submit(values)`` may raise GreenRootsError to keep the form open."""

    def __init__(self, parent, title: str, fields: list[Field], on_submit):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.configure(background=ZINC_100)
        self._on_submit = on_submit
        self._inputs: dict[str, tuple[str, object]] = {}

        body = ttk.Frame(self, padding=14)
        body.grid(row=0, column=0, sticky="nsew")
        first_widget = None
        for row, field in enumerate(fields):
            ttk.Label(body, text=field.label).grid(row=row, column=0, sticky="nw", padx=(0, 10), pady=4)
            if field.kind == "choice":
                variable = tk.StringVar(value=field.default or (field.options[0] if field.options else ""))
                widget = ttk.Combobox(body, textvariable=variable, values=field.options, state="readonly", width=44)
                self._inputs[field.key] = ("var", variable)
            elif field.kind == "multiline":
                widget = tk.Text(body, width=46, height=5, wrap="word", font=("TkDefaultFont", 10))
                style_text_widget(widget)
                widget.insert("1.0", field.default)
                self._inputs[field.key] = ("text", widget)
            else:
                variable = tk.StringVar(value=field.default)
                widget = ttk.Entry(body, textvariable=variable, width=47)
                self._inputs[field.key] = ("var", variable)
            widget.grid(row=row, column=1, sticky="ew", pady=4)
            first_widget = first_widget or widget

        buttons = ttk.Frame(body)
        buttons.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="Save", command=self._submit).pack(side="left", padx=4)
        ttk.Button(buttons, text="Cancel", style="Secondary.TButton", command=self.destroy).pack(side="left")
        self.bind("<Escape>", lambda _event: self.destroy())
        if first_widget is not None:
            first_widget.focus_set()
        self.grab_set()

    def values(self) -> dict[str, str]:
        result = {}
        for key, (kind, source) in self._inputs.items():
            result[key] = source.get("1.0", "end").strip() if kind == "text" else source.get().strip()
        return result

    def _submit(self) -> None:
        try:
            message = self._on_submit(self.values())
        except GreenRootsError as error:
            messagebox.showerror("Please check the details", str(error), parent=self)
            return
        parent = self.master
        self.destroy()
        if message:
            messagebox.showinfo("Done", message, parent=parent)


class TextView(ttk.Frame):
    """Read-only monospaced text with vertical AND horizontal scrollbars.

    Report tables are wider than the window, so lines are not wrapped; the
    horizontal scrollbar keeps every column reachable.
    """

    def __init__(self, parent, height: int = 20):
        super().__init__(parent)
        self.text = tk.Text(self, wrap="none", font=("Courier", 10), height=height, state="disabled")
        style_text_widget(self.text)
        vertical = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

    def set_text(self, content: str) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.text.configure(state="disabled")


class TextWindow(tk.Toplevel):
    """A read-only window for receipts, statements and charge details."""

    def __init__(self, parent, title: str, text: str):
        super().__init__(parent)
        self.title(title)
        self.geometry("900x560")
        self.configure(background=ZINC_100)
        viewer = TextView(self)
        viewer.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        viewer.set_text(text)
        ttk.Button(self, text="Close", style="Secondary.TButton", command=self.destroy).pack(pady=8)


class TablePanel(ttk.Frame):
    """A Treeview with a scrollbar and helpers to load rows and read the selection."""

    def __init__(self, parent, columns: list[tuple[str, int]], height: int = 14):
        super().__init__(parent)
        self.tree = ttk.Treeview(self, columns=[c for c, _ in columns], show="headings", height=height, selectmode="browse")
        for name, width in columns:
            self.tree.heading(name, text=name)
            self.tree.column(name, width=width, anchor="w", stretch=True)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.tree.tag_configure("odd", background=ZINC_50)
        self.tree.tag_configure("overdue", foreground=MAROON)

    def load(self, rows: list[list]) -> None:
        selected = self.selected_id()
        self.tree.delete(*self.tree.get_children())
        for index, row in enumerate(rows):
            values = [str(value) for value in row]
            tags = ["odd"] if index % 2 else []
            if any("OVERDUE" in value for value in values):
                tags.append("overdue")
            self.tree.insert("", "end", iid=str(row[0]), values=values, tags=tags)
        if selected and self.tree.exists(selected):
            self.tree.selection_set(selected)

    def selected_id(self) -> str | None:
        selection = self.tree.selection()
        return selection[0] if selection else None

    def require_selection(self, what: str) -> str:
        selected = self.selected_id()
        if not selected:
            article = "an" if what[0].lower() in "aeiou" else "a"
            raise NotFoundError(f"Please select {article} {what} in the list first.")
        return selected


# ====================================================================== #
# Tabs
# ====================================================================== #
class BaseTab(ttk.Frame):
    def __init__(self, notebook, app: "GreenRootsGUI", title: str):
        super().__init__(notebook, padding=10)
        self.app = app
        self.system = app.system
        notebook.add(self, text=title)

    def toolbar(self, parent, buttons: list[tuple[str, object]]) -> ttk.Frame:
        bar = ttk.Frame(parent)
        for text, command in buttons:
            ttk.Button(bar, text=text, style=button_style_for(text),
                       command=lambda c=command: self.app.run_action(c)).pack(side="left", padx=(0, 6))
        return bar

    def refresh(self) -> None:
        raise NotImplementedError

    # Option lists shared by several tabs.
    def site_options(self) -> list[str]:
        return [f"{s.site_id} - {s.name}" for s in self.system.sites.list_sites()]

    def manager_options(self) -> list[str]:
        return [NONE_OPTION] + [f"{m.person_id} - {m.full_name}" for m in self.system.members.list_site_managers()]

    def holder_options(self) -> list[str]:
        return [f"{h.person_id} - {h.full_name} ({h.membership_summary()})" for h in self.system.members.list_plot_holders()]

    def available_plot_options(self) -> list[str]:
        return [
            f"{p.plot_id} - {self.system.store.site_name(p.site_id)} plot {p.plot_number} ({p.size_sqm:g} m²)"
            for p in self.system.sites.list_plots(status=PlotStatus.AVAILABLE)
        ]


class DashboardTab(BaseTab):
    def __init__(self, notebook, app):
        super().__init__(notebook, app, "Dashboard")
        self.toolbar(self, [
            ("Refresh", self.refresh),
            ("All sites report", lambda: self.app.show_text("All sites", self.app.text.all_sites())),
            ("Save occupancy chart", self.save_chart),
        ]).pack(anchor="w", pady=(0, 8))
        self.output = TextView(self, height=30)
        self.output.pack(fill="both", expand=True)

    def refresh(self) -> None:
        self.output.set_text("\n\n".join([self.app.text.organisation_summary(), self.app.text.all_sites(),
                                           self.app.text.overdue_charges()]))

    def save_chart(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self, initialdir=EXPORT_DIR, initialfile="occupancy_chart.png", defaultextension=".png",
            filetypes=[("PNG image", "*.png")],
        )
        if path:
            saved = self.system.reports.save_occupancy_chart(path)
            messagebox.showinfo("Chart saved", f"Saved to {saved}", parent=self)


class SitesTab(BaseTab):
    def __init__(self, notebook, app):
        super().__init__(notebook, app, "Sites & Facilities")
        self.toolbar(self, [
            ("Add site", self.add_site), ("Edit site", self.edit_site), ("Delete site", self.delete_site),
            ("Site report", self.site_report),
        ]).pack(anchor="w", pady=(0, 6))
        self.sites = TablePanel(self, [("Site ID", 80), ("Name", 180), ("Location", 260), ("Manager", 140),
                                       ("Plots", 60), ("Occupied", 70), ("Occupancy", 80)], height=6)
        self.sites.pack(fill="both", expand=True)
        self.sites.tree.bind("<<TreeviewSelect>>", lambda _e: self.refresh_facilities())

        ttk.Label(self, text="Facilities at the selected site", style="Section.TLabel").pack(anchor="w", pady=(10, 4))
        self.toolbar(self, [("Add facility", self.add_facility), ("Edit facility", self.edit_facility),
                            ("Remove facility", self.remove_facility)]).pack(anchor="w", pady=(0, 6))
        self.facilities = TablePanel(self, [("Facility ID", 90), ("Name", 200), ("Type", 160), ("Description", 320)], height=4)
        self.facilities.pack(fill="both", expand=True)

    def refresh(self) -> None:
        self.sites.load([
            [r["site_id"], r["name"], self.system.sites.get_site(r["site_id"]).location, r["manager"], r["plots"],
             r["occupied"], f"{r['occupancy_rate']:.0f}%"]
            for r in self.system.reports.all_site_summaries()
        ])
        self.refresh_facilities()

    def refresh_facilities(self) -> None:
        site_id = self.sites.selected_id()
        rows = []
        if site_id and site_id in self.system.store.sites:
            rows = [[f.facility_id, f.name, f.facility_type.label, f.description or "-"]
                    for f in self.system.sites.get_site(site_id).facilities]
        self.facilities.load(rows)

    def _site_fields(self, site=None) -> list[Field]:
        manager = f"{site.manager.person_id} - {site.manager.full_name}" if site and site.manager else NONE_OPTION
        return [
            Field("name", "Site name", default=site.name if site else ""),
            Field("location", "Location / address", default=site.location if site else ""),
            Field("description", "Description", "multiline", default=site.description if site else ""),
            Field("manager", "Site manager", "choice", self.manager_options(), manager),
        ]

    def add_site(self) -> None:
        def save(v):
            site = self.system.sites.create_site(v["name"], v["location"], v["description"], option_id(v["manager"]))
            self.app.refresh_all()
            return f"Site {site.site_id} created."
        FormDialog(self, "Add site", self._site_fields(), save)

    def edit_site(self) -> None:
        site = self.system.sites.get_site(self.sites.require_selection("site"))

        def save(v):
            self.system.sites.update_site(site.site_id, v["name"], v["location"], v["description"])
            self.system.sites.assign_manager(site.site_id, option_id(v["manager"]))
            self.app.refresh_all()
            return f"{site.name} updated."
        FormDialog(self, f"Edit {site.name}", self._site_fields(site), save)

    def delete_site(self) -> None:
        site = self.system.sites.get_site(self.sites.require_selection("site"))
        if messagebox.askyesno("Delete site", f"Delete {site.name} with its plots, facilities and notices?", parent=self):
            self.system.sites.delete_site(site.site_id)

    def site_report(self) -> None:
        site_id = self.sites.require_selection("site")
        self.app.show_text("Site report", self.app.text.site_report(site_id))

    def add_facility(self) -> None:
        site = self.system.sites.get_site(self.sites.require_selection("site"))

        def save(v):
            facility = self.system.sites.add_facility(site.site_id, v["name"], from_label(FacilityType, v["type"]), v["description"])
            self.app.refresh_all()
            return f"{facility.name} added to {site.name}."
        FormDialog(self, f"Add facility to {site.name}", [
            Field("name", "Facility name"),
            Field("type", "Type", "choice", labels(FacilityType)),
            Field("description", "Description"),
        ], save)

    def edit_facility(self) -> None:
        facility_id = self.facilities.require_selection("facility")
        site = self.system.sites.get_site(self.sites.require_selection("site"))
        facility = site.get_facility(facility_id)

        def save(v):
            self.system.sites.update_facility(facility_id, v["name"], from_label(FacilityType, v["type"]), v["description"])
            self.app.refresh_all()
            return "Facility updated."
        FormDialog(self, "Edit facility", [
            Field("name", "Facility name", default=facility.name),
            Field("type", "Type", "choice", labels(FacilityType), facility.facility_type.label),
            Field("description", "Description", default=facility.description),
        ], save)

    def remove_facility(self) -> None:
        facility_id = self.facilities.require_selection("facility")
        if messagebox.askyesno("Remove facility", f"Remove facility {facility_id}?", parent=self):
            self.system.sites.remove_facility(facility_id)


class PlotsTab(BaseTab):
    def __init__(self, notebook, app):
        super().__init__(notebook, app, "Plots")
        filters = ttk.Frame(self)
        filters.pack(anchor="w", pady=(0, 6))
        ttk.Label(filters, text="Site:").pack(side="left")
        self.site_filter = ttk.Combobox(filters, state="readonly", width=34)
        self.site_filter.pack(side="left", padx=(4, 12))
        ttk.Label(filters, text="Status:").pack(side="left")
        self.status_filter = ttk.Combobox(filters, state="readonly", width=14, values=["All"] + labels(PlotStatus))
        self.status_filter.set("All")
        self.status_filter.pack(side="left", padx=4)
        for combo in (self.site_filter, self.status_filter):
            combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh())

        self.toolbar(self, [
            ("Add plot", self.add_plot), ("Edit plot", self.edit_plot), ("Remove plot", self.remove_plot),
            ("Mark unavailable", self.mark_unavailable), ("Mark available", self.mark_available),
            ("Plot history", self.history),
        ]).pack(anchor="w", pady=(0, 6))
        self.table = TablePanel(self, [("Plot ID", 85), ("Site", 170), ("No.", 50), ("Size m²", 70),
                                       ("Location", 220), ("Status", 95), ("Plot holder", 220)], height=20)
        self.table.pack(fill="both", expand=True)

    def refresh(self) -> None:
        options = ["All sites"] + self.site_options()
        self.site_filter.configure(values=options)
        if self.site_filter.get() not in options:
            self.site_filter.set("All sites")
        site_id = option_id(self.site_filter.get()) if self.site_filter.get() != "All sites" else None
        status = None if self.status_filter.get() == "All" else from_label(PlotStatus, self.status_filter.get())
        self.table.load([
            [r["plot_id"], r["site"], r["plot_number"], f"{r['size_sqm']:g}", r["location"] or "-", r["status"], r["holder"]]
            for r in self.system.reports.plot_listing(site_id, status)
        ])

    def add_plot(self) -> None:
        sites = self.site_options()
        if not sites:
            raise NotFoundError("Add a site before adding plots.")

        def save(v):
            plot = self.system.sites.add_plot(option_id(v["site"]), v["number"], v["size"], v["location"])
            self.app.refresh_all()
            return f"Plot {plot.plot_number} ({plot.plot_id}) added."
        FormDialog(self, "Add plot", [
            Field("site", "Site", "choice", sites),
            Field("number", "Plot number (e.g. A1)"),
            Field("size", "Size (m²)"),
            Field("location", "Location within site"),
        ], save)

    def edit_plot(self) -> None:
        plot = self.system.sites.get_plot(self.table.require_selection("plot"))

        def save(v):
            self.system.sites.update_plot(plot.plot_id, v["number"], v["size"], v["location"])
            self.app.refresh_all()
            return "Plot updated."
        FormDialog(self, f"Edit plot {plot.plot_number}", [
            Field("number", "Plot number", default=plot.plot_number),
            Field("size", "Size (m²)", default=f"{plot.size_sqm:g}"),
            Field("location", "Location within site", default=plot.location_description),
        ], save)

    def remove_plot(self) -> None:
        plot_id = self.table.require_selection("plot")
        if messagebox.askyesno("Remove plot", f"Remove plot {plot_id}?", parent=self):
            self.system.sites.remove_plot(plot_id)

    def mark_unavailable(self) -> None:
        self.system.sites.set_plot_unavailable(self.table.require_selection("plot"))

    def mark_available(self) -> None:
        self.system.sites.set_plot_available(self.table.require_selection("plot"))

    def history(self) -> None:
        plot = self.system.sites.get_plot(self.table.require_selection("plot"))
        rows = [[a.allocation_id, a.plot_holder.full_name, a.start_date, a.end_date or "Active"]
                for a in self.system.allocations.history_for_plot(plot.plot_id)]
        self.app.show_text(f"History of plot {plot.plot_number}",
                           f"Plot {plot.plot_number} ({plot.plot_id})\n\n" + format_table(["Alloc ID", "Holder", "Start", "End"], rows))


class PeopleTab(BaseTab):
    def __init__(self, notebook, app):
        super().__init__(notebook, app, "Plot Holders & Managers")
        ttk.Label(self, text="Plot holders", style="Section.TLabel").pack(anchor="w")
        self.toolbar(self, [
            ("Register", self.register_holder), ("Edit details", self.edit_holder),
            ("Change membership", self.change_membership), ("Remove", self.remove_holder),
            ("Statement", self.statement), ("Export personal data", self.export_personal_data),
            ("Anonymise", self.anonymise),
        ]).pack(anchor="w", pady=(4, 6))
        search_row = ttk.Frame(self)
        search_row.pack(anchor="w", pady=(0, 6))
        ttk.Label(search_row, text="Search name, email or ID:").pack(side="left")
        self.search_text = tk.StringVar()
        search_entry = ttk.Entry(search_row, textvariable=self.search_text, width=36)
        search_entry.pack(side="left", padx=6)
        search_entry.bind("<KeyRelease>", lambda _e: self.refresh())
        ttk.Button(search_row, text="Clear", style="Secondary.TButton",
                   command=lambda: (self.search_text.set(""), self.refresh())).pack(side="left")
        self.holders = TablePanel(self, [("Holder ID", 80), ("Name", 160), ("Membership", 200), ("Email", 230),
                                         ("Phone", 120), ("Plots held", 110)], height=8)
        self.holders.pack(fill="both", expand=True)

        ttk.Label(self, text="Site managers", style="Section.TLabel").pack(anchor="w", pady=(10, 0))
        self.toolbar(self, [("Register", self.register_manager), ("Edit details", self.edit_manager),
                            ("Remove", self.remove_manager)]).pack(anchor="w", pady=(4, 6))
        self.managers = TablePanel(self, [("Manager ID", 90), ("Name", 160), ("Email", 250), ("Phone", 120),
                                          ("Sites managed", 280)], height=3)
        self.managers.pack(fill="both", expand=True)

    def refresh(self) -> None:
        term = self.search_text.get().strip().lower()
        self.holders.load([[r["holder_id"], r["name"], r["membership"], r["email"], r["phone"], r["plots"]]
                           for r in self.system.reports.holder_directory()
                           if not term or term in f"{r['holder_id']} {r['name']} {r['email']}".lower()])
        self.managers.load([
            [m.person_id, m.full_name, m.email, m.phone,
             ", ".join(s.name for s in self.system.members.sites_managed_by(m.person_id)) or "-"]
            for m in self.system.members.list_site_managers()
        ])

    @staticmethod
    def _contact_fields(person=None) -> list[Field]:
        return [
            Field("first", "First name", default=person.first_name if person else ""),
            Field("last", "Last name", default=person.last_name if person else ""),
            Field("email", "Email", default=person.email if person else ""),
            Field("phone", "Phone", default=person.phone if person else ""),
        ]

    @staticmethod
    def _concession(value: str):
        return None if value in ("", NONE_OPTION) else from_label(ConcessionReason, value)

    def register_holder(self) -> None:
        def save(v):
            holder = self.system.members.register_plot_holder(
                v["first"], v["last"], v["email"], v["phone"], v["address"],
                from_label(MembershipType, v["membership"]), self._concession(v["reason"]), v["registered"],
            )
            self.app.refresh_all()
            return f"{holder.full_name} registered as {holder.person_id}."
        FormDialog(self, "Register plot holder", self._contact_fields() + [
            Field("address", "Postal address"),
            Field("membership", "Membership type", "choice", labels(MembershipType)),
            Field("reason", "Concession reason", "choice", [NONE_OPTION] + self._reason_labels()),
            Field("registered", "Registration date", default=str(self.system.today)),
        ], save)

    def edit_holder(self) -> None:
        holder = self.system.members.get_plot_holder(self.holders.require_selection("plot holder"))

        def save(v):
            self.system.members.update_plot_holder(holder.person_id, v["first"], v["last"], v["email"], v["phone"], v["address"])
            self.app.refresh_all()
            return "Details updated."
        FormDialog(self, f"Edit {holder.full_name}", self._contact_fields(holder) + [
            Field("address", "Postal address", default=holder.address)], save)

    def change_membership(self) -> None:
        holder = self.system.members.get_plot_holder(self.holders.require_selection("plot holder"))

        def save(v):
            updated = self.system.members.change_membership(
                holder.person_id, from_label(MembershipType, v["membership"]), self._concession(v["reason"]))
            self.app.refresh_all()
            return f"{updated.full_name} is now {updated.membership_summary()} (applies to future charges)."
        FormDialog(self, f"Membership for {holder.full_name}", [
            Field("membership", "Membership type", "choice", labels(MembershipType), holder.membership_type.label),
            Field("reason", "Concession reason", "choice", [NONE_OPTION] + self._reason_labels()),
        ], save)

    def remove_holder(self) -> None:
        holder = self.system.members.get_plot_holder(self.holders.require_selection("plot holder"))
        if messagebox.askyesno("Remove plot holder", f"Remove {holder.full_name} and delete their personal data?", parent=self):
            self.system.members.delete_plot_holder(holder.person_id)

    def statement(self) -> None:
        holder_id = self.holders.require_selection("plot holder")
        self.app.show_text("Plot holder statement", self.app.text.holder_statement(holder_id))

    @staticmethod
    def _reason_labels() -> list[str]:
        return [reason.label for reason in ConcessionReason.selectable()]

    def export_personal_data(self) -> None:
        holder_id = self.holders.require_selection("plot holder")
        path = filedialog.asksaveasfilename(parent=self, initialdir=EXPORT_DIR, defaultextension=".json",
                                            initialfile=f"subject_access_{holder_id}.json", filetypes=[("JSON", "*.json")])
        if path:
            saved = self.system.data_exchange.export_subject_access(holder_id, path)
            messagebox.showinfo("Personal data exported", f"Saved to {saved}\n\nSend it securely to the member only.",
                                parent=self)

    def anonymise(self) -> None:
        holder = self.system.members.get_plot_holder(self.holders.require_selection("plot holder"))
        question = (f"Anonymise {holder.full_name} ({holder.person_id})?\n\nNames, contact details and any concession "
                    "reason are replaced. Charges and payments are kept for the accounts. This cannot be undone.")
        if messagebox.askyesno("Anonymise former member", question, parent=self):
            self.system.members.anonymise_plot_holder(holder.person_id)

    def register_manager(self) -> None:
        def save(v):
            manager = self.system.members.register_site_manager(v["first"], v["last"], v["email"], v["phone"])
            self.app.refresh_all()
            return f"{manager.full_name} registered as {manager.person_id}."
        FormDialog(self, "Register site manager", self._contact_fields(), save)

    def edit_manager(self) -> None:
        manager = self.system.members.get_site_manager(self.managers.require_selection("site manager"))

        def save(v):
            self.system.members.update_site_manager(manager.person_id, v["first"], v["last"], v["email"], v["phone"])
            self.app.refresh_all()
            return "Details updated."
        FormDialog(self, f"Edit {manager.full_name}", self._contact_fields(manager), save)

    def remove_manager(self) -> None:
        manager = self.system.members.get_site_manager(self.managers.require_selection("site manager"))
        if messagebox.askyesno("Remove site manager", f"Remove {manager.full_name}?", parent=self):
            self.system.members.delete_site_manager(manager.person_id)


class AllocationsTab(BaseTab):
    def __init__(self, notebook, app):
        super().__init__(notebook, app, "Allocations")
        self.active_only = tk.BooleanVar(value=True)
        ttk.Checkbutton(self, text="Show active allocations only", variable=self.active_only,
                        command=self.refresh).pack(anchor="w")
        self.toolbar(self, [
            ("Allocate plot", self.allocate), ("Move to another plot", self.move), ("Transfer to member", self.transfer),
            ("Change start date", self.change_start), ("End allocation", self.end), ("Delete (error)", self.delete),
        ]).pack(anchor="w", pady=6)
        self.table = TablePanel(self, [("Alloc ID", 85), ("Plot holder", 200), ("Membership", 150), ("Site", 170),
                                       ("Plot", 60), ("Start", 95), ("End", 95)], height=20)
        self.table.pack(fill="both", expand=True)

    def refresh(self) -> None:
        self.table.load([
            [a.allocation_id, f"{a.plot_holder.full_name} ({a.plot_holder.person_id})", a.plot_holder.membership_summary(),
             self.system.store.site_name(a.site_id), a.plot.plot_number, a.start_date, a.end_date or "Active"]
            for a in self.system.allocations.list_allocations(active_only=self.active_only.get())
        ])

    def allocate(self) -> None:
        holders, plots = self.holder_options(), self.available_plot_options()
        if not holders or not plots:
            raise NotFoundError("You need at least one plot holder and one available plot.")

        def save(v):
            allocation = self.system.allocations.allocate_plot(option_id(v["plot"]), option_id(v["holder"]), v["start"])
            self.app.refresh_all()
            return f"{allocation.allocation_id} created: {allocation}"
        FormDialog(self, "Allocate a plot", [
            Field("holder", "Plot holder", "choice", holders),
            Field("plot", "Available plot", "choice", plots),
            Field("start", "Start date (YYYY-MM-DD)", default=str(self.system.today)),
        ], save)

    def move(self) -> None:
        allocation = self.system.allocations.get_allocation(self.table.require_selection("allocation"))

        def save(v):
            self.system.allocations.move_to_plot(allocation.allocation_id, option_id(v["plot"]))
            self.app.refresh_all()
            return f"Moved to plot {allocation.plot.plot_number}."
        FormDialog(self, "Move to another plot", [Field("plot", "New plot", "choice", self.available_plot_options())], save)

    def transfer(self) -> None:
        allocation = self.system.allocations.get_allocation(self.table.require_selection("allocation"))

        def save(v):
            self.system.allocations.transfer_to_holder(allocation.allocation_id, option_id(v["holder"]))
            self.app.refresh_all()
            return f"Plot {allocation.plot.plot_number} transferred to {allocation.plot_holder.full_name}."
        FormDialog(self, "Transfer plot", [Field("holder", "New plot holder", "choice", self.holder_options())], save)

    def change_start(self) -> None:
        allocation = self.system.allocations.get_allocation(self.table.require_selection("allocation"))

        def save(v):
            self.system.allocations.change_start_date(allocation.allocation_id, v["start"])
            self.app.refresh_all()
            return "Start date changed."
        FormDialog(self, "Change start date", [Field("start", "Start date (YYYY-MM-DD)", default=str(allocation.start_date))], save)

    def end(self) -> None:
        allocation = self.system.allocations.get_allocation(self.table.require_selection("allocation"))

        def save(v):
            self.system.allocations.end_allocation(allocation.allocation_id, v["end"])
            self.app.refresh_all()
            return f"Allocation ended. Plot {allocation.plot.plot_number} is available again."
        FormDialog(self, "End allocation", [Field("end", "End date (YYYY-MM-DD)", default=str(self.system.today))], save)

    def delete(self) -> None:
        allocation_id = self.table.require_selection("allocation")
        if messagebox.askyesno("Delete allocation", f"Permanently delete {allocation_id}?", parent=self):
            self.system.allocations.delete_allocation(allocation_id)


class BillingTab(BaseTab):
    def __init__(self, notebook, app):
        super().__init__(notebook, app, "Charges & Payments")
        self.outstanding_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(self, text="Show outstanding charges only", variable=self.outstanding_only,
                        command=self.refresh).pack(anchor="w")
        self.toolbar(self, [
            ("Raise charge", self.raise_charge), ("Raise annual charges", self.raise_annual),
            ("Change arrangement", self.change_plan), ("Record payment", self.record_payment),
            ("Charge details", self.details), ("Cancel charge", self.cancel),
        ]).pack(anchor="w", pady=(6, 4))
        self.toolbar(self, [
            ("Preview charge", self.preview), ("Receipts", self.receipts), ("Charging rules", self.rules),
            ("Edit rates", self.edit_rates),
        ]).pack(anchor="w", pady=(0, 6))
        self.table = TablePanel(self, [("Charge ID", 85), ("Year", 50), ("Plot holder", 160), ("Total", 80),
                                       ("Paid", 80), ("Outstanding", 90), ("Status", 160), ("Arrangement", 160)], height=18)
        self.table.pack(fill="both", expand=True)

    def refresh(self) -> None:
        charges = self.system.billing.outstanding_charges() if self.outstanding_only.get() else self.system.billing.list_charges()
        today = self.system.today
        self.table.load([
            [c.charge_id, c.charge_year, self.system.store.holder_name(c.plot_holder_id), format_money(c.total_pence),
             format_money(c.paid_pence), format_money(c.outstanding_pence),
             c.status.label + (" (OVERDUE)" if c.is_overdue(today) else ""), c.payment_plan.name()]
            for c in charges
        ])

    @staticmethod
    def _plan_options() -> list[str]:
        return [ONE_OFF_OPTION] + [f"{n} monthly instalments" for n in range(InstalmentPlan.MIN_INSTALMENTS, InstalmentPlan.MAX_INSTALMENTS + 1)]

    @staticmethod
    def _plan_from(option: str):
        return OneOffPlan() if option == ONE_OFF_OPTION else InstalmentPlan(int(option.split()[0]))

    def raise_charge(self) -> None:
        allocations = [f"{a.allocation_id} - {a.plot_holder.full_name}, plot {a.plot.plot_number}"
                       for a in self.system.allocations.list_allocations()]
        if not allocations:
            raise NotFoundError("There are no allocations to charge.")

        def save(v):
            year = int(v["year"]) if v["year"].isdigit() else 0
            charge = self.system.billing.generate_charge(option_id(v["allocation"]), year, self._plan_from(v["plan"]))
            self.app.refresh_all()
            self.app.show_text("New charge", self.app.text.charge_details(charge.charge_id))
            return None
        FormDialog(self, "Raise maintenance charge", [
            Field("allocation", "Allocation", "choice", allocations),
            Field("year", "Charge year", default=str(self.system.today.year)),
            Field("plan", "Payment arrangement", "choice", self._plan_options()),
        ], save)

    def raise_annual(self) -> None:
        def save(v):
            year = int(v["year"]) if v["year"].isdigit() else 0
            created, skipped = self.system.billing.generate_annual_charges(year)
            self.app.refresh_all()
            return f"{len(created)} charge(s) raised, {len(skipped)} allocation(s) skipped."
        FormDialog(self, "Raise annual charges", [Field("year", "Charge year", default=str(self.system.today.year))], save)

    def preview(self) -> None:
        allocations = [f"{a.allocation_id} - {a.plot_holder.full_name}, plot {a.plot.plot_number}"
                       for a in self.system.allocations.list_allocations()]
        if not allocations:
            raise NotFoundError("There are no allocations to preview.")

        def show(v):
            year = int(v["year"]) if v["year"].isdigit() else 0
            lines = self.system.billing.preview_charge(option_id(v["allocation"]), year)
            rows = [[line.description, format_money(line.amount_pence), line.explanation] for line in lines]
            total = format_money(sum(line.amount_pence for line in lines))
            self.app.show_text("Charge preview", "Preview only - nothing has been saved.\n\n"
                               + format_table(["Item", "Amount", "Why"], rows, max_width=70) + f"\n  TOTAL: {total}")
            return None
        FormDialog(self, "Preview a charge", [
            Field("allocation", "Allocation", "choice", allocations),
            Field("year", "Charge year", default=str(self.system.today.year)),
        ], show)

    def change_plan(self) -> None:
        charge = self.system.billing.get_charge(self.table.require_selection("charge"))

        def save(v):
            self.system.billing.change_payment_plan(charge.charge_id, self._plan_from(v["plan"]))
            self.app.refresh_all()
            return f"Arrangement is now: {charge.payment_plan.name()}."
        FormDialog(self, "Change payment arrangement", [
            Field("plan", "Payment arrangement", "choice", self._plan_options(), charge.payment_plan.name())], save)

    def record_payment(self) -> None:
        charge = self.system.billing.get_charge(self.table.require_selection("charge"))
        if charge.outstanding_pence <= 0:
            raise NotFoundError("This charge is already paid in full.")

        def save(v):
            _, receipt = self.system.billing.record_payment(
                charge.charge_id, to_pence(v["amount"]), from_label(PaymentMethod, v["method"]), v["date"])
            self.app.refresh_all()
            self.app.show_text("Receipt", receipt.render())
            return None
        FormDialog(self, f"Record payment for {charge.charge_id}", [
            Field("amount", f"Amount £ (min {format_money(charge.minimum_next_payment())}, "
                            f"owed {format_money(charge.outstanding_pence)})",
                  default=f"{charge.minimum_next_payment() / 100:.2f}"),
            Field("method", "Payment method", "choice", labels(PaymentMethod)),
            Field("date", "Payment date (YYYY-MM-DD)", default=str(self.system.today)),
        ], save)

    def details(self) -> None:
        charge_id = self.table.require_selection("charge")
        self.app.show_text("Charge details", self.app.text.charge_details(charge_id))

    def cancel(self) -> None:
        charge_id = self.table.require_selection("charge")
        if messagebox.askyesno("Cancel charge", f"Cancel {charge_id}? This cannot be undone.", parent=self):
            self.system.billing.cancel_charge(charge_id)

    def receipts(self) -> None:
        window = tk.Toplevel(self)
        window.title("Receipts")
        window.geometry("900x560")
        window.configure(background=ZINC_100)
        table = TablePanel(window, [("Receipt No.", 100), ("Date", 90), ("Plot holder", 90), ("Amount", 80),
                                    ("Payment", 90)], height=8)
        table.pack(fill="x", padx=8, pady=8)
        viewer = TextView(window)
        viewer.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        table.load([[r.receipt_number, r.issue_date, r.plot_holder_id, format_money(r.amount_pence), r.payment_id]
                    for r in self.system.billing.list_receipts()])

        def show(_event=None):
            number = table.selected_id()
            if number:
                viewer.set_text(self.system.billing.get_receipt(number).render())
        table.tree.bind("<<TreeviewSelect>>", show)

    def rules(self) -> None:
        self.app.show_text("Charging rules", self.app.text.charging_rules())

    def edit_rates(self) -> None:
        policy = self.system.billing.policy

        def save(v):
            terms = v["terms"]
            if not terms.isdigit():
                raise ValidationError("Payment terms must be a whole number of days.")
            self.system.billing.replace_policy(ChargePolicy(
                to_pence(v["rent"]), to_pence(v["levy"]), to_pence(v["cap"]), to_pence(v["admin"]), int(terms)))
            self.app.refresh_all()
            return "Rates updated. They apply to charges raised from now on."
        FormDialog(self, "Charging rates", [
            Field("rent", "Rent per m² (£)", default=f"{policy.rent_per_sqm_pence / 100:.2f}"),
            Field("levy", "Levy per facility (£)", default=f"{policy.facility_levy_per_facility_pence / 100:.2f}"),
            Field("cap", "Levy cap (£)", default=f"{policy.facility_levy_cap_pence / 100:.2f}"),
            Field("admin", "Admin & insurance fee (£)", default=f"{policy.admin_fee_pence / 100:.2f}"),
            Field("terms", "Payment terms (days)", default=str(policy.payment_terms_days)),
        ], save)


class AnnouncementsTab(BaseTab):
    def __init__(self, notebook, app):
        super().__init__(notebook, app, "Announcements")
        self.current_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(self, text="Show current announcements only", variable=self.current_only,
                        command=self.refresh).pack(anchor="w")
        self.toolbar(self, [("Publish", self.publish), ("Edit", self.edit), ("Delete", self.delete),
                            ("Read", self.read)]).pack(anchor="w", pady=6)
        self.table = TablePanel(self, [("Ann ID", 70), ("Site", 160), ("Published", 90), ("Expires", 90),
                                       ("Category", 130), ("Title", 300), ("Status", 80)], height=20)
        self.table.pack(fill="both", expand=True)

    def refresh(self) -> None:
        today = self.system.today
        self.table.load([
            [n.announcement_id, self.system.store.site_name(n.site_id), n.publication_date, n.expiry_date or "-",
             n.category.label, n.title,
             "Current" if n.is_active(today) else ("Scheduled" if today < n.publication_date else "Expired")]
            for n in self.system.announcements.list_announcements(active_only=self.current_only.get())
        ])

    def publish(self) -> None:
        sites = self.site_options()
        if not sites:
            raise NotFoundError("Add a site first.")

        def save(v):
            notice = self.system.announcements.publish(option_id(v["site"]), v["title"], v["description"],
                                                       from_label(AnnouncementCategory, v["category"]),
                                                       v["published"], v["expiry"] or None)
            self.app.refresh_all()
            return f"Published {notice.announcement_id}."
        FormDialog(self, "Publish announcement", [
            Field("site", "Site", "choice", sites),
            Field("title", "Title"),
            Field("description", "Description", "multiline"),
            Field("category", "Category", "choice", labels(AnnouncementCategory)),
            Field("published", "Publication date (YYYY-MM-DD)", default=str(self.system.today)),
            Field("expiry", "Expiry date (optional)"),
        ], save)

    def edit(self) -> None:
        notice = self.system.announcements.get(self.table.require_selection("announcement"))

        def save(v):
            self.system.announcements.update(notice.announcement_id, v["title"], v["description"],
                                             from_label(AnnouncementCategory, v["category"]), v["published"],
                                             v["expiry"] or None, clear_expiry=not v["expiry"])
            self.app.refresh_all()
            return "Announcement updated."
        FormDialog(self, "Edit announcement", [
            Field("title", "Title", default=notice.title),
            Field("description", "Description", "multiline", default=notice.description),
            Field("category", "Category", "choice", labels(AnnouncementCategory), notice.category.label),
            Field("published", "Publication date", default=str(notice.publication_date)),
            Field("expiry", "Expiry date (blank = none)", default=str(notice.expiry_date or "")),
        ], save)

    def delete(self) -> None:
        announcement_id = self.table.require_selection("announcement")
        if messagebox.askyesno("Delete announcement", f"Delete {announcement_id}?", parent=self):
            self.system.announcements.delete(announcement_id)

    def read(self) -> None:
        announcement_id = self.table.require_selection("announcement")
        self.app.show_text("Announcement", self.app.text.announcement_text(announcement_id))


class ReportsTab(BaseTab):
    def __init__(self, notebook, app):
        super().__init__(notebook, app, "Reports & Data")
        reports = [
            ("Organisation summary", lambda: self.app.text.organisation_summary()),
            ("All sites at a glance", lambda: self.app.text.all_sites()),
            ("Occupied & free plots", lambda: self.app.text.occupied_and_available()),
            ("Plot holder directory", lambda: self.app.text.holder_directory()),
            ("Outstanding balances", lambda: self.app.text.outstanding_balances()),
            ("Payment history", lambda: self.app.text.payment_history()),
            ("Overdue charges", lambda: self.app.text.overdue_charges()),
            ("Activity log (audit)", lambda: self.app.text.activity_log(100)),
            ("Charging rules", lambda: self.app.text.charging_rules()),
        ]
        report_box = ttk.LabelFrame(self, text="Reports", padding=6)
        report_box.pack(fill="x")
        for index, (title, builder) in enumerate(reports):
            ttk.Button(report_box, text=title, width=22,
                       command=lambda b=builder: self.app.run_action(lambda: self.show(b()))
                       ).grid(row=index // 5, column=index % 5, padx=3, pady=3, sticky="ew")

        exports = [
            ("Export all (JSON)", self.export_json),
            ("Import all (JSON)", self.import_json),
            ("Export holders (CSV)", lambda: self.export_csv("plot_holders.csv", "export_plot_holders_csv")),
            ("Export plots (CSV)", lambda: self.export_csv("plots.csv", "export_plots_csv")),
            ("Export balances (CSV)", lambda: self.export_csv("outstanding_balances.csv", "export_outstanding_csv")),
            ("Export payments (CSV)", lambda: self.export_csv("payments.csv", "export_payments_csv")),
            ("Import holders (CSV)", self.import_holders_csv),
        ]
        data_box = ttk.LabelFrame(self, text="Import / export (only when you choose)", padding=6)
        data_box.pack(fill="x", pady=(8, 8))
        for index, (title, command) in enumerate(exports):
            ttk.Button(data_box, text=title, width=22, command=lambda c=command: self.app.run_action(c)
                       ).grid(row=index // 5, column=index % 5, padx=3, pady=3, sticky="ew")

        self.output = TextView(self)
        self.output.pack(fill="both", expand=True)

    def refresh(self) -> None:
        pass  # reports are generated on demand

    def show(self, text: str) -> None:
        self.output.set_text(text)

    def export_json(self) -> None:
        path = filedialog.asksaveasfilename(parent=self, initialdir=EXPORT_DIR, initialfile="greenroots_data.json",
                                            defaultextension=".json", filetypes=[("JSON", "*.json")])
        if path:
            self.show(f"All data exported to {self.system.data_exchange.export_json(path)}")

    def import_json(self) -> None:
        path = filedialog.askopenfilename(parent=self, initialdir=EXPORT_DIR, filetypes=[("JSON", "*.json")])
        if path and messagebox.askyesno("Import", "Replace ALL current data with this file?", parent=self):
            counts = self.system.data_exchange.import_json(path)
            self.show(f"Imported: {describe_counts(counts)}.")

    def export_csv(self, default_name: str, method_name: str) -> None:
        path = filedialog.asksaveasfilename(parent=self, initialdir=EXPORT_DIR, initialfile=default_name,
                                            defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if path:
            self.show(f"Exported to {getattr(self.system.data_exchange, method_name)(path)}")

    def import_holders_csv(self) -> None:
        path = filedialog.askopenfilename(parent=self, initialdir=EXPORT_DIR, filetypes=[("CSV", "*.csv")])
        if path:
            imported, errors = self.system.data_exchange.import_plot_holders_csv(path)
            self.show(f"{imported} plot holder(s) imported.\n" + "\n".join(errors))


# ====================================================================== #
# Main window
# ====================================================================== #
class GreenRootsGUI:
    """The main application window."""

    def __init__(self, root: tk.Tk, system: GreenRootsSystem):
        self.root = root
        self.system = system
        self.text = TextReports(system)
        root.title(APP_TITLE)
        root.geometry("1180x720")
        root.minsize(980, 600)
        apply_theme(root)

        header = ttk.Frame(root, padding=(14, 10), style="Header.TFrame")
        header.pack(fill="x")
        ttk.Label(header, text="GreenRoots Community Association", style="Header.TLabel").pack(side="left")
        ttk.Button(header, text="Clear data", style="Danger.TButton",
                   command=lambda: self.run_action(self.clear_data)).pack(side="right", padx=4)
        ttk.Button(header, text="Load sample data", style="Header.TButton",
                   command=lambda: self.run_action(self.load_sample)).pack(side="right", padx=4)
        ttk.Button(header, text="Change date", style="Header.TButton",
                   command=lambda: self.run_action(self.change_date)).pack(side="right", padx=4)
        self.date_label = ttk.Label(header, text="", style="HeaderInfo.TLabel")
        self.date_label.pack(side="right", padx=12)

        self.status = ttk.Label(root, text="All data is held in memory. Use Reports & Data to export a copy.",
                                style="Status.TLabel", anchor="w")
        self.status.pack(fill="x", side="bottom")

        notebook = ttk.Notebook(root)
        notebook.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.tabs: list[BaseTab] = [
            DashboardTab(notebook, self),
            SitesTab(notebook, self),
            PlotsTab(notebook, self),
            PeopleTab(notebook, self),
            AllocationsTab(notebook, self),
            BillingTab(notebook, self),
            AnnouncementsTab(notebook, self),
            ReportsTab(notebook, self),
        ]
        self.refresh_all()

    def run_action(self, action) -> None:
        """Run a UI action, showing business-rule errors instead of crashing."""
        try:
            action()
        except GreenRootsError as error:
            messagebox.showerror("Not possible", str(error), parent=self.root)
        except Exception as error:  # last-resort guard
            messagebox.showerror("Unexpected problem", f"{error.__class__.__name__}: {error}", parent=self.root)
        self.refresh_all()

    def refresh_all(self) -> None:
        self.date_label.configure(text=f"Session date: {self.system.today}")
        for tab in self.tabs:
            tab.refresh()

    def show_text(self, title: str, text: str) -> None:
        TextWindow(self.root, title, text)

    def change_date(self) -> None:
        def save(v):
            self.system.set_today(v["date"])
            self.refresh_all()
            return f"Session date is now {self.system.today}."
        FormDialog(self.root, "Session date", [Field("date", "Today's date (YYYY-MM-DD)", default=str(self.system.today))], save)

    def load_sample(self) -> None:
        if self.system.store.sites or self.system.store.plot_holders:
            if not messagebox.askyesno("Load sample data", "This clears the current data first. Continue?", parent=self.root):
                return
            self.system.clear_all_data()
        summary = load_sample_data(self.system)
        messagebox.showinfo("Sample data", f"Loaded {describe_counts(summary)}.\nSession date: {self.system.today}",
                            parent=self.root)

    def clear_data(self) -> None:
        if messagebox.askyesno("Clear data", "Delete ALL in-memory data?", parent=self.root):
            self.system.clear_all_data()


def run_gui(load_sample: bool = True) -> None:
    root = tk.Tk()
    system = GreenRootsSystem()
    if load_sample:
        load_sample_data(system)
    GreenRootsGUI(root, system)
    root.mainloop()
