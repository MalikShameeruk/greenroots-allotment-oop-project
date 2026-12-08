"""Optional, user-initiated JSON / CSV import and export.

The application keeps all data in memory. This service is only called when
the user explicitly chooses an import or export menu option. It never runs
automatically and does not replace the in-memory approach. An import is
built in a separate ``DataStore`` first, so a faulty file leaves the current
data untouched.
"""

import csv
import json
import os

from greenroots.exceptions import DataExchangeError, GreenRootsError
from greenroots.models.activity import ActivityEntry
from greenroots.models.allocation import Allocation
from greenroots.models.announcement import Announcement
from greenroots.models.charge import MaintenanceCharge
from greenroots.models.enums import ActivityCategory, ConcessionReason, MembershipType
from greenroots.models.facility import Facility
from greenroots.models.person import PlotHolder, SiteManager
from greenroots.models.plot import Plot
from greenroots.models.receipt import Receipt
from greenroots.models.site import AllotmentSite
from greenroots.services.billing_service import BillingService
from greenroots.services.charge_calculator import ChargePolicy
from greenroots.services.data_store import DataStore, SessionClock
from greenroots.services.member_service import MemberService
from greenroots.services.report_service import ReportService
from greenroots.utils.money import to_pounds

FILE_FORMAT = "greenroots-allotment"
FILE_VERSION = 1


class DataExchangeService:
    """Import and export of application data as JSON snapshots or CSV tables."""

    def __init__(
        self,
        store: DataStore,
        clock: SessionClock,
        billing: BillingService,
        members: MemberService,
        reports: ReportService,
    ):
        self._store = store
        self._clock = clock
        self._billing = billing
        self._members = members
        self._reports = reports

    # ================================================================== #
    # JSON snapshot
    # ================================================================== #
    def build_snapshot(self) -> dict:
        store = self._store
        return {
            "format": FILE_FORMAT,
            "version": FILE_VERSION,
            "exported_on": str(self._clock.today),
            "charge_policy": self._billing.policy.to_dict(),
            "site_managers": [m.to_dict() for m in sorted(store.site_managers.values(), key=lambda m: m.person_id)],
            "plot_holders": [h.to_dict() for h in sorted(store.plot_holders.values(), key=lambda h: h.person_id)],
            "sites": [store.sites[k].to_dict() for k in sorted(store.sites)],
            "allocations": [store.allocations[k].to_dict() for k in sorted(store.allocations)],
            "charges": [store.charges[k].to_dict() for k in sorted(store.charges)],
            "receipts": [store.receipts[k].to_dict() for k in sorted(store.receipts)],
            "activity": [entry.to_dict() for entry in store.activity],
        }

    def _log(self, category: ActivityCategory, message: str) -> None:
        self._store.record(self._clock.today, category, message)

    def export_json(self, file_path: str) -> str:
        path = self._prepare_path(file_path, ".json")
        self._log(ActivityCategory.DATA, f"All data exported to JSON ({os.path.basename(path)})")
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.build_snapshot(), handle, indent=2, ensure_ascii=False)
        except OSError as error:
            raise DataExchangeError(f"Could not write {path}: {error}") from error
        return path

    def import_json(self, file_path: str) -> dict:
        """Replace all in-memory data with the contents of a JSON snapshot."""
        if not os.path.isfile(file_path):
            raise DataExchangeError(f"File not found: {file_path}")
        try:
            with open(file_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as error:
            raise DataExchangeError(f"Could not read JSON from {file_path}: {error}") from error
        new_store, policy = self.store_from_snapshot(data)
        self._store.replace_with(new_store)
        self._billing.replace_policy(policy, log=False)
        self._log(ActivityCategory.DATA, f"All data replaced by import of {os.path.basename(file_path)}")
        return {
            "sites": len(new_store.sites),
            "plot_holders": len(new_store.plot_holders),
            "allocations": len(new_store.allocations),
            "charges": len(new_store.charges),
        }

    @staticmethod
    def store_from_snapshot(data: dict) -> tuple[DataStore, ChargePolicy]:
        """Rebuild and validate a complete DataStore from snapshot data."""
        if not isinstance(data, dict) or data.get("format") != FILE_FORMAT:
            raise DataExchangeError("This file is not a GreenRoots data export.")
        if data.get("version") != FILE_VERSION:
            raise DataExchangeError(f"Unsupported file version: {data.get('version')}.")
        store = DataStore()
        try:
            policy = ChargePolicy.from_dict(data.get("charge_policy", {}))

            for item in data.get("site_managers", []):
                manager = SiteManager.from_dict(item)
                DataExchangeService._register_person(store, manager)
                store.site_managers[manager.person_id] = manager

            for item in data.get("plot_holders", []):
                holder = PlotHolder.from_dict(item)
                DataExchangeService._register_person(store, holder)
                store.plot_holders[holder.person_id] = holder

            for item in data.get("sites", []):
                manager_id = item.get("manager_id")
                manager = store.get_site_manager(manager_id) if manager_id else None
                site = AllotmentSite(item["site_id"], item["name"], item["location"], item.get("description", ""), manager)
                if site.site_id in store.sites:
                    raise DataExchangeError(f"Duplicate site {site.site_id}.")
                store.sites[site.site_id] = site
                store.ids.register_existing(site.site_id)
                for plot_data in item.get("plots", []):
                    plot = Plot.from_dict(plot_data)
                    if plot.plot_id in store.plot_site_index:
                        raise DataExchangeError(f"Duplicate plot {plot.plot_id}.")
                    site.add_plot(plot)
                    store.plot_site_index[plot.plot_id] = site.site_id
                    store.ids.register_existing(plot.plot_id)
                for facility_data in item.get("facilities", []):
                    facility = Facility.from_dict(facility_data)
                    site.add_facility(facility)
                    store.facility_site_index[facility.facility_id] = site.site_id
                    store.ids.register_existing(facility.facility_id)
                for notice_data in item.get("announcements", []):
                    notice = Announcement.from_dict(notice_data)
                    site.add_announcement(notice)
                    store.announcement_site_index[notice.announcement_id] = site.site_id
                    store.ids.register_existing(notice.announcement_id)

            for item in data.get("allocations", []):
                allocation = Allocation(
                    item["allocation_id"],
                    store.get_plot_holder(item["plot_holder_id"]),
                    store.get_plot(item["plot_id"]),
                    item["start_date"],
                    item.get("end_date"),
                )
                store.allocations[allocation.allocation_id] = allocation
                store.ids.register_existing(allocation.allocation_id)
                if allocation.is_active:
                    if allocation.plot.plot_id in store.active_allocation_by_plot:
                        raise DataExchangeError(f"Plot {allocation.plot.plot_id} has two active allocations.")
                    if not allocation.plot.is_occupied:
                        raise DataExchangeError(
                            f"Plot {allocation.plot.plot_id} has an active allocation but is not marked occupied."
                        )
                    store.active_allocation_by_plot[allocation.plot.plot_id] = allocation.allocation_id
            for plot in store.all_plots():
                if plot.is_occupied and plot.plot_id not in store.active_allocation_by_plot:
                    raise DataExchangeError(f"Plot {plot.plot_id} is marked occupied but has no active allocation.")

            for item in data.get("charges", []):
                charge = MaintenanceCharge.from_dict(item)
                store.get_allocation(charge.allocation_id)  # must reference a real allocation
                store.charges[charge.charge_id] = charge
                store.charged_periods.add((charge.allocation_id, charge.charge_year))
                store.ids.register_existing(charge.charge_id)
                for payment in charge.payments:
                    store.ids.register_existing(payment.payment_id)

            for item in data.get("receipts", []):
                receipt = Receipt.from_dict(item)
                store.receipts[receipt.receipt_number] = receipt
                store.ids.register_existing(receipt.receipt_number)

            for item in data.get("activity", []):
                entry = ActivityEntry.from_dict(item)
                store.activity.append(entry)
                store.ids.register_existing(entry.entry_id)
        except DataExchangeError:
            raise
        except (GreenRootsError, KeyError, TypeError, ValueError) as error:
            raise DataExchangeError(f"The file contains invalid data: {error}") from error
        return store, policy

    @staticmethod
    def _register_person(store: DataStore, person) -> None:
        if person.person_id in store.plot_holders or person.person_id in store.site_managers:
            raise DataExchangeError(f"Duplicate person identifier {person.person_id}.")
        if person.email in store.email_index:
            raise DataExchangeError(f"Duplicate email address {person.email}.")
        store.email_index[person.email] = person.person_id
        store.ids.register_existing(person.person_id)

    # ================================================================== #
    # Data protection: subject access request
    # ================================================================== #
    def build_subject_access_record(self, holder_id: str) -> dict:
        """Everything held about one plot holder, as a member may request under UK GDPR."""
        holder = self._store.get_plot_holder(holder_id)
        allocations = [a for a in self._store.allocations.values() if a.plot_holder.person_id == holder.person_id]
        charges = [c for c in self._store.charges.values() if c.plot_holder_id == holder.person_id]
        receipts = [r for r in self._store.receipts.values() if r.plot_holder_id == holder.person_id]
        return {
            "format": "greenroots-subject-access",
            "generated_on": str(self._clock.today),
            "data_controller": "GreenRoots Community Association",
            "purposes": [
                "Administering your allotment plot allocation",
                "Calculating, collecting and recording maintenance charges",
                "Contacting you about your plot and your site",
            ],
            "personal_details": holder.to_dict(),
            "allocations": [
                {**a.to_dict(), "site": self._store.site_name(a.site_id), "plot_number": a.plot.plot_number}
                for a in sorted(allocations, key=lambda a: a.allocation_id)
            ],
            "charges": [c.to_dict() for c in sorted(charges, key=lambda c: c.charge_id)],
            "receipts": [r.to_dict() for r in sorted(receipts, key=lambda r: r.receipt_number)],
        }

    def export_subject_access(self, holder_id: str, file_path: str) -> str:
        record = self.build_subject_access_record(holder_id)
        path = self._prepare_path(file_path, ".json")
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(record, handle, indent=2, ensure_ascii=False)
        except OSError as error:
            raise DataExchangeError(f"Could not write {path}: {error}") from error
        self._log(ActivityCategory.PRIVACY, f"Personal data of {record['personal_details']['person_id']} exported "
                                            "(subject access request)")
        return path

    # ================================================================== #
    # CSV exports (for spreadsheets)
    # ================================================================== #
    def export_plot_holders_csv(self, file_path: str) -> str:
        rows = self._reports.holder_directory()
        return self._write_csv(file_path, ["holder_id", "name", "membership", "email", "phone", "plots"], rows)

    def export_plots_csv(self, file_path: str) -> str:
        rows = self._reports.plot_listing()
        return self._write_csv(
            file_path, ["plot_id", "site", "plot_number", "size_sqm", "location", "status", "holder"], rows
        )

    def export_outstanding_csv(self, file_path: str) -> str:
        rows = [
            {
                "holder_id": r["holder_id"],
                "name": r["name"],
                "charges": r["charges"],
                "outstanding_gbp": f"{to_pounds(r['outstanding_pence']):.2f}",
                "overdue": "Yes" if r["overdue"] else "No",
            }
            for r in self._reports.outstanding_balances()
        ]
        return self._write_csv(file_path, ["holder_id", "name", "charges", "outstanding_gbp", "overdue"], rows)

    def export_payments_csv(self, file_path: str) -> str:
        rows = [
            {**r, "amount_gbp": f"{to_pounds(r.pop('amount_pence')):.2f}"} for r in self._reports.payment_history()
        ]
        return self._write_csv(
            file_path, ["payment_id", "date", "holder", "charge_id", "amount_gbp", "method", "reference"], rows
        )

    # ================================================================== #
    # CSV import of new plot holders
    # ================================================================== #
    CSV_HOLDER_COLUMNS = ["first_name", "last_name", "email", "phone", "address", "membership_type", "concession_reason"]

    def import_plot_holders_csv(self, file_path: str) -> tuple[int, list[str]]:
        """Register plot holders from a CSV file. Invalid rows are reported, not imported."""
        if not os.path.isfile(file_path):
            raise DataExchangeError(f"File not found: {file_path}")
        imported, errors = 0, []
        try:
            with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                missing = [c for c in self.CSV_HOLDER_COLUMNS[:6] if c not in (reader.fieldnames or [])]
                if missing:
                    raise DataExchangeError(f"Missing CSV column(s): {', '.join(missing)}")
                for line_number, row in enumerate(reader, start=2):
                    try:
                        membership = MembershipType.from_value(row.get("membership_type") or "STANDARD")
                        reason_text = (row.get("concession_reason") or "").strip()
                        reason = ConcessionReason.from_value(reason_text) if reason_text else None
                        self._members.register_plot_holder(
                            row.get("first_name", ""),
                            row.get("last_name", ""),
                            row.get("email", ""),
                            row.get("phone", ""),
                            row.get("address", ""),
                            membership,
                            reason,
                        )
                        imported += 1
                    except GreenRootsError as error:
                        errors.append(f"Line {line_number}: {error}")
        except OSError as error:
            raise DataExchangeError(f"Could not read {file_path}: {error}") from error
        self._log(ActivityCategory.DATA, f"CSV import: {imported} plot holder(s) added, {len(errors)} row(s) rejected")
        return imported, errors

    # ================================================================== #
    # Helpers
    # ================================================================== #
    def _write_csv(self, file_path: str, columns: list[str], rows: list[dict]) -> str:
        path = self._prepare_path(file_path, ".csv")
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        except OSError as error:
            raise DataExchangeError(f"Could not write {path}: {error}") from error
        self._log(ActivityCategory.DATA, f"CSV export written ({os.path.basename(path)})")
        return path

    @staticmethod
    def _prepare_path(file_path: str, extension: str) -> str:
        """Return an absolute path with the right extension, creating its folder."""
        if not file_path or not file_path.strip():
            raise DataExchangeError("Please provide a file name.")
        path = os.path.abspath(file_path.strip())
        if not path.lower().endswith(extension):
            path += extension
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
        except OSError as error:
            raise DataExchangeError(f"Could not create the folder for {path}: {error}") from error
        return path
