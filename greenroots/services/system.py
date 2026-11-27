"""Application facade: wires the data store, clock and services together.

User interfaces talk only to ``GreenRootsSystem``. Because the console menu
and the Tkinter GUI share the same services, any business rule is written
once and enforced the same way in both interfaces.
"""

from greenroots.models.enums import ActivityCategory
from greenroots.services.allocation_service import AllocationService
from greenroots.services.announcement_service import AnnouncementService
from greenroots.services.billing_service import BillingService
from greenroots.services.charge_calculator import ChargePolicy
from greenroots.services.data_exchange_service import DataExchangeService
from greenroots.services.data_store import DataStore, SessionClock
from greenroots.services.member_service import MemberService
from greenroots.services.payment_gateway import SimulatedPaymentGateway
from greenroots.services.report_service import ReportService
from greenroots.services.site_service import SiteService
from greenroots.utils.simple_date import SimpleDate

DEFAULT_SESSION_DATE = "2026-12-01"


class GreenRootsSystem:
    """Single entry point to every service in the application."""

    def __init__(
        self,
        today: SimpleDate | str = DEFAULT_SESSION_DATE,
        policy: ChargePolicy | None = None,
        gateway: SimulatedPaymentGateway | None = None,
    ):
        self.clock = SessionClock(today)
        self.store = DataStore()
        self.sites = SiteService(self.store, self.clock)
        self.members = MemberService(self.store, self.clock)
        self.allocations = AllocationService(self.store, self.clock)
        self.billing = BillingService(self.store, self.clock, policy, gateway)
        self.announcements = AnnouncementService(self.store, self.clock)
        self.reports = ReportService(self.store, self.clock)
        self.data_exchange = DataExchangeService(self.store, self.clock, self.billing, self.members, self.reports)

    @property
    def today(self) -> SimpleDate:
        return self.clock.today

    def set_today(self, value: SimpleDate | str) -> SimpleDate:
        self.clock.today = value
        return self.clock.today

    def clear_all_data(self) -> None:
        self.store.clear()
        self.store.record(self.clock.today, ActivityCategory.DATA, "All in-memory data cleared")
