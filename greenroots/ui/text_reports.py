"""Text versions of the site management reports.

Both the console menu and the Tkinter GUI display these reports, so the
layout is written once here. The data itself comes from ``ReportService``
and the billing service. This module only arranges it as text.
"""

from greenroots.models.enums import PlotStatus
from greenroots.services.system import GreenRootsSystem
from greenroots.ui.text_format import format_heading, format_key_values, format_table
from greenroots.utils.money import format_money


class TextReports:
    """Builds printable report text from the application's services."""

    def __init__(self, system: GreenRootsSystem):
        self._system = system

    # ----- Organisation ----- #
    def organisation_summary(self) -> str:
        s = self._system.reports.system_summary()
        parts = [
            format_heading(f"ORGANISATION SUMMARY - {s['date']}"),
            format_key_values([
                ("Allotment sites", s["sites"]),
                ("Plots (total)", s["plots"]),
                ("  Occupied", s["occupied"]),
                ("  Available", s["available"]),
                ("  Unavailable", s["unavailable"]),
                ("Plot holders", f"{s['plot_holders']} ({s['standard_members']} standard, "
                                 f"{s['concessionary_members']} concessionary)"),
                ("  Holding a plot", s["members_with_plots"]),
                ("  Without a plot", s["members_waiting"]),
                ("Site managers", s["site_managers"]),
                ("Active allocations", s["active_allocations"]),
                ("Total charged", format_money(s["total_charged_pence"])),
                ("Total paid", format_money(s["total_paid_pence"])),
                ("Total outstanding", format_money(s["total_outstanding_pence"])),
                ("Overdue charges", s["overdue_charges"]),
            ]),
        ]
        current = self._system.announcements.list_announcements(active_only=True)
        if current:
            parts.append("\n  Current announcements:")
            parts += [f"   - [{self._system.store.site_name(n.site_id)}] {n.title}" for n in current]
        return "\n".join(parts)

    def all_sites(self) -> str:
        rows = self._system.reports.all_site_summaries()
        return format_heading("ALL SITES AT A GLANCE") + "\n" + format_table(
            ["Site ID", "Name", "Manager", "Plots", "Occ.", "Avail.", "Occupancy", "Outstanding"],
            [[r["site_id"], r["name"], r["manager"], r["plots"], r["occupied"], r["available"],
              f"{r['occupancy_rate']:.0f}%", format_money(r["total_outstanding_pence"])] for r in rows],
        )

    def site_report(self, site_id: str) -> str:
        r = self._system.reports.site_summary(site_id)
        site = self._system.sites.get_site(site_id)
        parts = [
            format_heading(f"SITE REPORT - {r['name']}"),
            format_key_values([
                ("Site ID", r["site_id"]),
                ("Location", r["location"]),
                ("Description", site.description or "-"),
                ("Manager", r["manager"]),
                ("Plots", f"{r['plots']} ({r['occupied']} occupied, {r['available']} available, "
                          f"{r['unavailable']} unavailable)"),
                ("Occupancy", f"{r['occupancy_rate']:.0f}%"),
                ("Total plot area", f"{r['total_area_sqm']:g} m²"),
                ("Facilities", ", ".join(r["facilities"]) or "None"),
                ("Current notices", r["active_announcements"]),
                ("Charged", format_money(r["total_charged_pence"])),
                ("Paid", format_money(r["total_paid_pence"])),
                ("Outstanding", format_money(r["total_outstanding_pence"])),
            ]),
            "\n  Plots:",
            self.plot_table(site_id, None),
        ]
        notices = site.active_announcements(self._system.today)
        if notices:
            parts += ["\n  Current announcements:", self.announcement_table(notices)]
        return "\n".join(parts)

    # ----- Plots ----- #
    def plot_table(self, site_id: str | None, status: PlotStatus | None) -> str:
        rows = self._system.reports.plot_listing(site_id, status)
        return format_table(
            ["Plot ID", "Site", "No.", "Size m²", "Location", "Status", "Plot holder"],
            [[r["plot_id"], r["site"], r["plot_number"], f"{r['size_sqm']:g}", r["location"] or "-", r["status"], r["holder"]]
             for r in rows],
        )

    def occupied_and_available(self) -> str:
        return "\n".join([
            format_heading("OCCUPIED PLOTS"), self.plot_table(None, PlotStatus.OCCUPIED),
            format_heading("AVAILABLE PLOTS"), self.plot_table(None, PlotStatus.AVAILABLE),
        ])

    # ----- People ----- #
    def holder_directory(self) -> str:
        rows = self._system.reports.holder_directory()
        return format_heading("PLOT HOLDER DIRECTORY") + "\n" + format_table(
            ["Holder ID", "Name", "Membership", "Email", "Phone", "Plots held"],
            [[r["holder_id"], r["name"], r["membership"], r["email"], r["phone"], r["plots"]] for r in rows],
        )

    def holder_statement(self, holder_id: str) -> str:
        report = self._system.reports.holder_report(holder_id)
        holder = report["holder"]
        return "\n".join([
            format_heading(f"PLOT HOLDER STATEMENT - {holder.full_name}"),
            format_key_values([
                ("Holder ID", holder.person_id),
                ("Membership", holder.membership_summary()),
                ("Plot limit", holder.max_plots()),
                ("Rent discount", f"{holder.plot_discount_rate():.0%}"),
                ("Email", holder.email),
                ("Phone", holder.phone),
                ("Address", holder.address),
                ("Registered", holder.registration_date),
                ("Balance owed", format_money(report["outstanding_pence"])),
            ]),
            "\n  Allocations:",
            format_table(
                ["Alloc ID", "Site", "Plot", "Start", "End"],
                [[a["allocation_id"], a["site"], a["plot_number"], a["start_date"], a["end_date"]]
                 for a in report["allocations"]],
            ),
            "\n  Charges:",
            self.charge_table(report["charges"]),
            "\n  Payments:",
            format_table(
                ["Payment ID", "Date", "Charge", "Amount", "Method", "Reference"],
                [[p.payment_id, p.payment_date, p.charge_id, format_money(p.amount_pence), p.method.label,
                  p.transaction_reference] for p in report["payments"]],
            ),
        ])

    # ----- Money ----- #
    def charge_table(self, charges) -> str:
        today = self._system.today
        return format_table(
            ["Charge ID", "Year", "Plot holder", "Total", "Paid", "Outstanding", "Status", "Arrangement"],
            [[c.charge_id, c.charge_year, self._system.store.holder_name(c.plot_holder_id), format_money(c.total_pence),
              format_money(c.paid_pence), format_money(c.outstanding_pence),
              c.status.label + (" (OVERDUE)" if c.is_overdue(today) else ""), c.payment_plan.name()]
             for c in charges],
        )

    def charge_details(self, charge_id: str) -> str:
        charge = self._system.billing.get_charge(charge_id)
        store = self._system.store
        parts = [
            format_heading(f"CHARGE {charge.charge_id} - {charge.charge_year}"),
            format_key_values([
                ("Plot holder", f"{store.holder_name(charge.plot_holder_id)} ({charge.plot_holder_id})"),
                ("Site", store.site_name(charge.site_id)),
                ("Allocation", charge.allocation_id),
                ("Issued", charge.issue_date),
                ("Due", charge.due_date),
                ("Arrangement", charge.payment_plan.name()),
                ("Status", charge.status.label + (" (OVERDUE)" if charge.is_overdue(self._system.today) else "")),
            ]),
            "\n  Breakdown:",
            charge.breakdown_text(),
            "\n  Payment schedule:",
            format_table(["#", "Due date", "Amount", "State"], self.schedule_rows(charge)),
        ]
        if charge.payments:
            parts += [
                "\n  Payments received:",
                format_table(
                    ["Payment ID", "Date", "Amount", "Method", "Reference"],
                    [[p.payment_id, p.payment_date, format_money(p.amount_pence), p.method.label, p.transaction_reference]
                     for p in charge.payments],
                ),
            ]
        return "\n".join(parts)

    def schedule_rows(self, charge) -> list[list]:
        rows, cumulative, paid = [], 0, charge.paid_pence
        for instalment in charge.schedule():
            previous = cumulative
            cumulative += instalment.amount_pence
            if paid >= cumulative:
                state = "Paid"
            elif paid > previous:
                state = "Part paid"
            elif instalment.due_date < self._system.today:
                state = "OVERDUE"
            else:
                state = "Due"
            rows.append([instalment.number, instalment.due_date, format_money(instalment.amount_pence), state])
        return rows

    def outstanding_balances(self) -> str:
        rows = self._system.reports.outstanding_balances()
        return "\n".join([
            format_heading("OUTSTANDING BALANCES"),
            format_table(
                ["Holder ID", "Name", "Unpaid charges", "Outstanding", "Overdue?"],
                [[r["holder_id"], r["name"], r["charges"], format_money(r["outstanding_pence"]),
                  "YES" if r["overdue"] else "no"] for r in rows],
            ),
            f"  Total outstanding: {format_money(sum(r['outstanding_pence'] for r in rows))}",
        ])

    def payment_history(self, holder_id: str | None = None) -> str:
        rows = self._system.reports.payment_history(holder_id=holder_id)
        return "\n".join([
            format_heading("PAYMENT HISTORY"),
            format_table(
                ["Payment ID", "Date", "Plot holder", "Charge", "Amount", "Method", "Reference"],
                [[r["payment_id"], r["date"], r["holder"], r["charge_id"], format_money(r["amount_pence"]), r["method"],
                  r["reference"]] for r in rows],
            ),
            f"  Total received: {format_money(sum(r['amount_pence'] for r in rows))}",
        ])

    def overdue_charges(self) -> str:
        rows = self._system.reports.overdue_charges()
        return "\n".join([
            format_heading(f"OVERDUE CHARGES - as at {self._system.today}"),
            format_table(
                ["Charge ID", "Plot holder", "Email", "Site", "Due since", "Days", "Arrears", "Outstanding"],
                [[r["charge_id"], f"{r['holder']} ({r['holder_id']})", r["email"], r["site"], r["due_date"],
                  r["days_overdue"], format_money(r["arrears_pence"]), format_money(r["outstanding_pence"])]
                 for r in rows],
            ),
            f"  Total arrears: {format_money(sum(r['arrears_pence'] for r in rows))}",
        ])

    def activity_log(self, limit: int = 50) -> str:
        entries = self._system.reports.activity_log(limit=limit)
        return "\n".join([
            format_heading(f"ACTIVITY LOG - latest {min(limit, len(entries))} of {len(self._system.store.activity)} entries"),
            format_table(
                ["Log ID", "Date", "Area", "What happened"],
                [[e.entry_id, e.date, e.category.label, e.message] for e in entries],
                max_width=90,
            ),
        ])

    # ----- Announcements ----- #
    def announcement_table(self, notices) -> str:
        today = self._system.today
        return format_table(
            ["Ann ID", "Site", "Published", "Expires", "Category", "Title", "Status"],
            [[n.announcement_id, self._system.store.site_name(n.site_id), n.publication_date, n.expiry_date or "-",
              n.category.label, n.title,
              "Current" if n.is_active(today) else ("Scheduled" if today < n.publication_date else "Expired")]
             for n in notices],
        )

    def announcement_text(self, announcement_id: str) -> str:
        notice = self._system.announcements.get(announcement_id)
        return "\n".join([
            format_heading(notice.title.upper()),
            format_key_values([
                ("Site", self._system.store.site_name(notice.site_id)),
                ("Category", notice.category.label),
                ("Published", notice.publication_date),
                ("Expires", notice.expiry_date or "No expiry"),
            ]),
            "",
            f"  {notice.description}",
        ])

    def charging_rules(self) -> str:
        return format_heading("MAINTENANCE CHARGE RULES") + "\n" + "\n".join(
            f"  {line}" for line in self._system.billing.policy.describe()
        )


def describe_counts(counts: dict) -> str:
    """Turn {'sites': 3, 'plot_holders': 8} into '3 sites, 8 plot holders'."""
    return ", ".join(f"{value} {key.replace('_', ' ')}" for key, value in counts.items())
