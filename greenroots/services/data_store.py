"""In-memory data store shared by all services.

All application data lives in Python dictionaries and sets held by a single
``DataStore`` object. No database or continuous file storage is used. The
services are the only code that changes the store, so business rules are
enforced in one place.
"""

from greenroots.exceptions import NotFoundError
from greenroots.models.activity import ActivityEntry
from greenroots.models.allocation import Allocation
from greenroots.models.charge import MaintenanceCharge
from greenroots.models.person import PlotHolder, SiteManager
from greenroots.models.plot import Plot
from greenroots.models.receipt import Receipt
from greenroots.models.site import AllotmentSite
from greenroots.utils.id_generator import IdGenerator
from greenroots.utils.simple_date import SimpleDate


class SessionClock:
    """Supplies the application's 'today'.

    ``datetime`` is not a permitted module, so the date is set when the app
    starts and can be changed from the settings menu. Being able to set the
    date also makes date-based rules (e.g. overdue charges) easy to test.
    """

    def __init__(self, today: SimpleDate | str):
        self._today = SimpleDate.coerce(today)

    @property
    def today(self) -> SimpleDate:
        return self._today

    @today.setter
    def today(self, value: SimpleDate | str) -> None:
        self._today = SimpleDate.coerce(value)


class DataStore:
    """Holds every record in memory, indexed by identifier for fast lookup."""

    def __init__(self):
        self.ids = IdGenerator()
        self.sites: dict[str, AllotmentSite] = {}
        self.site_managers: dict[str, SiteManager] = {}
        self.plot_holders: dict[str, PlotHolder] = {}
        self.allocations: dict[str, Allocation] = {}
        self.charges: dict[str, MaintenanceCharge] = {}
        self.receipts: dict[str, Receipt] = {}
        # Secondary indexes (kept in step by the services).
        self.plot_site_index: dict[str, str] = {}  # plot_id -> site_id
        self.facility_site_index: dict[str, str] = {}  # facility_id -> site_id
        self.announcement_site_index: dict[str, str] = {}  # announcement_id -> site_id
        self.active_allocation_by_plot: dict[str, str] = {}  # plot_id -> allocation_id
        self.email_index: dict[str, str] = {}  # email -> person_id
        self.charged_periods: set[tuple[str, int]] = set()  # (allocation_id, year)
        self.activity: list[ActivityEntry] = []  # audit trail, oldest first

    def record(self, date: SimpleDate, category, message: str) -> ActivityEntry:
        """Append an entry to the activity (audit) log."""
        entry = ActivityEntry(self.ids.next_id("LOG", width=5), date, category, message)
        self.activity.append(entry)
        return entry

    # ----- Lookup helpers that raise NotFoundError ----- #
    def get_site(self, site_id: str) -> AllotmentSite:
        site = self.sites.get(site_id.strip().upper() if isinstance(site_id, str) else site_id)
        if site is None:
            raise NotFoundError(f"Site '{site_id}' was not found.")
        return site

    def get_plot(self, plot_id: str) -> Plot:
        key = plot_id.strip().upper() if isinstance(plot_id, str) else plot_id
        site_id = self.plot_site_index.get(key)
        if site_id is None:
            raise NotFoundError(f"Plot '{plot_id}' was not found.")
        return self.sites[site_id].get_plot(key)

    def get_plot_holder(self, holder_id: str) -> PlotHolder:
        key = holder_id.strip().upper() if isinstance(holder_id, str) else holder_id
        holder = self.plot_holders.get(key)
        if holder is None:
            raise NotFoundError(f"Plot holder '{holder_id}' was not found.")
        return holder

    def get_site_manager(self, manager_id: str) -> SiteManager:
        key = manager_id.strip().upper() if isinstance(manager_id, str) else manager_id
        manager = self.site_managers.get(key)
        if manager is None:
            raise NotFoundError(f"Site manager '{manager_id}' was not found.")
        return manager

    def get_allocation(self, allocation_id: str) -> Allocation:
        key = allocation_id.strip().upper() if isinstance(allocation_id, str) else allocation_id
        allocation = self.allocations.get(key)
        if allocation is None:
            raise NotFoundError(f"Allocation '{allocation_id}' was not found.")
        return allocation

    def get_charge(self, charge_id: str) -> MaintenanceCharge:
        key = charge_id.strip().upper() if isinstance(charge_id, str) else charge_id
        charge = self.charges.get(key)
        if charge is None:
            raise NotFoundError(f"Charge '{charge_id}' was not found.")
        return charge

    def get_receipt(self, receipt_number: str) -> Receipt:
        key = receipt_number.strip().upper() if isinstance(receipt_number, str) else receipt_number
        receipt = self.receipts.get(key)
        if receipt is None:
            raise NotFoundError(f"Receipt '{receipt_number}' was not found.")
        return receipt

    def all_plots(self) -> list[Plot]:
        return [plot for site in self.sites.values() for plot in site.plots]

    def site_name(self, site_id: str) -> str:
        site = self.sites.get(site_id)
        return site.name if site else f"{site_id} (removed)"

    def holder_name(self, holder_id: str) -> str:
        holder = self.plot_holders.get(holder_id)
        return holder.full_name if holder else f"{holder_id} (removed)"

    def clear(self) -> None:
        self.__init__()

    def replace_with(self, other: "DataStore") -> None:
        """Swap in the contents of another store (used after a successful import)."""
        self.__dict__.update(other.__dict__)
