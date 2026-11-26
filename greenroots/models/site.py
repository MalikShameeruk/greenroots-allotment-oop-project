"""The AllotmentSite class: a site that owns its plots, facilities and notices.

Relationships:
* Composition: a site owns its Plot, Facility and Announcement objects.
  They are created for one site and removed with it.
* Aggregation: a site refers to a SiteManager who exists independently
  (one manager may look after several sites).
"""

from greenroots.exceptions import DuplicateError, NotFoundError, OperationNotAllowedError, ValidationError
from greenroots.models.announcement import Announcement
from greenroots.models.facility import Facility
from greenroots.models.person import SiteManager
from greenroots.models.plot import Plot
from greenroots.utils.simple_date import SimpleDate
from greenroots.utils.validators import optional_text, require_text


class AllotmentSite:
    """An allotment site containing plots, shared facilities and announcements."""

    def __init__(
        self,
        site_id: str,
        name: str,
        location: str,
        description: str = "",
        manager: SiteManager | None = None,
    ):
        if not site_id:
            raise ValidationError("A site must have an identifier.")
        self._site_id = site_id
        self.name = name
        self.location = location
        self.description = description
        self._manager: SiteManager | None = None
        self.manager = manager
        # Composition: collections owned by the site, keyed by identifier.
        self._plots: dict[str, Plot] = {}
        self._facilities: dict[str, Facility] = {}
        self._announcements: dict[str, Announcement] = {}

    # ----- Basic attributes ----- #
    @property
    def site_id(self) -> str:
        return self._site_id

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        self._name = require_text(value, "Site name", max_length=80)

    @property
    def location(self) -> str:
        return self._location

    @location.setter
    def location(self, value: str) -> None:
        self._location = require_text(value, "Site location", max_length=150)

    @property
    def description(self) -> str:
        return self._description

    @description.setter
    def description(self, value: str) -> None:
        self._description = optional_text(value, "Site description", max_length=500)

    @property
    def manager(self) -> SiteManager | None:
        return self._manager

    @manager.setter
    def manager(self, value: SiteManager | None) -> None:
        if value is not None and not isinstance(value, SiteManager):
            raise ValidationError("A site manager must be a SiteManager.")
        self._manager = value

    # ----- Plots ----- #
    def add_plot(self, plot: Plot) -> None:
        if plot.site_id != self._site_id:
            raise ValidationError(f"Plot {plot.plot_id} belongs to a different site.")
        if plot.plot_id in self._plots:
            raise DuplicateError(f"Plot {plot.plot_id} is already on this site.")
        if self.has_plot_number(plot.plot_number):
            raise DuplicateError(f"Plot number {plot.plot_number} already exists at {self._name}.")
        self._plots[plot.plot_id] = plot

    def has_plot_number(self, plot_number: str, ignore_plot_id: str | None = None) -> bool:
        target = plot_number.strip().upper()
        return any(
            plot.plot_number == target and plot.plot_id != ignore_plot_id for plot in self._plots.values()
        )

    def get_plot(self, plot_id: str) -> Plot:
        if plot_id not in self._plots:
            raise NotFoundError(f"Plot {plot_id} was not found at {self._name}.")
        return self._plots[plot_id]

    def remove_plot(self, plot_id: str) -> Plot:
        plot = self.get_plot(plot_id)
        if plot.is_occupied:
            raise OperationNotAllowedError(f"Plot {plot.plot_number} is occupied and cannot be removed.")
        return self._plots.pop(plot_id)

    @property
    def plots(self) -> list[Plot]:
        """Return a copy so callers cannot change the internal collection."""
        return sorted(self._plots.values(), key=lambda plot: plot.plot_number)

    def available_plots(self) -> list[Plot]:
        return [plot for plot in self.plots if plot.is_available]

    def occupied_plots(self) -> list[Plot]:
        return [plot for plot in self.plots if plot.is_occupied]

    @property
    def plot_count(self) -> int:
        return len(self._plots)

    def occupancy_rate(self) -> float:
        """Percentage of plots that are occupied (0 when the site has no plots)."""
        if not self._plots:
            return 0.0
        return len(self.occupied_plots()) / len(self._plots) * 100

    def total_area_sqm(self) -> float:
        return sum(plot.size_sqm for plot in self._plots.values())

    # ----- Facilities ----- #
    def add_facility(self, facility: Facility) -> None:
        if facility.facility_id in self._facilities:
            raise DuplicateError(f"Facility {facility.facility_id} already exists at {self._name}.")
        self._facilities[facility.facility_id] = facility

    def get_facility(self, facility_id: str) -> Facility:
        if facility_id not in self._facilities:
            raise NotFoundError(f"Facility {facility_id} was not found at {self._name}.")
        return self._facilities[facility_id]

    def remove_facility(self, facility_id: str) -> Facility:
        self.get_facility(facility_id)
        return self._facilities.pop(facility_id)

    @property
    def facilities(self) -> list[Facility]:
        return sorted(self._facilities.values(), key=lambda facility: facility.facility_id)

    @property
    def facility_count(self) -> int:
        return len(self._facilities)

    # ----- Announcements ----- #
    def add_announcement(self, announcement: Announcement) -> None:
        if announcement.site_id != self._site_id:
            raise ValidationError("Announcement belongs to a different site.")
        if announcement.announcement_id in self._announcements:
            raise DuplicateError(f"Announcement {announcement.announcement_id} already exists.")
        self._announcements[announcement.announcement_id] = announcement

    def get_announcement(self, announcement_id: str) -> Announcement:
        if announcement_id not in self._announcements:
            raise NotFoundError(f"Announcement {announcement_id} was not found at {self._name}.")
        return self._announcements[announcement_id]

    def remove_announcement(self, announcement_id: str) -> Announcement:
        self.get_announcement(announcement_id)
        return self._announcements.pop(announcement_id)

    @property
    def announcements(self) -> list[Announcement]:
        """Newest first."""
        return sorted(
            self._announcements.values(),
            key=lambda notice: (notice.publication_date, notice.announcement_id),
            reverse=True,
        )

    def active_announcements(self, on_date: SimpleDate) -> list[Announcement]:
        return [notice for notice in self.announcements if notice.is_active(on_date)]

    # ----- Serialisation ----- #
    def to_dict(self) -> dict:
        return {
            "site_id": self._site_id,
            "name": self._name,
            "location": self._location,
            "description": self._description,
            "manager_id": self._manager.person_id if self._manager else None,
            "plots": [plot.to_dict() for plot in self.plots],
            "facilities": [facility.to_dict() for facility in self.facilities],
            "announcements": [notice.to_dict() for notice in self.announcements],
        }

    def __str__(self) -> str:
        return f"{self._name} ({self._site_id}) - {self._location}"
