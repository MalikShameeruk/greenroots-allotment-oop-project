"""Site management reporting (requirement g).

The report service only *reads* data. It returns plain dictionaries and
lists, so any interface (console menu, Tkinter or a CSV export) can present
the same information in its own way.
"""

import os

from greenroots.exceptions import GreenRootsError
from greenroots.models.enums import MembershipType, PlotStatus
from greenroots.services.data_store import DataStore, SessionClock


class ReportService:
    """Summaries and listings for the site manager."""

    def __init__(self, store: DataStore, clock: SessionClock):
        self._store = store
        self._clock = clock

    # ----- Organisation-wide summary ----- #
    def system_summary(self) -> dict:
        plots = self._store.all_plots()
        charges = list(self._store.charges.values())
        holders = list(self._store.plot_holders.values())
        active_allocations = [a for a in self._store.allocations.values() if a.is_active]
        # A set gives the number of *different* members who currently hold a plot.
        members_with_plots = {a.plot_holder.person_id for a in active_allocations}
        return {
            "date": str(self._clock.today),
            "sites": len(self._store.sites),
            "plots": len(plots),
            "occupied": sum(1 for p in plots if p.status is PlotStatus.OCCUPIED),
            "available": sum(1 for p in plots if p.status is PlotStatus.AVAILABLE),
            "unavailable": sum(1 for p in plots if p.status is PlotStatus.UNAVAILABLE),
            "plot_holders": len(holders),
            "standard_members": sum(1 for h in holders if h.membership_type is MembershipType.STANDARD),
            "concessionary_members": sum(1 for h in holders if h.membership_type is MembershipType.CONCESSIONARY),
            "members_with_plots": len(members_with_plots),
            "members_waiting": len(holders) - len(members_with_plots),
            "site_managers": len(self._store.site_managers),
            "active_allocations": len(active_allocations),
            "total_charged_pence": sum(c.total_pence for c in charges),
            "total_paid_pence": sum(c.paid_pence for c in charges),
            "total_outstanding_pence": sum(c.outstanding_pence for c in charges),
            "overdue_charges": sum(1 for c in charges if c.is_overdue(self._clock.today)),
        }

    # ----- Per-site summary ----- #
    def site_summary(self, site_id: str) -> dict:
        site = self._store.get_site(site_id)
        charges = [c for c in self._store.charges.values() if c.site_id == site.site_id]
        return {
            "site_id": site.site_id,
            "name": site.name,
            "location": site.location,
            "manager": site.manager.full_name if site.manager else "Not assigned",
            "plots": site.plot_count,
            "occupied": len(site.occupied_plots()),
            "available": len(site.available_plots()),
            "unavailable": site.plot_count - len(site.occupied_plots()) - len(site.available_plots()),
            "occupancy_rate": site.occupancy_rate(),
            "total_area_sqm": site.total_area_sqm(),
            "facilities": [str(f) for f in site.facilities],
            "active_announcements": len(site.active_announcements(self._clock.today)),
            "total_charged_pence": sum(c.total_pence for c in charges),
            "total_paid_pence": sum(c.paid_pence for c in charges),
            "total_outstanding_pence": sum(c.outstanding_pence for c in charges),
        }

    def all_site_summaries(self) -> list[dict]:
        return [self.site_summary(site_id) for site_id in sorted(self._store.sites)]

    # ----- Plot listing with current holder ----- #
    def plot_listing(self, site_id: str | None = None, status: PlotStatus | None = None) -> list[dict]:
        sites = [self._store.get_site(site_id)] if site_id else [self._store.sites[k] for k in sorted(self._store.sites)]
        rows = []
        for site in sites:
            for plot in site.plots:
                if status is not None and plot.status is not status:
                    continue
                allocation_id = self._store.active_allocation_by_plot.get(plot.plot_id)
                holder = self._store.allocations[allocation_id].plot_holder if allocation_id else None
                rows.append(
                    {
                        "plot_id": plot.plot_id,
                        "site": site.name,
                        "plot_number": plot.plot_number,
                        "size_sqm": plot.size_sqm,
                        "location": plot.location_description,
                        "status": plot.status.label,
                        "holder": f"{holder.full_name} ({holder.person_id})" if holder else "-",
                    }
                )
        return rows

    # ----- Plot holder details and allocations ----- #
    def holder_report(self, holder_id: str) -> dict:
        holder = self._store.get_plot_holder(holder_id)
        allocations = sorted(
            (a for a in self._store.allocations.values() if a.plot_holder.person_id == holder.person_id),
            key=lambda a: a.start_date,
        )
        charges = sorted(
            (c for c in self._store.charges.values() if c.plot_holder_id == holder.person_id),
            key=lambda c: c.charge_id,
        )
        payments = sorted((p for c in charges for p in c.payments), key=lambda p: (p.payment_date, p.payment_id))
        return {
            "holder": holder,
            "allocations": [
                {
                    "allocation_id": a.allocation_id,
                    "site": self._store.site_name(a.site_id),
                    "plot_number": a.plot.plot_number,
                    "start_date": str(a.start_date),
                    "end_date": str(a.end_date) if a.end_date else "Active",
                }
                for a in allocations
            ],
            "charges": charges,
            "payments": payments,
            "outstanding_pence": sum(c.outstanding_pence for c in charges),
        }

    def holder_directory(self) -> list[dict]:
        rows = []
        for holder in sorted(self._store.plot_holders.values(), key=lambda h: h.person_id):
            plots = [
                a.plot.plot_number
                for a in self._store.allocations.values()
                if a.is_active and a.plot_holder.person_id == holder.person_id
            ]
            rows.append(
                {
                    "holder_id": holder.person_id,
                    "name": holder.full_name,
                    "membership": holder.membership_summary(),
                    "email": holder.email,
                    "phone": holder.phone,
                    "plots": ", ".join(sorted(plots)) or "-",
                }
            )
        return rows

    # ----- Money ----- #
    def outstanding_balances(self) -> list[dict]:
        """One row per plot holder who owes money, largest balance first."""
        totals: dict[str, dict] = {}
        for charge in self._store.charges.values():
            if charge.outstanding_pence <= 0:
                continue
            row = totals.setdefault(
                charge.plot_holder_id,
                {
                    "holder_id": charge.plot_holder_id,
                    "name": self._store.holder_name(charge.plot_holder_id),
                    "charges": 0,
                    "outstanding_pence": 0,
                    "overdue": False,
                },
            )
            row["charges"] += 1
            row["outstanding_pence"] += charge.outstanding_pence
            row["overdue"] = row["overdue"] or charge.is_overdue(self._clock.today)
        return sorted(totals.values(), key=lambda r: (-r["outstanding_pence"], r["holder_id"]))

    def overdue_charges(self) -> list[dict]:
        """Charges with an instalment past its due date, longest overdue first.

        Includes the contact email so the site manager can send a reminder.
        """
        today = self._clock.today
        rows = []
        for charge in self._store.charges.values():
            days = charge.days_overdue(today)
            if days <= 0:
                continue
            holder = self._store.plot_holders.get(charge.plot_holder_id)
            upcoming = charge.next_instalment()
            rows.append(
                {
                    "charge_id": charge.charge_id,
                    "holder_id": charge.plot_holder_id,
                    "holder": self._store.holder_name(charge.plot_holder_id),
                    "email": holder.email if holder and not holder.is_anonymised else "-",
                    "site": self._store.site_name(charge.site_id),
                    "due_date": str(upcoming.due_date),
                    "days_overdue": days,
                    "arrears_pence": charge.arrears_pence(today),
                    "outstanding_pence": charge.outstanding_pence,
                    "arrangement": charge.payment_plan.name(),
                }
            )
        return sorted(rows, key=lambda r: (-r["days_overdue"], r["charge_id"]))

    def activity_log(self, limit: int | None = None, category=None) -> list:
        """Audit trail entries, newest first."""
        entries = [e for e in self._store.activity if category is None or e.category is category]
        entries = list(reversed(entries))
        return entries[:limit] if limit else entries

    def payment_history(self, holder_id: str | None = None, site_id: str | None = None) -> list[dict]:
        rows = []
        for charge in self._store.charges.values():
            if holder_id and charge.plot_holder_id != holder_id.strip().upper():
                continue
            if site_id and charge.site_id != site_id.strip().upper():
                continue
            for payment in charge.payments:
                rows.append(
                    {
                        "payment_id": payment.payment_id,
                        "date": str(payment.payment_date),
                        "holder": self._store.holder_name(charge.plot_holder_id),
                        "charge_id": charge.charge_id,
                        "amount_pence": payment.amount_pence,
                        "method": payment.method.label,
                        "reference": payment.transaction_reference,
                    }
                )
        return sorted(rows, key=lambda r: (r["date"], r["payment_id"]))

    # ----- Optional chart (matplotlib) ----- #
    def save_occupancy_chart(self, file_path: str) -> str:
        """Save a stacked bar chart of plot status per site as a PNG image."""
        try:
            import matplotlib

            matplotlib.use("Agg")  # draw to a file without needing a window
            import matplotlib.pyplot as plt
        except ImportError as error:
            raise GreenRootsError("matplotlib is not installed. Run: pip install matplotlib") from error

        summaries = self.all_site_summaries()
        if not summaries:
            raise GreenRootsError("There are no sites to chart.")
        names = [s["name"] for s in summaries]
        occupied = [s["occupied"] for s in summaries]
        available = [s["available"] for s in summaries]
        unavailable = [s["unavailable"] for s in summaries]

        figure, axis = plt.subplots(figsize=(8, 4.5))
        axis.bar(names, occupied, label="Occupied", color="#2E7D32")
        axis.bar(names, available, bottom=occupied, label="Available", color="#A5D6A7")
        bottoms = [o + a for o, a in zip(occupied, available)]
        axis.bar(names, unavailable, bottom=bottoms, label="Unavailable", color="#BDBDBD")
        axis.set_title(f"Plot occupancy by site ({self._clock.today})")
        axis.set_ylabel("Number of plots")
        axis.legend()
        figure.tight_layout()

        path = os.path.abspath(file_path)
        if not path.lower().endswith(".png"):
            path += ".png"
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            figure.savefig(path, dpi=120)
        except OSError as error:
            raise GreenRootsError(f"Could not save the chart to {path}: {error}") from error
        finally:
            plt.close(figure)
        return path
