"""Site, plot and facility management (requirements a and b)."""

from greenroots.exceptions import DuplicateError, NotFoundError, OperationNotAllowedError
from greenroots.models.enums import ActivityCategory, FacilityType, PlotStatus
from greenroots.models.facility import Facility
from greenroots.models.plot import Plot
from greenroots.models.site import AllotmentSite
from greenroots.services.data_store import DataStore, SessionClock


class SiteService:
    """Create, retrieve, update and remove sites, plots and facilities."""

    def __init__(self, store: DataStore, clock: SessionClock):
        self._store = store
        self._clock = clock

    def _log(self, category: ActivityCategory, message: str) -> None:
        self._store.record(self._clock.today, category, message)

    # ================================================================== #
    # Sites
    # ================================================================== #
    def create_site(self, name: str, location: str, description: str = "", manager_id: str | None = None) -> AllotmentSite:
        manager = self._store.get_site_manager(manager_id) if manager_id else None
        site_id = self._store.ids.next_id("SITE", width=3)
        site = AllotmentSite(site_id, name, location, description, manager)
        self._ensure_unique_site_name(site.name)
        self._store.sites[site_id] = site
        self._log(ActivityCategory.SITE, f"Site {site.site_id} '{site.name}' created")
        return site

    def update_site(
        self,
        site_id: str,
        name: str | None = None,
        location: str | None = None,
        description: str | None = None,
    ) -> AllotmentSite:
        site = self._store.get_site(site_id)
        if name is not None and name.strip():
            self._ensure_unique_site_name(name, ignore_site_id=site.site_id)
            site.name = name
        if location is not None and location.strip():
            site.location = location
        if description is not None:
            site.description = description
        self._log(ActivityCategory.SITE, f"Site {site.site_id} details updated")
        return site

    def delete_site(self, site_id: str) -> AllotmentSite:
        site = self._store.get_site(site_id)
        if site.occupied_plots():
            raise OperationNotAllowedError(
                f"{site.name} has {len(site.occupied_plots())} occupied plot(s). End those allocations first."
            )
        unpaid = [c for c in self._store.charges.values() if c.site_id == site.site_id and c.outstanding_pence > 0]
        if unpaid:
            raise OperationNotAllowedError(f"{site.name} has {len(unpaid)} unpaid charge(s) and cannot be deleted.")
        for plot in site.plots:
            self._store.plot_site_index.pop(plot.plot_id, None)
        for facility in site.facilities:
            self._store.facility_site_index.pop(facility.facility_id, None)
        for notice in site.announcements:
            self._store.announcement_site_index.pop(notice.announcement_id, None)
        self._log(ActivityCategory.SITE, f"Site {site.site_id} '{site.name}' deleted with {site.plot_count} plot(s)")
        return self._store.sites.pop(site.site_id)

    def assign_manager(self, site_id: str, manager_id: str | None) -> AllotmentSite:
        site = self._store.get_site(site_id)
        site.manager = self._store.get_site_manager(manager_id) if manager_id else None
        who = site.manager.person_id if site.manager else "no manager"
        self._log(ActivityCategory.SITE, f"Site {site.site_id} manager set to {who}")
        return site

    def get_site(self, site_id: str) -> AllotmentSite:
        return self._store.get_site(site_id)

    def list_sites(self) -> list[AllotmentSite]:
        return sorted(self._store.sites.values(), key=lambda site: site.site_id)

    def search_sites(self, text: str) -> list[AllotmentSite]:
        term = text.strip().lower()
        return [
            site
            for site in self.list_sites()
            if term in site.name.lower() or term in site.location.lower() or term in site.site_id.lower()
        ]

    def _ensure_unique_site_name(self, name: str, ignore_site_id: str | None = None) -> None:
        target = name.strip().lower()
        for site in self._store.sites.values():
            if site.site_id != ignore_site_id and site.name.lower() == target:
                raise DuplicateError(f"A site called '{site.name}' already exists ({site.site_id}).")

    # ================================================================== #
    # Plots
    # ================================================================== #
    def add_plot(self, site_id: str, plot_number: str, size_sqm: float, location_description: str = "") -> Plot:
        site = self._store.get_site(site_id)
        plot_id = self._store.ids.next_id("PLOT", width=4)
        plot = Plot(plot_id, site.site_id, plot_number, size_sqm, location_description)
        site.add_plot(plot)
        self._store.plot_site_index[plot_id] = site.site_id
        self._log(ActivityCategory.PLOT, f"Plot {plot.plot_id} ({plot.plot_number}, {plot.size_sqm:g} m²) added to {site.site_id}")
        return plot

    def update_plot(
        self,
        plot_id: str,
        plot_number: str | None = None,
        size_sqm: float | None = None,
        location_description: str | None = None,
    ) -> Plot:
        plot = self._store.get_plot(plot_id)
        site = self._store.get_site(plot.site_id)
        if plot_number is not None and plot_number.strip():
            if site.has_plot_number(plot_number, ignore_plot_id=plot.plot_id):
                raise DuplicateError(f"Plot number {plot_number.upper()} already exists at {site.name}.")
            plot.plot_number = plot_number
        if size_sqm is not None:
            plot.size_sqm = size_sqm
        if location_description is not None:
            plot.location_description = location_description
        self._log(ActivityCategory.PLOT, f"Plot {plot.plot_id} details updated")
        return plot

    def remove_plot(self, plot_id: str) -> Plot:
        plot = self._store.get_plot(plot_id)
        unpaid = [c for c in self._store.charges.values() if c.plot_id == plot.plot_id and c.outstanding_pence > 0]
        if unpaid:
            raise OperationNotAllowedError(f"Plot {plot.plot_number} has unpaid charges and cannot be removed.")
        removed = self._store.get_site(plot.site_id).remove_plot(plot.plot_id)
        self._store.plot_site_index.pop(plot.plot_id, None)
        self._log(ActivityCategory.PLOT, f"Plot {plot.plot_id} removed from {plot.site_id}")
        return removed

    def set_plot_unavailable(self, plot_id: str) -> Plot:
        plot = self._store.get_plot(plot_id)
        plot.mark_unavailable()
        self._log(ActivityCategory.PLOT, f"Plot {plot.plot_id} taken out of use")
        return plot

    def set_plot_available(self, plot_id: str) -> Plot:
        plot = self._store.get_plot(plot_id)
        if plot.is_occupied:
            raise OperationNotAllowedError(
                f"Plot {plot.plot_number} is occupied. End its allocation to make it available."
            )
        plot.mark_available()
        self._log(ActivityCategory.PLOT, f"Plot {plot.plot_id} made available")
        return plot

    def get_plot(self, plot_id: str) -> Plot:
        return self._store.get_plot(plot_id)

    def list_plots(self, site_id: str | None = None, status: PlotStatus | None = None) -> list[Plot]:
        plots = self._store.get_site(site_id).plots if site_id else self._store.all_plots()
        if status is not None:
            plots = [plot for plot in plots if plot.status is status]
        return sorted(plots, key=lambda plot: (plot.site_id, plot.plot_number))

    # ================================================================== #
    # Facilities
    # ================================================================== #
    def add_facility(self, site_id: str, name: str, facility_type: FacilityType, description: str = "") -> Facility:
        site = self._store.get_site(site_id)
        facility = Facility(self._store.ids.next_id("FAC", width=3), name, facility_type, description)
        site.add_facility(facility)
        self._store.facility_site_index[facility.facility_id] = site.site_id
        self._log(ActivityCategory.SITE, f"Facility {facility.facility_id} added to {site.site_id}")
        return facility

    def update_facility(
        self,
        facility_id: str,
        name: str | None = None,
        facility_type: FacilityType | None = None,
        description: str | None = None,
    ) -> Facility:
        facility = self._find_facility(facility_id)
        if name is not None and name.strip():
            facility.name = name
        if facility_type is not None:
            facility.facility_type = facility_type
        if description is not None:
            facility.description = description
        return facility

    def remove_facility(self, facility_id: str) -> Facility:
        facility = self._find_facility(facility_id)
        site_id = self._store.facility_site_index.pop(facility.facility_id)
        self._log(ActivityCategory.SITE, f"Facility {facility.facility_id} removed from {site_id}")
        return self._store.get_site(site_id).remove_facility(facility.facility_id)

    def _find_facility(self, facility_id: str) -> Facility:
        key = facility_id.strip().upper()
        site_id = self._store.facility_site_index.get(key)
        if site_id is None:
            raise NotFoundError(f"Facility '{facility_id}' was not found.")
        return self._store.get_site(site_id).get_facility(key)
