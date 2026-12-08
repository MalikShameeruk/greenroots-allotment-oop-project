"""Tkinter graphical interface for the GreenRoots allotment system.

The GUI is a second "front end" on the same ``GreenRootsSystem`` used by the
console menu. It holds no business rules of its own: it gathers input in
small forms, calls a service method, and shows any ``GreenRootsError`` in a
message window. This keeps the presentation layer separate from the
service and domain layers.

Layout: a maroon menu on the left side and one page at a time on the right.
Colours: maroon and light green only, so the screens look calm and simple.
"""

import tkinter as tk
from tkinter import filedialog, ttk
from tkinter import font as tkfont

from greenroots.config import EXPORT_DIR, OWNER_NAME
from greenroots.exceptions import GreenRootsError, NotFoundError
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
from greenroots.services.system import GreenRootsSystem
from greenroots.ui.text_reports import TextReports, describe_counts
from greenroots.utils.money import format_money, to_pence

# ---------------------------------------------------------------------- #
# Colours: maroon and light green only
# ---------------------------------------------------------------------- #
MAROON = "#7B1E2B"
MAROON_DARK = "#5C1520"
GREEN_BG = "#EEF6E8"      # page background
GREEN = "#D3EAC4"         # selected rows, active menu item
GREEN_DARK = "#A9CF92"    # borders and scroll bars
WHITE = "#FFFFFF"
TEXT = "#2E2E2E"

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
    """Options look like 'PH-0001 - Ali Khan'. Return the ID part."""
    if not option or option == NONE_OPTION:
        return None
    return option.split(" - ")[0].strip()


def font(size: int = 10, bold: bool = False) -> tuple:
    """The normal screen font in another size (call after the window exists)."""
    family = tkfont.nametofont("TkDefaultFont").actual("family")
    return (family, size, "bold") if bold else (family, size)


def center_window(window, width: int | None = None, height: int | None = None) -> None:
    """Place a window in the middle of the window that opened it (or of the screen)."""
    window.update_idletasks()
    w = width or window.winfo_reqwidth()
    h = height or window.winfo_reqheight()
    owner = window.master.winfo_toplevel() if window.master is not None else None
    screen_w, screen_h = window.winfo_screenwidth(), window.winfo_screenheight()
    if owner is not None and owner is not window and owner.winfo_viewable():
        x = owner.winfo_rootx() + (owner.winfo_width() - w) // 2
        y = owner.winfo_rooty() + (owner.winfo_height() - h) // 2
    else:
        x, y = (screen_w - w) // 2, (screen_h - h) // 2
    x = max(0, min(x, screen_w - w))
    y = max(0, min(y, screen_h - h))
    window.geometry(f"{w}x{h}+{x}+{y}" if width else f"+{x}+{y}")


# ====================================================================== #
# Small windows: messages and forms (styled, so no blue system icons)
# ====================================================================== #
class Popup(tk.Toplevel):
    """A simple message window. kind is 'info', 'error' or 'question'."""

    def __init__(self, parent, title: str, message: str, kind: str = "info"):
        super().__init__(parent, background=WHITE)
        self.withdraw()  # build it first, then show it in the middle
        self.title(title)
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.answer = False

        strip = tk.Frame(self, background=MAROON)
        strip.pack(fill="x")
        heading = {"error": "Sorry, this is not possible", "question": "Please confirm"}.get(kind, title)
        tk.Label(strip, text=heading, background=MAROON, foreground=WHITE, font=font(11, True),
                 padx=16, pady=8).pack(anchor="w")
        tk.Label(self, text=message, background=WHITE, foreground=TEXT, font=font(10), justify="left",
                 wraplength=420, padx=18, pady=16).pack(anchor="w")

        buttons = tk.Frame(self, background=WHITE)
        buttons.pack(anchor="e", padx=14, pady=(0, 12))
        if kind == "question":
            ttk.Button(buttons, text="Yes", style="Maroon.TButton", command=self._yes).pack(side="left", padx=4)
            ttk.Button(buttons, text="No", style="Light.TButton", command=self.destroy).pack(side="left")
        else:
            ttk.Button(buttons, text="OK", style="Maroon.TButton", command=self.destroy).pack(side="left")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self._yes() if kind == "question" else self.destroy())
        center_window(self)
        self.deiconify()
        self.grab_set()
        self.focus_set()

    def _yes(self) -> None:
        self.answer = True
        self.destroy()


def show_info(parent, title: str, message: str) -> None:
    parent.wait_window(Popup(parent, title, message))


def show_error(parent, message: str) -> None:
    parent.wait_window(Popup(parent, "Error", message, "error"))


def ask_yes_no(parent, message: str) -> bool:
    popup = Popup(parent, "Please confirm", message, "question")
    parent.wait_window(popup)
    return popup.answer


class Field:
    """Describes one input in a FormDialog."""

    def __init__(self, key: str, label: str, kind: str = "text", options: list[str] | None = None, default: str = ""):
        self.key = key
        self.label = label
        self.kind = kind  # "text", "choice" or "multiline"
        self.options = options or []
        self.default = default


class FormDialog(tk.Toplevel):
    """A small form. ``on_submit(values)`` may raise GreenRootsError to keep the form open."""

    def __init__(self, parent, title: str, fields: list[Field], on_submit):
        super().__init__(parent, background=GREEN_BG)
        self.withdraw()  # build it first, then show it in the middle
        self.title(title)
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self._on_submit = on_submit
        self._inputs: dict[str, tuple[str, object]] = {}

        tk.Label(self, text=title, background=MAROON, foreground=WHITE, font=font(12, True),
                 anchor="w", padx=16, pady=8).pack(fill="x")
        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        first_widget = None
        for row, field in enumerate(fields):
            ttk.Label(body, text=field.label).grid(row=row, column=0, sticky="nw", padx=(0, 12), pady=5)
            if field.kind == "choice":
                variable = tk.StringVar(value=field.default or (field.options[0] if field.options else ""))
                widget = ttk.Combobox(body, textvariable=variable, values=field.options, state="readonly", width=40)
                self._inputs[field.key] = ("var", variable)
            elif field.kind == "multiline":
                widget = tk.Text(body, width=42, height=4, wrap="word", font=font(10), relief="solid", borderwidth=1,
                                 background=WHITE, foreground=TEXT, selectbackground=GREEN, selectforeground=TEXT,
                                 insertbackground=MAROON, highlightthickness=0)
                widget.insert("1.0", field.default)
                self._inputs[field.key] = ("text", widget)
            else:
                variable = tk.StringVar(value=field.default)
                widget = ttk.Entry(body, textvariable=variable, width=43)
                self._inputs[field.key] = ("var", variable)
            widget.grid(row=row, column=1, sticky="ew", pady=5)
            first_widget = first_widget or widget

        buttons = ttk.Frame(body)
        buttons.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(buttons, text="Save", style="Maroon.TButton", command=self._submit).pack(side="left", padx=4)
        ttk.Button(buttons, text="Cancel", style="Light.TButton", command=self.destroy).pack(side="left")
        self.bind("<Escape>", lambda _event: self.destroy())
        center_window(self)
        self.deiconify()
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
            show_error(self, str(error))
            return
        parent = self.master
        self.destroy()
        if message:
            show_info(parent, "Done", message)


class TextWindow(tk.Toplevel):
    """A read-only window for receipts, statements, reports and charge details."""

    def __init__(self, parent, title: str, text: str):
        super().__init__(parent, background=GREEN_BG)
        self.title(title)
        center_window(self, 860, 540)
        tk.Label(self, text=title, background=MAROON, foreground=WHITE, font=font(12, True),
                 anchor="w", padx=16, pady=8).pack(fill="x")
        viewer = TextBox(self)
        viewer.pack(fill="both", expand=True, padx=12, pady=12)
        viewer.show(text)
        ttk.Button(self, text="Close", style="Maroon.TButton", command=self.destroy).pack(pady=(0, 12))


class TextBox(ttk.Frame):
    """A white read-only text area with scroll bars, for reports and receipts.

    Lines are not wrapped (report tables are wide), so there is a horizontal scroll bar too.
    """

    def __init__(self, parent):
        super().__init__(parent)
        self.text = tk.Text(self, wrap="none", font=("Courier New", 10), background=WHITE, foreground=TEXT,
                            selectbackground=GREEN, selectforeground=TEXT, relief="flat", padx=10, pady=8,
                            highlightthickness=1, highlightbackground=GREEN_DARK, highlightcolor=MAROON,
                            state="disabled")
        down = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        across = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=down.set, xscrollcommand=across.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

    def show(self, content: str) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.text.configure(state="disabled")


class Table(ttk.Frame):
    """A Treeview with a scroll bar and helpers to load rows and read the selection."""

    def __init__(self, parent, columns: list[tuple[str, int]], height: int = 10):
        super().__init__(parent)
        self.tree = ttk.Treeview(self, columns=[c for c, _ in columns], show="headings", height=height,
                                 selectmode="browse")
        for name, width in columns:
            self.tree.heading(name, text=name)
            self.tree.column(name, width=width, anchor="w", stretch=True)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def load(self, rows: list[list]) -> None:
        selected = self.selected_id()
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            self.tree.insert("", "end", iid=str(row[0]), values=[str(value) for value in row])
        if selected and self.tree.exists(selected):
            self.tree.selection_set(selected)

    def selected_id(self) -> str | None:
        selection = self.tree.selection()
        return selection[0] if selection else None

    def require_selection(self, what: str) -> str:
        selected = self.selected_id()
        if not selected:
            raise NotFoundError(f"Please click a {what} in the list first.")
        return selected


# ====================================================================== #
# Pages (one for each item in the side menu)
# ====================================================================== #
class Page(ttk.Frame):
    """Base class for every page: a title, buttons and a refresh method."""

    title = ""
    hint = ""

    def __init__(self, parent, app: "GreenRootsGUI"):
        super().__init__(parent, padding=(22, 18))
        self.app = app
        self.system = app.system
        ttk.Label(self, text=self.title, style="Title.TLabel").pack(anchor="w")
        if self.hint:
            ttk.Label(self, text=self.hint, style="Hint.TLabel").pack(anchor="w", pady=(2, 12))

    def buttons(self, parent, items: list[tuple[str, object]]) -> ttk.Frame:
        bar = ttk.Frame(parent)
        for text, command in items:
            ttk.Button(bar, text=text, style="Maroon.TButton",
                       command=lambda c=command: self.app.run_action(c)).pack(side="left", padx=(0, 8))
        return bar

    def section(self, text: str) -> None:
        ttk.Label(self, text=text, style="Section.TLabel").pack(anchor="w", pady=(14, 6))

    def refresh(self) -> None:
        raise NotImplementedError

    # Option lists used by several pages.
    def site_options(self) -> list[str]:
        return [f"{s.site_id} - {s.name}" for s in self.system.sites.list_sites()]

    def manager_options(self) -> list[str]:
        return [NONE_OPTION] + [f"{m.person_id} - {m.full_name}" for m in self.system.members.list_site_managers()]

    def holder_options(self) -> list[str]:
        return [f"{h.person_id} - {h.full_name} ({h.membership_summary()})" for h in self.system.members.list_plot_holders()]

    def free_plot_options(self) -> list[str]:
        return [
            f"{p.plot_id} - {self.system.store.site_name(p.site_id)}, plot {p.plot_number} ({p.size_sqm:g} m²)"
            for p in self.system.sites.list_plots(status=PlotStatus.AVAILABLE)
        ]


class HomePage(Page):
    title = "Home"
    hint = "A quick look at all allotment sites."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.cards_row = ttk.Frame(self)
        self.cards_row.pack(fill="x")
        self.cards: dict[str, ttk.Label] = {}
        for key, caption in (("sites", "Sites"), ("plots", "Plots"), ("free", "Free plots"),
                             ("members", "Members"), ("owed", "Money owed")):
            card = tk.Frame(self.cards_row, background=WHITE, highlightthickness=1, highlightbackground=GREEN_DARK)
            card.pack(side="left", padx=(0, 12), ipadx=18, ipady=8)
            number = tk.Label(card, text="0", background=WHITE, foreground=MAROON, font=font(20, True))
            number.pack(anchor="w", padx=12, pady=(6, 0))
            tk.Label(card, text=caption, background=WHITE, foreground=TEXT, font=font(10)).pack(anchor="w", padx=12)
            self.cards[key] = number

        self.section("Sites")
        self.sites = Table(self, [("Site ID", 80), ("Site", 190), ("Manager", 150), ("Plots", 60),
                                  ("Taken", 60), ("Free", 60), ("Money owed", 100)], height=4)
        self.sites.pack(fill="x")
        self.section("Current notices")
        self.notices = Table(self, [("ID", 70), ("Site", 190), ("Title", 300), ("Until", 100)], height=4)
        self.notices.pack(fill="x")

    def refresh(self) -> None:
        summary = self.system.reports.system_summary()
        self.cards["sites"].configure(text=summary["sites"])
        self.cards["plots"].configure(text=summary["plots"])
        self.cards["free"].configure(text=summary["available"])
        self.cards["members"].configure(text=summary["plot_holders"])
        self.cards["owed"].configure(text=format_money(summary["total_outstanding_pence"]))
        self.sites.load([[r["site_id"], r["name"], r["manager"], r["plots"], r["occupied"], r["available"],
                          format_money(r["total_outstanding_pence"])] for r in self.system.reports.all_site_summaries()])
        self.notices.load([[n.announcement_id, self.system.store.site_name(n.site_id), n.title, n.expiry_date or "-"]
                           for n in self.system.announcements.list_announcements(active_only=True)])


class SitesPage(Page):
    title = "Sites"
    hint = "Click a site to see its facilities."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.buttons(self, [("Add site", self.add_site), ("Edit", self.edit_site), ("Remove", self.delete_site),
                            ("Site report", self.site_report)]).pack(anchor="w", pady=(0, 8))
        self.sites = Table(self, [("Site ID", 80), ("Name", 180), ("Address", 260), ("Manager", 150),
                                  ("Plots", 60), ("Taken", 60)], height=6)
        self.sites.pack(fill="both", expand=True)
        self.sites.tree.bind("<<TreeviewSelect>>", lambda _e: self.refresh_facilities())

        self.section("Facilities at this site")
        self.buttons(self, [("Add facility", self.add_facility), ("Remove facility", self.remove_facility)]
                     ).pack(anchor="w", pady=(0, 8))
        self.facilities = Table(self, [("ID", 90), ("Name", 200), ("Type", 170), ("Notes", 300)], height=4)
        self.facilities.pack(fill="both", expand=True)

    def refresh(self) -> None:
        self.sites.load([
            [r["site_id"], r["name"], r["location"], r["manager"], r["plots"], r["occupied"]]
            for r in self.system.reports.all_site_summaries()
        ])
        if not self.sites.selected_id() and self.sites.tree.get_children():
            self.sites.tree.selection_set(self.sites.tree.get_children()[0])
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
            Field("location", "Address", default=site.location if site else ""),
            Field("description", "Notes", "multiline", default=site.description if site else ""),
            Field("manager", "Site manager", "choice", self.manager_options(), manager),
        ]

    def add_site(self) -> None:
        def save(v):
            site = self.system.sites.create_site(v["name"], v["location"], v["description"], option_id(v["manager"]))
            self.app.refresh_all()
            return f"Site {site.name} ({site.site_id}) added."
        FormDialog(self, "Add site", self._site_fields(), save)

    def edit_site(self) -> None:
        site = self.system.sites.get_site(self.sites.require_selection("site"))

        def save(v):
            self.system.sites.update_site(site.site_id, v["name"], v["location"], v["description"])
            self.system.sites.assign_manager(site.site_id, option_id(v["manager"]))
            self.app.refresh_all()
            return f"{site.name} saved."
        FormDialog(self, f"Edit {site.name}", self._site_fields(site), save)

    def delete_site(self) -> None:
        site = self.system.sites.get_site(self.sites.require_selection("site"))
        if ask_yes_no(self, f"Remove {site.name} with its plots, facilities and notices?"):
            self.system.sites.delete_site(site.site_id)

    def site_report(self) -> None:
        site_id = self.sites.require_selection("site")
        self.app.show_text("Site report", self.app.text.site_report(site_id))

    def add_facility(self) -> None:
        site = self.system.sites.get_site(self.sites.require_selection("site"))

        def save(v):
            facility = self.system.sites.add_facility(site.site_id, v["name"], from_label(FacilityType, v["type"]),
                                                      v["description"])
            self.app.refresh_all()
            return f"{facility.name} added to {site.name}."
        FormDialog(self, f"Add facility to {site.name}", [
            Field("name", "Name"),
            Field("type", "Type", "choice", labels(FacilityType)),
            Field("description", "Notes"),
        ], save)

    def remove_facility(self) -> None:
        facility_id = self.facilities.require_selection("facility")
        if ask_yes_no(self, f"Remove facility {facility_id}?"):
            self.system.sites.remove_facility(facility_id)


class PlotsPage(Page):
    title = "Plots"
    hint = "Open / Close a plot when it is being repaired or cleared."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 8))
        self.buttons(top, [("Add plot", self.add_plot), ("Edit", self.edit_plot), ("Remove", self.remove_plot),
                           ("Open / Close", self.open_or_close)]).pack(side="left")
        self.site_filter = ttk.Combobox(top, state="readonly", width=30)
        self.site_filter.pack(side="right")
        ttk.Label(top, text="Show:").pack(side="right", padx=6)
        self.site_filter.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        self.table = Table(self, [("Plot ID", 90), ("Site", 180), ("Plot", 60), ("Size m²", 70),
                                  ("Where", 200), ("Status", 100), ("Plot holder", 200)], height=16)
        self.table.pack(fill="both", expand=True)

    def refresh(self) -> None:
        options = ["All sites"] + self.site_options()
        self.site_filter.configure(values=options)
        if self.site_filter.get() not in options:
            self.site_filter.set("All sites")
        site_id = option_id(self.site_filter.get()) if self.site_filter.get() != "All sites" else None
        self.table.load([
            [r["plot_id"], r["site"], r["plot_number"], f"{r['size_sqm']:g}", r["location"] or "-", r["status"],
             r["holder"]]
            for r in self.system.reports.plot_listing(site_id)
        ])

    def add_plot(self) -> None:
        sites = self.site_options()
        if not sites:
            raise NotFoundError("Please add a site first.")

        def save(v):
            plot = self.system.sites.add_plot(option_id(v["site"]), v["number"], v["size"], v["location"])
            self.app.refresh_all()
            return f"Plot {plot.plot_number} ({plot.plot_id}) added."
        FormDialog(self, "Add plot", [
            Field("site", "Site", "choice", sites),
            Field("number", "Plot number (e.g. A3)"),
            Field("size", "Size (m²)"),
            Field("location", "Where in the site"),
        ], save)

    def edit_plot(self) -> None:
        plot = self.system.sites.get_plot(self.table.require_selection("plot"))

        def save(v):
            self.system.sites.update_plot(plot.plot_id, v["number"], v["size"], v["location"])
            self.app.refresh_all()
            return "Plot saved."
        FormDialog(self, f"Edit plot {plot.plot_number}", [
            Field("number", "Plot number", default=plot.plot_number),
            Field("size", "Size (m²)", default=f"{plot.size_sqm:g}"),
            Field("location", "Where in the site", default=plot.location_description),
        ], save)

    def remove_plot(self) -> None:
        plot_id = self.table.require_selection("plot")
        if ask_yes_no(self, f"Remove plot {plot_id}?"):
            self.system.sites.remove_plot(plot_id)

    def open_or_close(self) -> None:
        plot = self.system.sites.get_plot(self.table.require_selection("plot"))
        if plot.status is PlotStatus.UNAVAILABLE:
            self.system.sites.set_plot_available(plot.plot_id)
        else:
            self.system.sites.set_plot_unavailable(plot.plot_id)


class MembersPage(Page):
    title = "Members"
    hint = "Plot holders and site managers."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        ttk.Label(self, text="Plot holders", style="Section.TLabel").pack(anchor="w", pady=(0, 6))
        self.buttons(self, [("Add member", self.add_holder), ("Edit", self.edit_holder), ("Remove", self.remove_holder),
                            ("Statement", self.statement), ("Export data", self.export_personal_data),
                            ("Anonymise", self.anonymise)]).pack(anchor="w", pady=(0, 8))
        self.holders = Table(self, [("Member ID", 90), ("Name", 160), ("Membership", 220), ("Email", 230),
                                    ("Phone", 120), ("Plots", 80)], height=6)
        self.holders.pack(fill="both", expand=True)

        self.section("Site managers")
        self.buttons(self, [("Add manager", self.add_manager), ("Edit", self.edit_manager),
                            ("Remove", self.remove_manager)]).pack(anchor="w", pady=(0, 8))
        self.managers = Table(self, [("Manager ID", 90), ("Name", 160), ("Email", 240), ("Phone", 120),
                                     ("Sites", 260)], height=4)
        self.managers.pack(fill="both", expand=True)

    def refresh(self) -> None:
        self.holders.load([[r["holder_id"], r["name"], r["membership"], r["email"], r["phone"], r["plots"]]
                           for r in self.system.reports.holder_directory()])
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
    def _membership_fields(holder=None) -> list[Field]:
        reason = getattr(holder, "concession_reason", None)
        return [
            Field("membership", "Membership", "choice", labels(MembershipType),
                  holder.membership_type.label if holder else ""),
            Field("reason", "Reason for lower price", "choice",
                  [NONE_OPTION] + [r.label for r in ConcessionReason.selectable()],
                  reason.label if reason else NONE_OPTION),
        ]

    @staticmethod
    def _concession(value: str):
        return None if value in ("", NONE_OPTION) else from_label(ConcessionReason, value)

    def add_holder(self) -> None:
        def save(v):
            holder = self.system.members.register_plot_holder(
                v["first"], v["last"], v["email"], v["phone"], v["address"],
                from_label(MembershipType, v["membership"]), self._concession(v["reason"]), v["registered"],
            )
            self.app.refresh_all()
            return f"{holder.full_name} added as {holder.person_id}."
        FormDialog(self, "Add member", self._contact_fields() + [Field("address", "Address")]
                   + self._membership_fields() + [Field("registered", "Join date", default=str(self.system.today))],
                   save)

    def edit_holder(self) -> None:
        holder = self.system.members.get_plot_holder(self.holders.require_selection("member"))

        def save(v):
            membership = from_label(MembershipType, v["membership"])
            reason = self._concession(v["reason"])
            if membership is not holder.membership_type or reason is not getattr(holder, "concession_reason", None):
                self.system.members.change_membership(holder.person_id, membership, reason)
            self.system.members.update_plot_holder(holder.person_id, v["first"], v["last"], v["email"], v["phone"],
                                                   v["address"])
            self.app.refresh_all()
            return "Member saved. A new membership price is used for new charges."
        FormDialog(self, f"Edit {holder.full_name}", self._contact_fields(holder)
                   + [Field("address", "Address", default=holder.address)] + self._membership_fields(holder), save)

    def remove_holder(self) -> None:
        holder = self.system.members.get_plot_holder(self.holders.require_selection("member"))
        if ask_yes_no(self, f"Remove {holder.full_name} and delete their personal data?"):
            self.system.members.delete_plot_holder(holder.person_id)

    def statement(self) -> None:
        holder_id = self.holders.require_selection("member")
        self.app.show_text("Member statement", self.app.text.holder_statement(holder_id))

    def export_personal_data(self) -> None:
        """UK GDPR right of access: save everything held about one member in a JSON file."""
        holder_id = self.holders.require_selection("member")
        path = filedialog.asksaveasfilename(parent=self, initialdir=EXPORT_DIR, defaultextension=".json",
                                            initialfile=f"subject_access_{holder_id}.json",
                                            filetypes=[("JSON", "*.json")])
        if path:
            saved = self.system.data_exchange.export_subject_access(holder_id, path)
            show_info(self, "Personal data saved", f"Saved to {saved}\n\nSend it safely to the member only.")

    def anonymise(self) -> None:
        """Remove a former member's personal details but keep their payments for the accounts."""
        holder = self.system.members.get_plot_holder(self.holders.require_selection("member"))
        if ask_yes_no(self, f"Anonymise {holder.full_name} ({holder.person_id})?\n\nName and contact details are "
                            "removed. Charges and payments are kept. This cannot be undone."):
            self.system.members.anonymise_plot_holder(holder.person_id)

    def add_manager(self) -> None:
        def save(v):
            manager = self.system.members.register_site_manager(v["first"], v["last"], v["email"], v["phone"])
            self.app.refresh_all()
            return f"{manager.full_name} added as {manager.person_id}."
        FormDialog(self, "Add site manager", self._contact_fields(), save)

    def edit_manager(self) -> None:
        manager = self.system.members.get_site_manager(self.managers.require_selection("manager"))

        def save(v):
            self.system.members.update_site_manager(manager.person_id, v["first"], v["last"], v["email"], v["phone"])
            self.app.refresh_all()
            return "Manager saved."
        FormDialog(self, f"Edit {manager.full_name}", self._contact_fields(manager), save)

    def remove_manager(self) -> None:
        manager = self.system.members.get_site_manager(self.managers.require_selection("manager"))
        if ask_yes_no(self, f"Remove {manager.full_name}?"):
            self.system.members.delete_site_manager(manager.person_id)


class AllocationsPage(Page):
    title = "Allocations"
    hint = "Give a free plot to a member, move it, or end it."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 8))
        self.buttons(top, [("Give a plot", self.allocate), ("Move to other plot", self.move), ("End", self.end),
                           ("Delete", self.delete)]).pack(side="left")
        self.show_ended = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Show ended too", variable=self.show_ended, command=self.refresh).pack(side="right")
        self.table = Table(self, [("ID", 90), ("Member", 200), ("Membership", 180), ("Site", 180),
                                  ("Plot", 60), ("Start", 95), ("End", 95)], height=16)
        self.table.pack(fill="both", expand=True)

    def refresh(self) -> None:
        self.table.load([
            [a.allocation_id, f"{a.plot_holder.full_name} ({a.plot_holder.person_id})", a.plot_holder.membership_summary(),
             self.system.store.site_name(a.site_id), a.plot.plot_number, a.start_date, a.end_date or "Active"]
            for a in self.system.allocations.list_allocations(active_only=not self.show_ended.get())
        ])

    def allocate(self) -> None:
        holders, plots = self.holder_options(), self.free_plot_options()
        if not holders or not plots:
            raise NotFoundError("You need at least one member and one free plot.")

        def save(v):
            allocation = self.system.allocations.allocate_plot(option_id(v["plot"]), option_id(v["holder"]), v["start"])
            self.app.refresh_all()
            return f"Done. {allocation.plot_holder.full_name} now has plot {allocation.plot.plot_number}."
        FormDialog(self, "Give a plot", [
            Field("holder", "Member", "choice", holders),
            Field("plot", "Free plot", "choice", plots),
            Field("start", "Start date (YYYY-MM-DD)", default=str(self.system.today)),
        ], save)

    def move(self) -> None:
        allocation = self.system.allocations.get_allocation(self.table.require_selection("allocation"))
        plots = self.free_plot_options()
        if not plots:
            raise NotFoundError("There is no free plot to move to.")

        def save(v):
            self.system.allocations.move_to_plot(allocation.allocation_id, option_id(v["plot"]))
            self.app.refresh_all()
            return f"Moved to plot {allocation.plot.plot_number}."
        FormDialog(self, "Move to other plot", [Field("plot", "New plot", "choice", plots)], save)

    def end(self) -> None:
        allocation = self.system.allocations.get_allocation(self.table.require_selection("allocation"))

        def save(v):
            self.system.allocations.end_allocation(allocation.allocation_id, v["end"])
            self.app.refresh_all()
            return f"Ended. Plot {allocation.plot.plot_number} is free again."
        FormDialog(self, "End allocation", [Field("end", "End date (YYYY-MM-DD)", default=str(self.system.today))], save)

    def delete(self) -> None:
        allocation_id = self.table.require_selection("allocation")
        if ask_yes_no(self, f"Delete {allocation_id}? Use this only for a mistake."):
            self.system.allocations.delete_allocation(allocation_id)


class PaymentsPage(Page):
    title = "Charges and payments"
    hint = "Click a charge, then press Pay. A receipt is shown after each payment."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 8))
        self.buttons(top, [("New charge", self.new_charge), ("Pay", self.pay), ("Payment plan", self.change_plan),
                           ("Breakdown", self.breakdown), ("Receipts", self.receipts)]).pack(side="left")
        self.unpaid_only = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Only unpaid", variable=self.unpaid_only, command=self.refresh).pack(side="right")
        self.table = Table(self, [("Charge ID", 90), ("Year", 55), ("Member", 160), ("Total", 80), ("Paid", 80),
                                  ("Owed", 80), ("Status", 170), ("Plan", 170)], height=16)
        self.table.pack(fill="both", expand=True)

    def refresh(self) -> None:
        charges = self.system.billing.outstanding_charges() if self.unpaid_only.get() else self.system.billing.list_charges()
        today = self.system.today
        self.table.load([
            [c.charge_id, c.charge_year, self.system.store.holder_name(c.plot_holder_id), format_money(c.total_pence),
             format_money(c.paid_pence), format_money(c.outstanding_pence),
             c.status.label + (" (late)" if c.is_overdue(today) else ""), c.payment_plan.name()]
            for c in charges
        ])

    @staticmethod
    def _plan_options() -> list[str]:
        return [ONE_OFF_OPTION] + [f"{n} monthly instalments" for n in
                                   range(InstalmentPlan.MIN_INSTALMENTS, InstalmentPlan.MAX_INSTALMENTS + 1)]

    @staticmethod
    def _plan_from(option: str):
        return OneOffPlan() if option == ONE_OFF_OPTION else InstalmentPlan(int(option.split()[0]))

    def new_charge(self) -> None:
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
        FormDialog(self, "New maintenance charge", [
            Field("allocation", "Allocation", "choice", allocations),
            Field("year", "Year", default=str(self.system.today.year)),
            Field("plan", "How to pay", "choice", self._plan_options()),
        ], save)

    def pay(self) -> None:
        charge = self.system.billing.get_charge(self.table.require_selection("charge"))
        if charge.outstanding_pence <= 0:
            raise NotFoundError("This charge is already paid.")

        def save(v):
            _, receipt = self.system.billing.record_payment(
                charge.charge_id, to_pence(v["amount"]), from_label(PaymentMethod, v["method"]), v["date"])
            self.app.refresh_all()
            self.app.show_text("Receipt", receipt.render())
            return None
        FormDialog(self, f"Pay {charge.charge_id}", [
            Field("amount", f"Amount £ (owed {format_money(charge.outstanding_pence)})",
                  default=f"{charge.minimum_next_payment() / 100:.2f}"),
            Field("method", "Paid by", "choice", labels(PaymentMethod)),
            Field("date", "Date (YYYY-MM-DD)", default=str(self.system.today)),
        ], save)

    def change_plan(self) -> None:
        charge = self.system.billing.get_charge(self.table.require_selection("charge"))

        def save(v):
            self.system.billing.change_payment_plan(charge.charge_id, self._plan_from(v["plan"]))
            self.app.refresh_all()
            return f"Payment plan is now: {charge.payment_plan.name()}."
        FormDialog(self, "Payment plan", [Field("plan", "How to pay", "choice", self._plan_options(),
                                                charge.payment_plan.name())], save)

    def breakdown(self) -> None:
        charge_id = self.table.require_selection("charge")
        self.app.show_text("Charge breakdown", self.app.text.charge_details(charge_id))

    def receipts(self) -> None:
        window = tk.Toplevel(self, background=GREEN_BG)
        window.title("Receipts")
        center_window(window, 860, 560)
        tk.Label(window, text="Receipts", background=MAROON, foreground=WHITE, font=font(12, True),
                 anchor="w", padx=16, pady=8).pack(fill="x")
        ttk.Label(window, text="Click a receipt to read it.").pack(anchor="w", padx=12, pady=(10, 4))
        table = Table(window, [("Receipt No.", 110), ("Date", 100), ("Member", 180), ("Amount", 90)], height=5)
        table.pack(fill="x", padx=12)
        viewer = TextBox(window)
        viewer.pack(fill="both", expand=True, padx=12, pady=12)
        table.load([[r.receipt_number, r.issue_date, self.system.store.holder_name(r.plot_holder_id),
                     format_money(r.amount_pence)] for r in self.system.billing.list_receipts()])

        def show(_event=None):
            number = table.selected_id()
            if number:
                viewer.show(self.system.billing.get_receipt(number).render())
        table.tree.bind("<<TreeviewSelect>>", show)


class NoticesPage(Page):
    title = "Notices"
    hint = "News for each site: repairs, events and closures."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.buttons(self, [("Add notice", self.publish), ("Edit", self.edit), ("Remove", self.delete),
                            ("Read", self.read)]).pack(anchor="w", pady=(0, 8))
        self.table = Table(self, [("ID", 70), ("Site", 170), ("Title", 260), ("Type", 130), ("From", 95),
                                  ("Until", 95), ("Status", 90)], height=16)
        self.table.pack(fill="both", expand=True)

    def refresh(self) -> None:
        today = self.system.today
        self.table.load([
            [n.announcement_id, self.system.store.site_name(n.site_id), n.title, n.category.label, n.publication_date,
             n.expiry_date or "-",
             "Current" if n.is_active(today) else ("Coming" if today < n.publication_date else "Old")]
            for n in self.system.announcements.list_announcements()
        ])

    def publish(self) -> None:
        sites = self.site_options()
        if not sites:
            raise NotFoundError("Please add a site first.")

        def save(v):
            notice = self.system.announcements.publish(option_id(v["site"]), v["title"], v["description"],
                                                       from_label(AnnouncementCategory, v["category"]),
                                                       v["published"], v["expiry"] or None)
            self.app.refresh_all()
            return f"Notice {notice.announcement_id} added."
        FormDialog(self, "Add notice", [
            Field("site", "Site", "choice", sites),
            Field("title", "Title"),
            Field("description", "Message", "multiline"),
            Field("category", "Type", "choice", labels(AnnouncementCategory)),
            Field("published", "Show from (YYYY-MM-DD)", default=str(self.system.today)),
            Field("expiry", "Show until (can be empty)"),
        ], save)

    def edit(self) -> None:
        notice = self.system.announcements.get(self.table.require_selection("notice"))

        def save(v):
            self.system.announcements.update(notice.announcement_id, v["title"], v["description"],
                                             from_label(AnnouncementCategory, v["category"]), v["published"],
                                             v["expiry"] or None, clear_expiry=not v["expiry"])
            self.app.refresh_all()
            return "Notice saved."
        FormDialog(self, "Edit notice", [
            Field("title", "Title", default=notice.title),
            Field("description", "Message", "multiline", default=notice.description),
            Field("category", "Type", "choice", labels(AnnouncementCategory), notice.category.label),
            Field("published", "Show from", default=str(notice.publication_date)),
            Field("expiry", "Show until (can be empty)", default=str(notice.expiry_date or "")),
        ], save)

    def delete(self) -> None:
        announcement_id = self.table.require_selection("notice")
        if ask_yes_no(self, f"Remove notice {announcement_id}?"):
            self.system.announcements.delete(announcement_id)

    def read(self) -> None:
        announcement_id = self.table.require_selection("notice")
        self.app.show_text("Notice", self.app.text.announcement_text(announcement_id))


class ReportsPage(Page):
    title = "Reports"
    hint = "Pick a report on the left. Data is kept in memory, so save a backup if you need one."

    def __init__(self, parent, app):
        super().__init__(parent, app)
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side="left", fill="y", padx=(0, 14))
        reports = [
            ("Summary", lambda: self.app.text.organisation_summary() + "\n\n" + self.app.text.all_sites()),
            ("Taken and free plots", lambda: self.app.text.occupied_and_available()),
            ("Members and plots", lambda: self.app.text.holder_directory()),
            ("Money owed", lambda: self.app.text.outstanding_balances()),
            ("Late payments", lambda: self.app.text.overdue_charges()),
            ("Payment history", lambda: self.app.text.payment_history()),
            ("How charges work", lambda: self.app.text.charging_rules()),
            ("Activity log", lambda: self.app.text.activity_log(100)),
        ]
        for title, builder in reports:
            ttk.Button(left, text=title, style="Maroon.TButton", width=22,
                       command=lambda b=builder: self.app.run_action(lambda: self.show(b()))).pack(pady=3, anchor="w")

        ttk.Label(left, text="Data", style="Section.TLabel").pack(anchor="w", pady=(18, 4))
        for title, command in (("Save backup (JSON)", self.save_backup), ("Open backup (JSON)", self.open_backup),
                               ("Load sample data", self.app.load_sample), ("Clear all data", self.app.clear_data)):
            ttk.Button(left, text=title, style="Light.TButton", width=22,
                       command=lambda c=command: self.app.run_action(c)).pack(pady=3, anchor="w")

        self.output = TextBox(body)
        self.output.pack(side="left", fill="both", expand=True)

    def refresh(self) -> None:
        pass  # reports are made when a button is pressed

    def show(self, text: str) -> None:
        self.output.show(text)

    def save_backup(self) -> None:
        path = filedialog.asksaveasfilename(parent=self, initialdir=EXPORT_DIR, initialfile="greenroots_data.json",
                                            defaultextension=".json", filetypes=[("JSON", "*.json")])
        if path:
            self.show(f"All data saved to {self.system.data_exchange.export_json(path)}")

    def open_backup(self) -> None:
        path = filedialog.askopenfilename(parent=self, initialdir=EXPORT_DIR, filetypes=[("JSON", "*.json")])
        if path and ask_yes_no(self, "Replace ALL current data with this file?"):
            counts = self.system.data_exchange.import_json(path)
            self.show(f"Opened: {describe_counts(counts)}.")


# ====================================================================== #
# Main window: side menu on the left, one page on the right
# ====================================================================== #
MENU = [
    ("Home", HomePage),
    ("Sites", SitesPage),
    ("Plots", PlotsPage),
    ("Members", MembersPage),
    ("Allocations", AllocationsPage),
    ("Payments", PaymentsPage),
    ("Notices", NoticesPage),
    ("Reports", ReportsPage),
]


class GreenRootsGUI:
    """The main application window."""

    def __init__(self, root: tk.Tk, system: GreenRootsSystem):
        self.root = root
        self.system = system
        self.text = TextReports(system)
        root.title(f"GreenRoots Allotments - {OWNER_NAME}")
        root.minsize(1000, 620)
        center_window(root, min(1180, root.winfo_screenwidth()), min(700, root.winfo_screenheight() - 60))
        root.configure(background=GREEN_BG)
        self._style(root)

        # ----- Side menu ----- #
        side = tk.Frame(root, background=MAROON, width=200)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text="GreenRoots", background=MAROON, foreground=WHITE, font=font(17, True)
                 ).pack(anchor="w", padx=20, pady=(22, 0))
        tk.Label(side, text="Allotment Manager", background=MAROON, foreground=GREEN, font=font(10)
                 ).pack(anchor="w", padx=20, pady=(0, 22))
        self.menu_buttons: dict[str, tk.Button] = {}
        for name, _page in MENU:
            button = tk.Button(side, text=f"   {name}", anchor="w", relief="flat", borderwidth=0, cursor="hand2",
                               highlightthickness=0,
                               font=font(11), background=MAROON, foreground=WHITE,
                               activebackground=MAROON_DARK, activeforeground=WHITE,
                               command=lambda n=name: self.open_page(n))
            button.pack(fill="x", ipady=7)
            self.menu_buttons[name] = button

        footer = tk.Frame(side, background=MAROON)
        footer.pack(side="bottom", fill="x", padx=20, pady=18)
        tk.Label(footer, text=f"Made by {OWNER_NAME}", background=MAROON, foreground=GREEN, font=font(9)
                 ).pack(anchor="w")

        # ----- Pages ----- #
        holder = ttk.Frame(root)
        holder.pack(side="left", fill="both", expand=True)
        self.pages: dict[str, Page] = {}
        for name, page_class in MENU:
            page = page_class(holder, self)
            page.place(relx=0, rely=0, relwidth=1, relheight=1)
            self.pages[name] = page
        self.current = "Home"
        self.open_page("Home")

    # ----- Look and feel ----- #
    @staticmethod
    def _style(root: tk.Tk) -> None:
        style = ttk.Style(root)
        style.theme_use("clam")
        tkfont.nametofont("TkDefaultFont").configure(size=10)
        style.configure(".", background=GREEN_BG, foreground=TEXT, font=font(10), focuscolor=MAROON)
        style.configure("TFrame", background=GREEN_BG)
        style.configure("TLabel", background=GREEN_BG, foreground=TEXT)
        style.configure("Title.TLabel", foreground=MAROON, font=font(18, True))
        style.configure("Hint.TLabel", foreground=TEXT, font=font(10))
        style.configure("Section.TLabel", foreground=MAROON, font=font(12, True))
        for name, back, fore, pressed in (("Maroon.TButton", MAROON, WHITE, MAROON_DARK),
                                          ("Light.TButton", GREEN, MAROON, GREEN_DARK)):
            style.configure(name, background=back, foreground=fore, bordercolor=back, lightcolor=back,
                            darkcolor=back, focuscolor=back, padding=(12, 5), font=font(10, True))
            style.map(name, background=[("pressed", pressed), ("active", pressed)],
                      lightcolor=[("active", pressed)], darkcolor=[("active", pressed)])
        style.configure("Treeview", background=WHITE, fieldbackground=WHITE, foreground=TEXT, rowheight=26,
                        bordercolor=GREEN_DARK, lightcolor=WHITE, darkcolor=GREEN_DARK)
        style.map("Treeview", background=[("selected", GREEN)], foreground=[("selected", TEXT)])
        style.configure("Treeview.Heading", background=MAROON, foreground=WHITE, font=font(10, True),
                        bordercolor=MAROON, lightcolor=MAROON, darkcolor=MAROON, relief="flat")
        style.map("Treeview.Heading", background=[("active", MAROON_DARK)])
        style.configure("TEntry", fieldbackground=WHITE, bordercolor=GREEN_DARK, lightcolor=WHITE,
                        selectbackground=GREEN, selectforeground=TEXT, insertcolor=MAROON)
        style.map("TEntry", bordercolor=[("focus", MAROON)], lightcolor=[("focus", MAROON)])
        style.configure("TCombobox", fieldbackground=WHITE, background=GREEN, arrowcolor=MAROON,
                        bordercolor=GREEN_DARK, lightcolor=WHITE, darkcolor=GREEN_DARK,
                        selectbackground=GREEN, selectforeground=TEXT)
        style.map("TCombobox", fieldbackground=[("readonly", WHITE)], foreground=[("readonly", TEXT)],
                  selectbackground=[("readonly", WHITE)], selectforeground=[("readonly", TEXT)],
                  bordercolor=[("focus", MAROON)],
                  lightcolor=[("focus", MAROON)], background=[("active", GREEN_DARK)])
        root.option_add("*TCombobox*Listbox.background", WHITE)
        root.option_add("*TCombobox*Listbox.foreground", TEXT)
        root.option_add("*TCombobox*Listbox.selectBackground", GREEN)
        root.option_add("*TCombobox*Listbox.selectForeground", TEXT)
        style.configure("TCheckbutton", background=GREEN_BG, foreground=TEXT, indicatorbackground=WHITE,
                        indicatorforeground=MAROON, focuscolor=GREEN_BG)
        style.map("TCheckbutton", background=[("active", GREEN_BG)],
                  indicatorbackground=[("selected", WHITE), ("pressed", GREEN)])
        style.configure("TScrollbar", background=GREEN, troughcolor=GREEN_BG, bordercolor=GREEN_DARK,
                        arrowcolor=MAROON, lightcolor=GREEN, darkcolor=GREEN_DARK)
        style.map("TScrollbar", background=[("active", GREEN_DARK)])

    # ----- Navigation ----- #
    def open_page(self, name: str) -> None:
        self.current = name
        for menu_name, button in self.menu_buttons.items():
            active = menu_name == name
            button.configure(background=GREEN if active else MAROON, foreground=MAROON if active else WHITE,
                             font=font(11, active))
        self.pages[name].tkraise()
        self.refresh_all()

    def run_action(self, action) -> None:
        """Run a button action and show business-rule errors instead of crashing."""
        try:
            action()
        except GreenRootsError as error:
            show_error(self.root, str(error))
        except Exception as error:  # last-resort guard
            show_error(self.root, f"Something went wrong: {error.__class__.__name__}: {error}")
        self.refresh_all()

    def refresh_all(self) -> None:
        for page in self.pages.values():
            page.refresh()

    def show_text(self, title: str, text: str) -> None:
        TextWindow(self.root, title, text)

    # ----- Actions used by the Reports page ----- #
    def load_sample(self) -> None:
        if self.system.store.sites or self.system.store.plot_holders:
            if not ask_yes_no(self.root, "This removes the current data first. Continue?"):
                return
            self.system.clear_all_data()
        summary = load_sample_data(self.system)
        show_info(self.root, "Sample data", f"Loaded {describe_counts(summary)}.")

    def clear_data(self) -> None:
        if ask_yes_no(self.root, "Delete ALL data that is in memory now?"):
            self.system.clear_all_data()


def run_gui(load_sample: bool = True) -> None:
    root = tk.Tk()
    system = GreenRootsSystem()
    if load_sample:
        load_sample_data(system)
    GreenRootsGUI(root, system)
    root.mainloop()
